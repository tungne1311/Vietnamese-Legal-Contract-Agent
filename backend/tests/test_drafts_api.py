"""API soạn dự thảo (việc 6.4, soạn tiếp: 6.5) — docs/drafting.md. LLM giả, không gọi Claude.

Phiếu + điều khoản ưa dùng đã duyệt, soạn thành hợp đồng mới (phiên bản 1 `du_thao`), hỏi lại thông
tin bắt buộc còn thiếu, nhật ký chỉ có mã và số, đọc mô tả bằng lời. Phần lõi: test_drafting.py.
"""

import io
import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from docx import Document
from fake_llm import FakeLegal
from fake_retrieval import FakeEmbedder
from fastapi.testclient import TestClient
from review_env import Env, bearer
from sqlalchemy import Engine
from sqlmodel import Session, col, select

from legal_agent.api.main import create_app
from legal_agent.config import REPO_ROOT, Settings
from legal_agent.db.models import AuditLog, Contract, ContractVersion, PreferredClause
from legal_agent.drafting.intake import IntakeReply, IntakeValue
from legal_agent.knowledge.cited import CitedLawIndex
from legal_agent.knowledge.loader import load_knowledge
from legal_agent.llm.client import Usage
from legal_agent.review import ClauseClassifier
from legal_agent.review.service import ReviewToolkit
from legal_agent.storage import LocalStorage

KB = load_knowledge(REPO_ROOT / "data" / "knowledge")
SERVICE_VALUES = {
    "doi_tac": "Công ty TNHH Dịch vụ Sạch Việt",
    "doi_tac_dai_dien": "Ông Lê Minh Quân",
    "dich_vu": "vệ sinh công nghiệp tòa nhà X Tower",
    "gia_tri": "1,2 tỷ",
    "thue_gtgt": "8",
    "ngay_ky": "15/1/2027",
}


class IntakeLlm:
    model = "gia"

    def __init__(self, reply: IntakeReply) -> None:
        self.reply = reply
        self.usage = Usage()
        self.calls = 0

    def parse(self, *, system, blocks, schema, cached_blocks=0):
        self.calls += 1
        return self.reply


class DraftEnv(Env):
    llm: IntakeLlm | None = None


@pytest.fixture
def env(pg_engine: Engine, tmp_path: Path) -> Iterator[DraftEnv]:
    toolkit = ReviewToolkit(
        taxonomy=KB.taxonomy,
        items=KB.checklist.items,
        classifier=ClauseClassifier(KB.taxonomy),
        legal=FakeLegal(),
        cited_laws=CitedLawIndex(KB.cited_laws, KB.vbpl_status),
    )
    holder: list[DraftEnv] = []
    app = create_app(
        FakeEmbedder,
        settings=Settings(session_cookie_secure=False),
        engine=pg_engine,
        storage=LocalStorage(tmp_path),
        load_toolkit=lambda _s, _e: toolkit,
        llm_factory=lambda: holder[0].llm,
    )
    with TestClient(app) as client:
        assert app.state.warmup.wait(10)
        holder.append(DraftEnv(client, pg_engine))
        yield holder[0]


def _approved_clause(engine: Engine, user_id: int, *, status: str = "da_duyet", **extra) -> int:
    with Session(engine) as session:
        now = datetime.now(UTC)
        clause = PreferredClause(
            contract_type=extra.get("contract_type", "dich_vu"),
            clause_type=extra.get("clause_type", "phat_vi_pham"),
            x_party="A",
            title="Phạt chậm thực hiện",
            body="Bên B chịu phạt 0,1% giá trị phần chậm mỗi ngày, tối đa 8%; báo qua email […].",
            status=status,
            proposed_by=user_id,
            reviewed_by=user_id if status != "cho_duyet" else None,
            reviewed_at=now if status != "cho_duyet" else None,
            retired_by=user_id if status == "ngung_dung" else None,
            retired_at=now if status == "ngung_dung" else None,
            retire_note="Không dùng nữa" if status == "ngung_dung" else None,
        )
        session.add(clause)
        session.commit()
        assert clause.id is not None
        return clause.id


def _draft(env: Env, token: str, **body):
    payload = {"contract_type": "dich_vu", "values": SERVICE_VALUES} | body
    return env.client.post("/drafts", headers=bearer(token), json=payload)


def test_forms_list_x_templates_and_approved_clauses(env: DraftEnv) -> None:
    user_id, token = env.user()
    approved = _approved_clause(env.engine, user_id)
    waiting = _approved_clause(env.engine, user_id, status="cho_duyet")
    response = env.client.get("/drafts/forms", headers=bearer(token))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["intake_enabled"] is False  # chưa có LLM
    forms = {f["contract_type"]: f for f in body["forms"]}
    assert set(forms) == {"dich_vu", "mua_ban_hang_hoa", "lao_dong"}
    service = forms["dich_vu"]
    assert (service["name"], service["template"], service["blanks"]) == (
        "Hợp đồng dịch vụ",
        "MAU-DV",
        39,
    )
    assert "bên sử dụng dịch vụ" in service["x_role"]
    required = [f["key"] for f in service["fields"] if f["required"]]
    assert required == ["doi_tac", "dich_vu", "gia_tri"]
    ids = [c["id"] for c in service["preferred"]]
    assert approved in ids and waiting not in ids
    clause = next(c for c in service["preferred"] if c["id"] == approved)
    assert (clause["article"], clause["clause_type_name"]) == ("12", "Phạt vi phạm")
    assert forms["mua_ban_hang_hoa"]["name"] == "Hợp đồng mua bán hàng hóa"
    assert all(c["id"] != approved for c in forms["lao_dong"]["preferred"])


def test_a_draft_becomes_a_new_contract_with_a_word_file(env: DraftEnv) -> None:
    user_id, token = env.user()
    clause_id = _approved_clause(env.engine, user_id)
    response = _draft(env, token, preferred_ids=[clause_id], from_request=["gia_tri", "doi_tac"])
    assert response.status_code == 201, response.text
    contract = response.json()
    assert contract["title"] == "Dự thảo hợp đồng dịch vụ – Công ty TNHH Dịch vụ Sạch Việt"
    assert contract["status"] == "dang_ra_soat"
    (version,) = contract["versions"]
    assert (version["origin"], version["read_status"], version["x_party"]) == (
        "du_thao",
        "da_doc",
        "A",
    )
    assert version["file_name"] == "du-thao-dich-vu.docx"
    assert version["article_count"] == 21
    draft = version["draft"]
    assert draft["template"] == "MAU-DV"
    assert set(draft["filled"]) == set(SERVICE_VALUES)
    assert draft["from_request"] == ["doi_tac", "gia_tri"]
    assert draft["preferred"] == [{"id": clause_id, "article": "12"}]
    assert draft["blanks_after"] < draft["blanks_before"]
    assert draft["self_check"] == {"findings": [], "needs_review": []}

    file = env.client.get(f"/contracts/{contract['id']}/versions/1/file", headers=bearer(token))
    assert file.status_code == 200
    text = "\n".join(p.text for p in Document(io.BytesIO(file.content)).paragraphs)
    assert "1.200.000.000 VNĐ (bằng chữ: Một tỷ hai trăm triệu đồng)" in text
    assert "Bên B chịu phạt 0,1% giá trị phần chậm" in text and "email [●]" in text

    # nhật ký: mẫu và các con số, không có giá trị người soạn nhập
    with Session(env.engine) as session:
        row = session.exec(
            select(AuditLog).where(
                AuditLog.entity_id == contract["id"], AuditLog.action == "soan_du_thao"
            )
        ).one()
    assert row.details["mau"] == "MAU-DV" and row.details["dieu_khoan_ua_dung"] == 1
    dumped = json.dumps(row.details, ensure_ascii=False)
    assert "Sạch Việt" not in dumped and "1.200" not in dumped
    log = env.client.get(f"/contracts/{contract['id']}/audit", headers=bearer(token)).json()
    summary = next(e["summary"] for e in log["entries"] if e["action"] == "soan_du_thao")
    assert summary.startswith(
        "Soạn dự thảo phiên bản 1 từ mẫu MAU-DV: điền 6 thông tin (2 từ mô tả)"
    )

    # người khác không thấy; danh sách hợp đồng coi dự thảo là bản được rà soát
    _, other = env.user()
    assert env.client.get(f"/contracts/{contract['id']}", headers=bearer(other)).status_code == 404
    listed = env.client.get("/contracts", headers=bearer(token)).json()
    mine = next(c for c in listed if c["id"] == contract["id"])
    assert mine["latest_version"]["origin"] == "du_thao" and mine["latest_review"] is None


def test_missing_required_information_is_asked_back(env: DraftEnv) -> None:
    _, token = env.user()
    response = _draft(env, token, values={"doi_tac": "Công ty TNHH Sạch Việt"})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "Dịch vụ cần thuê" in detail and "Tổng giá trị hợp đồng" in detail
    assert "Tên doanh nghiệp" not in detail
    # chọn để trống: dự thảo giữ ô [●]
    blank = _draft(
        env, token, values={"doi_tac": "Công ty TNHH Sạch Việt"}, leave_blank=["dich_vu", "gia_tri"]
    )
    assert blank.status_code == 201, blank.text
    draft = blank.json()["versions"][0]["draft"]
    assert draft["left_blank"] == ["dich_vu", "gia_tri"] and draft["filled"] == ["doi_tac"]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"values": {**SERVICE_VALUES, "gia_tri": "sáu trăm"}}, "Tổng giá trị hợp đồng"),
        ({"values": {**SERVICE_VALUES, "bao_lanh": "15"}}, "tối đa 10"),
        ({"contract_type": "thue_nha"}, "chưa có mẫu"),
        ({"values": {**SERVICE_VALUES, "khong_co": "1"}}, "không có trên phiếu"),
        ({"leave_blank": ["khong_co"]}, "mã thông tin lạ"),
    ],
)
def test_bad_requests(env: DraftEnv, body: dict, expected: str) -> None:
    _, token = env.user()
    response = _draft(env, token, **body)
    assert response.status_code == 422
    assert expected in response.json()["detail"]


def test_only_approved_clauses_of_the_same_type_can_be_added(env: DraftEnv) -> None:
    user_id, token = env.user()
    retired = _approved_clause(env.engine, user_id, status="ngung_dung")
    labour = _approved_clause(
        env.engine, user_id, contract_type="lao_dong", clause_type="ld_tien_luong"
    )
    for clause_id in (retired, labour, 10**9):
        response = _draft(env, token, preferred_ids=[clause_id])
        assert response.status_code == 422
        assert f"#{clause_id}" in response.json()["detail"]
    with Session(env.engine) as session:
        drafts = session.exec(
            select(ContractVersion).where(col(ContractVersion.origin) == "du_thao")
        ).all()
    assert all((v.draft or {}).get("preferred") != [{"id": retired}] for v in drafts)


def test_intake_fills_the_form_from_a_description(env: DraftEnv) -> None:
    _, token = env.user()
    request = (
        "Hợp đồng dịch vụ vệ sinh, X là bên thuê, đối tác Công ty TNHH Sạch Việt, giá 600 triệu."
    )
    assert (
        env.client.post("/drafts/intake", headers=bearer(token), json={"request": request})
    ).status_code == 503  # chưa có LLM
    env.llm = IntakeLlm(
        IntakeReply(
            contract_type="dich_vu",
            x_matches=True,
            values=[
                IntakeValue(key="doi_tac", value="Công ty TNHH Sạch Việt"),
                IntakeValue(key="gia_tri", value="600 triệu"),
                IntakeValue(key="thue_gtgt", value="10"),  # không có trong mô tả
            ],
        )
    )
    forms = env.client.get("/drafts/forms", headers=bearer(token)).json()
    assert forms["intake_enabled"] is True
    response = env.client.post("/drafts/intake", headers=bearer(token), json={"request": request})
    assert response.status_code == 200, response.text
    assert response.json() == {
        "contract_type": "dich_vu",
        "x_note": None,
        "values": {"doi_tac": "Công ty TNHH Sạch Việt", "gia_tri": "600 triệu"},
        "problems": {},
        "dropped": 1,
    }
    too_long = env.client.post(
        "/drafts/intake", headers=bearer(token), json={"request": "x" * 2001}
    )
    assert too_long.status_code == 422
    assert env.llm.calls == 1


# --- Soạn tiếp từ phiếu (việc 6.5) ------------------------------------------------------------


def _continue(env: Env, token: str, contract_id: int, values: dict, **body):
    return _draft(env, token, values=values, contract_id=contract_id, **body)


def test_a_draft_is_continued_from_its_form_as_a_new_version(env: DraftEnv) -> None:
    owner_id, token = env.user()
    first_values = {k: v for k, v in SERVICE_VALUES.items() if k != "ngay_ky"}
    created = _draft(env, token, values=first_values).json()
    contract_id = created["id"]
    (v1,) = created["versions"]
    # Phiếu như người soạn đã điền, để soạn tiếp
    assert v1["draft"]["entered"] == first_values
    listed = env.client.get("/contracts", headers=bearer(token)).json()
    assert next(c for c in listed if c["id"] == contract_id)["draft_template"] == "MAU-DV"

    # Có ngày ký: soạn tiếp thành phiên bản 2, sửa tiếp từ phiên bản 1
    response = _continue(env, token, contract_id, SERVICE_VALUES, title="Không dùng tên này")
    assert response.status_code == 201, response.text
    contract = response.json()
    assert contract["title"] == created["title"]
    v2 = contract["versions"][-1]
    assert (v2["version_no"], v2["origin"], v2["parent_version_no"]) == (2, "du_thao", 1)
    assert v2["draft"]["entered"] == SERVICE_VALUES
    assert v2["draft"]["blanks_after"] < v1["draft"]["blanks_after"]
    # So hai phiên bản như bản sửa tải lên (việc 5.1)
    compared = env.client.get(f"/contracts/{contract_id}/versions/2/compare", headers=bearer(token))
    assert compared.status_code == 200, compared.text
    assert compared.json()["base_version_no"] == 1
    # Ngày ký nằm ở phần mở đầu và phụ lục; không Điều nào đổi
    changed = {s["kind"] for s in compared.json()["sections"] if s["status"] != "giu_nguyen"}
    assert "mo_dau" in changed and "dieu" not in changed
    log = env.client.get(f"/contracts/{contract_id}/audit", headers=bearer(token)).json()
    summary = next(e["summary"] for e in log["entries"] if e["action"] == "soan_du_thao")
    assert summary.startswith(
        "Soạn dự thảo phiên bản 2 (soạn tiếp từ phiên bản 1) từ mẫu MAU-DV: điền 6 thông tin"
    )

    # Phiếu không đổi gì; đổi loại hợp đồng; người khác
    same = _continue(env, token, contract_id, SERVICE_VALUES)
    assert same.status_code == 409 and "chưa đổi gì" in same.json()["detail"]
    other_type = _continue(env, token, contract_id, {"nguoi_lao_dong": "Bà Lê Thị Hoa"})
    assert (
        other_type.json()["detail"]
        == "Thông tin chưa đọc được: nguoi_lao_dong — không có trên phiếu"
    )
    labour = _draft(
        env,
        token,
        contract_type="lao_dong",
        contract_id=contract_id,
        values={},
        leave_blank=["nguoi_lao_dong", "chuc_danh", "loai_hd", "luong"],
    )
    assert labour.status_code == 409 and "không đổi được loại hợp đồng" in labour.json()["detail"]
    _, other = env.user()
    assert _continue(env, other, contract_id, SERVICE_VALUES).status_code == 404
    _, head = env.user("truong_phong")
    assert _continue(env, head, contract_id, SERVICE_VALUES).status_code == 403

    # Đang chờ duyệt: không thêm phiên bản được
    with Session(env.engine) as session:
        row = session.get_one(Contract, contract_id)
        row.status = "da_trinh"
        session.add(row)
        session.commit()
    changed = SERVICE_VALUES | {"thue_gtgt": "10"}
    assert _continue(env, token, contract_id, changed).status_code == 409
    with Session(env.engine) as session:
        row = session.get_one(Contract, contract_id)
        row.status = "dang_ra_soat"
        session.add(row)
        # Phiên bản mới nhất là bản tải lên (có thể đã sửa tay): không soạn lại từ phiếu
        latest = session.exec(
            select(ContractVersion).where(
                ContractVersion.contract_id == contract_id, ContractVersion.version_no == 2
            )
        ).one()
        session.add(
            ContractVersion(
                contract_id=contract_id,
                version_no=3,
                file_name="ban-sua.docx",
                mime_type=latest.mime_type,
                size_bytes=latest.size_bytes,
                sha256="d" * 64,
                storage_key=f"contracts/{uuid.uuid4().hex}.docx",
                read_status="da_doc",
                source_format="docx",
                parsed=latest.parsed,
                uploaded_by=owner_id,
                parent_version_id=latest.id,
            )
        )
        session.commit()
    uploaded = _continue(env, token, contract_id, changed)
    assert uploaded.status_code == 409
    assert "không phải dự thảo soạn từ phiếu" in uploaded.json()["detail"]
