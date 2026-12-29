"""Phiên bản mới của cùng hợp đồng và so sánh hai phiên bản (việc 5.1) — docs/versions.md.

Database tạm (conftest.pg_engine); không có server thì tự bỏ qua. Không gọi LLM: lần rà soát và đề
xuất tạo thẳng trong database.
"""

import io
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from docx_factory import docx_bytes
from review_env import Env, bearer, review_env
from sqlalchemy import Engine
from sqlmodel import Session, col, select

from legal_agent.audit import describe
from legal_agent.db.models import DOCX_MIME, AuditLog, Contract, ContractVersion, ReviewRun
from legal_agent.db.models import Finding as FindingRow

HEAD = [
    "HỢP ĐỒNG MUA BÁN HÀNG HÓA",
    "Số: 01/2026/HĐMB",
    "BÊN A: CÔNG TY TNHH X LOGISTICS",
    "Mã số thuế: 0100000001",
    "BÊN B: CÔNG TY CỔ PHẦN BÌNH AN",
    "Mã số thuế: 0312345678",
    "Hai bên thỏa thuận như sau:",
]
V1 = [
    *HEAD,
    "Điều 1. Hàng hóa",
    "1.1. Bên B bán cho Bên A 100 tấn gạo tẻ loại 1, đóng bao 50 kg.",
    "Điều 2. Giá và thanh toán",
    "2.1. Giá 1.000.000.000 đồng, đã gồm thuế giá trị gia tăng.",
    "2.2. Bên A thanh toán trong 30 ngày kể từ ngày nhận hàng và hóa đơn hợp lệ.",
    "Điều 3. Phạt vi phạm",
    "3.1. Bên vi phạm nghĩa vụ chịu phạt 8% giá trị phần nghĩa vụ bị vi phạm.",
    "Điều 4. Điều khoản chung",
    "4.1. Hợp đồng có hiệu lực từ ngày ký và được lập thành 02 bản.",
]
# Bản đối tác gửi lại: chèn Điều 2 "Giao hàng" (Điều 2–4 cũ thành 3–5), thanh toán 30 → 60 ngày
V2 = [
    *HEAD,
    "Điều 1. Hàng hóa",
    "1.1. Bên B bán cho Bên A 100 tấn gạo tẻ loại 1, đóng bao 50 kg.",
    "Điều 2. Giao hàng",
    "2.1. Bên B giao hàng tại kho của Bên A trong 15 ngày kể từ ngày ký.",
    "Điều 3. Giá và thanh toán",
    "3.1. Giá 1.000.000.000 đồng, đã gồm thuế giá trị gia tăng.",
    "3.2. Bên A thanh toán trong 60 ngày kể từ ngày nhận hàng và hóa đơn hợp lệ.",
    "Điều 4. Phạt vi phạm",
    "4.1. Bên vi phạm nghĩa vụ chịu phạt 8% giá trị phần nghĩa vụ bị vi phạm.",
    "Điều 5. Điều khoản chung",
    "5.1. Hợp đồng có hiệu lực từ ngày ký và được lập thành 02 bản.",
]


@pytest.fixture
def env(pg_engine: Engine, tmp_path: Path) -> Iterator[Env]:
    with review_env(pg_engine, tmp_path) as env:
        yield env


def _upload(env: Env, token: str, content: list[str] | bytes, name: str = "hd.docx"):
    data = content if isinstance(content, bytes) else docx_bytes(content)
    files = {"file": (name, data, DOCX_MIME)}
    return env.client.post("/contracts", headers=bearer(token), files=files)


def _new_version(env: Env, token: str, contract_id: int, data: bytes, name: str = "hd v2.docx"):
    mime = "application/pdf" if name.endswith(".pdf") else DOCX_MIME
    return env.client.post(
        f"/contracts/{contract_id}/versions",
        headers=bearer(token),
        files={"file": (name, data, mime)},
    )


def _compare(env: Env, token: str, contract_id: int, version_no: int, **params):
    return env.client.get(
        f"/contracts/{contract_id}/versions/{version_no}/compare",
        headers=bearer(token),
        params=params,
    )


def _set_status(env: Env, contract_id: int, status: str) -> None:
    with Session(env.engine) as session:
        contract = session.get_one(Contract, contract_id)
        contract.status = status
        session.add(contract)
        session.commit()


def _stored_files(tmp_path: Path) -> int:
    return sum(1 for path in tmp_path.rglob("*") if path.is_file())


def blank_pdf() -> bytes:
    """PDF không có chữ — giống bản scan."""
    pdf = pdfium.PdfDocument.new()
    pdf.new_page(595, 842)
    buffer = io.BytesIO()
    pdf.save(buffer)
    pdf.close()
    return buffer.getvalue()


def test_new_version_is_compared_with_the_one_it_revises(env: Env) -> None:
    owner_id, token = env.user()
    contract_id = _upload(env, token, V1).json()["id"]

    uploaded = _new_version(env, token, contract_id, docx_bytes(V2))
    assert uploaded.status_code == 201
    versions = uploaded.json()["versions"]
    assert [(v["version_no"], v["origin"], v["parent_version_no"]) for v in versions] == [
        (1, "upload", None),
        (2, "upload", 1),
    ]
    assert versions[1]["file_name"] == "hd v2.docx" and versions[1]["read_status"] == "da_doc"
    assert uploaded.json()["status"] == "dang_ra_soat"

    # Danh sách: phiên bản mới nhất là bản vừa tải, chưa rà soát
    row = next(
        c
        for c in env.client.get("/contracts", headers=bearer(token)).json()
        if c["id"] == contract_id
    )
    assert row["latest_version"]["version_no"] == 2 and row["latest_review"] is None

    # Nhật ký: chỉ mã và số, không tên file
    with Session(env.engine) as session:
        log = session.exec(
            select(AuditLog)
            .where(AuditLog.entity_id == contract_id, AuditLog.action == "upload")
            .order_by(col(AuditLog.id).desc())
        ).first()
    assert log is not None and log.actor_id == owner_id
    assert log.details["version_no"] == 2 and log.details["tu_phien_ban"] == 1
    assert "hd v2" not in str(log.details)
    assert describe(log.action, log.details, {}).startswith("Tải lên phiên bản 2 (Word,")
    assert "sửa tiếp từ phiên bản 1" in describe(log.action, log.details, {})

    # So với bản trước (mặc định: bản mà nó sửa từ đó)
    compared = _compare(env, token, contract_id, 2)
    assert compared.status_code == 200
    body = compared.json()
    assert (body["contract_id"], body["base_version_no"], body["version_no"]) == (contract_id, 1, 2)
    assert body["summary"] == [
        "Sửa 1 Điều: Điều 3 (Điều 2 cũ).",
        "Thêm 1 Điều: Điều 2 (Giao hàng).",
        "Đánh số lại 3 Điều: 2–4 → 3–5.",
    ]
    assert body["warning"] is None and body["findings"] is None  # chưa rà soát bản nào
    articles = [
        (s["status"], s["base_number"], s["number"])
        for s in body["sections"]
        if s["kind"] == "dieu"
    ]
    assert articles == [
        ("giu_nguyen", "1", "1"),
        ("them", None, "2"),
        ("sua", "2", "3"),
        ("giu_nguyen", "3", "4"),
        ("giu_nguyen", "4", "5"),
    ]
    payment = next(s for s in body["sections"] if s["number"] == "3")
    assert [line["kind"] for line in payment["lines"]] == ["giu", "sua"]
    assert "60 ngày" in payment["lines"][1]["after"] and "30 ngày" in payment["lines"][1]["before"]

    # Chọn bản để so: chiều ngược lại
    backwards = _compare(env, token, contract_id, 1, base=2)
    assert backwards.status_code == 200
    assert "Bỏ 1 Điều của bản cũ: Điều 2 (Giao hàng)." in backwards.json()["summary"]


def test_risks_that_are_new_and_that_are_gone(env: Env) -> None:
    owner_id, token = env.user()
    contract_id = _upload(env, token, V1).json()["id"]
    _new_version(env, token, contract_id, docx_bytes(V2))
    with Session(env.engine) as session:
        ids = {
            v.version_no: v.id
            for v in session.exec(
                select(ContractVersion).where(ContractVersion.contract_id == contract_id)
            )
        }

        def run(version_no: int, findings: list[tuple[str, str | None]]) -> None:
            row = ReviewRun(
                version_id=ids[version_no],
                started_by=owner_id,
                status="xong",
                finished_at=datetime.now(UTC),
            )
            session.add(row)
            session.flush()
            for position, (item, article) in enumerate(findings):
                session.add(
                    FindingRow(
                        run_id=row.id,
                        position=position,
                        item=item,
                        article=article,
                        outcome="finding",
                        method="llm",
                        severity="cao",
                        explanation="Giải thích",
                    )
                )

        # Bản 1: thanh toán (Điều 2), phạt (Điều 3), thiếu điều khoản giao hàng
        run(1, [("NB-01", "2"), ("CH-13", "3"), ("MB-03", None)])
        # Bản 2: thanh toán đã thành Điều 3, phạt thành Điều 4; thêm rủi ro ở Điều 2 mới
        run(2, [("NB-01", "3"), ("CH-13", "4"), ("MB-02", "2")])
        session.commit()

    findings = _compare(env, token, contract_id, 2).json()["findings"]
    assert findings["base_run_version_no"] == 1 and findings["kept"] == 2
    assert [(f["item"], f["article"]) for f in findings["new"]] == [("MB-02", "2")]
    assert [(f["item"], f["article"]) for f in findings["resolved"]] == [("MB-03", None)]
    assert findings["new"][0]["severity"] == "cao" and findings["new"][0]["outcome"] == "finding"


def test_who_can_upload_a_new_version(env: Env) -> None:
    _, owner = env.user()
    _, other = env.user()
    _, manager = env.user("truong_phong")
    contract_id = _upload(env, owner, V1).json()["id"]
    data = docx_bytes(V2)

    assert _new_version(env, other, contract_id, data).status_code == 404  # không thấy hợp đồng
    refused = _new_version(env, manager, contract_id, data)
    assert refused.status_code == 403 and "chuyên viên phụ trách" in refused.json()["detail"]
    assert (
        env.client.post(
            f"/contracts/{contract_id}/versions", files={"file": ("a.docx", data, DOCX_MIME)}
        ).status_code
        == 401
    )
    # Trưởng phòng vẫn xem được bản so sánh; chuyên viên khác thì không
    assert _new_version(env, owner, contract_id, data).status_code == 201
    assert _compare(env, manager, contract_id, 2).status_code == 200
    assert _compare(env, other, contract_id, 2).status_code == 404


def test_new_version_is_refused_while_waiting_or_reviewing(env: Env, tmp_path: Path) -> None:
    owner_id, token = env.user()
    first = docx_bytes(V1)
    contract_id = _upload(env, token, first).json()["id"]
    stored = _stored_files(tmp_path)

    # Đúng file của một phiên bản đã có
    same = _new_version(env, token, contract_id, first)
    assert same.status_code == 409 and "giống hệt phiên bản 1" in same.json()["detail"]

    # Đang chờ trưởng phòng duyệt
    _set_status(env, contract_id, "da_trinh")
    waiting = _new_version(env, token, contract_id, docx_bytes(V2))
    assert waiting.status_code == 409 and "đang chờ duyệt" in waiting.json()["detail"]
    _set_status(env, contract_id, "dang_ra_soat")

    # Đang rà soát
    with Session(env.engine) as session:
        version_id = session.exec(
            select(ContractVersion.id).where(ContractVersion.contract_id == contract_id)
        ).one()
        session.add(ReviewRun(version_id=version_id, started_by=owner_id))
        session.commit()
    busy = _new_version(env, token, contract_id, docx_bytes(V2))
    assert busy.status_code == 409 and "Đang rà soát" in busy.json()["detail"]

    # Bị từ chối thì không lưu file nào
    assert _stored_files(tmp_path) == stored


def test_approved_contract_is_reopened_by_a_new_version(env: Env) -> None:
    _, token = env.user()
    contract_id = _upload(env, token, V1).json()["id"]
    _set_status(env, contract_id, "da_duyet")

    uploaded = _new_version(env, token, contract_id, docx_bytes(V2))
    assert uploaded.status_code == 201 and uploaded.json()["status"] == "dang_ra_soat"
    with Session(env.engine) as session:
        log = session.exec(
            select(AuditLog)
            .where(AuditLog.entity_id == contract_id, AuditLog.action == "upload")
            .order_by(col(AuditLog.id).desc())
        ).first()
    assert log is not None and log.details.get("mo_lai") is True
    assert describe(log.action, log.details, {}).endswith(
        "mở lại hợp đồng đã duyệt để rà soát vòng mới"
    )


def test_only_the_newest_version_is_reviewed(env: Env) -> None:
    _, token = env.user()
    contract_id = _upload(env, token, V1).json()["id"]
    _new_version(env, token, contract_id, docx_bytes(V2))
    old = env.client.post(f"/contracts/{contract_id}/versions/1/reviews", headers=bearer(token))
    assert old.status_code == 409
    assert old.json()["detail"] == "Đã có phiên bản mới hơn (phiên bản 2) — không rà soát lại được"


def test_compare_bad_requests(env: Env) -> None:
    _, token = env.user()
    contract_id = _upload(env, token, V1).json()["id"]

    first = _compare(env, token, contract_id, 1)
    assert first.status_code == 422 and "bản đầu tiên" in first.json()["detail"]
    assert _compare(env, token, contract_id, 1, base=1).status_code == 422
    assert _compare(env, token, contract_id, 1, base=5).status_code == 404
    assert _compare(env, token, contract_id, 9).status_code == 404

    # Bản scan chưa đồng ý OCR: chưa đọc được nên chưa so được
    scanned = _new_version(env, token, contract_id, blank_pdf(), name="ban scan.pdf")
    assert (
        scanned.status_code == 201
        and scanned.json()["versions"][1]["read_status"] == "can_dong_y_ocr"
    )
    pending = _compare(env, token, contract_id, 2)
    assert pending.status_code == 409 and "Phiên bản 2 chưa đọc xong" in pending.json()["detail"]

    # Không gửi OCR mà tải bản có chữ: mặc định so với bản gần nhất đã đọc được (phiên bản 1)
    assert _new_version(env, token, contract_id, docx_bytes(V2)).status_code == 201
    latest = _compare(env, token, contract_id, 3)
    assert latest.status_code == 200 and latest.json()["base_version_no"] == 1
