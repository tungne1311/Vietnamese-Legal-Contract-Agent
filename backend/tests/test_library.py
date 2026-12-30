"""Kho điều khoản ưa dùng (việc 6.1) — docs/preferred-clauses.md.

Đề nghị từ quyết định "Sửa rồi chấp nhận", ẩn thông tin riêng, trưởng phòng duyệt / từ chối / ngừng
dùng, nhật ký, xóa hợp đồng theo yêu cầu. Bước đề xuất sửa dùng kho: test_agent.py, test_reviews.py.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from review_env import Env, Seeded, bearer, review_env
from sqlalchemy import Engine
from sqlmodel import Session, col, select

from legal_agent.contract_reader import ParsedContract, ParsedParty
from legal_agent.contract_reader.structure import build_article
from legal_agent.db.models import (
    AuditLog,
    ContractVersion,
    Decision,
    PreferredClause,
    ReviewRun,
)
from legal_agent.retrieval.templates import TemplateClause, WithPreferred
from legal_agent.review import library

# X là Bên A; Bên B có mã số thuế, người đại diện, email; khối ký tên có họ tên người ký
PARSED = ParsedContract(
    source="hd.docx",
    source_format="docx",
    title="HỢP ĐỒNG DỊCH VỤ",
    parties=[
        ParsedParty(
            role="A",
            label="BÊN A",
            name="CÔNG TY CỔ PHẦN TẬP ĐOÀN X",
            details=[("Địa chỉ", "Số 1 Tràng Tiền, Hà Nội")],
            is_x=True,
        ),
        ParsedParty(
            role="B",
            label="BÊN B",
            name="CÔNG TY TNHH DỊCH VỤ SAO MAI",
            details=[
                ("Mã số thuế", "0101234567"),
                ("Người đại diện", "Ông Trần Văn Bình – Chức vụ: Giám đốc"),
            ],
        ),
    ],
    articles=[
        build_article("5", "Phạt vi phạm", ["5.1. Bên vi phạm chịu phạt 2% giá trị hợp đồng."])
    ],
    signature=["ĐẠI DIỆN BÊN B", "Giám đốc", "Lê Thị Hoa"],
)
EDITED = (
    "Công ty TNHH Dịch vụ Sao Mai chịu phạt 8% giá trị phần nghĩa vụ bị vi phạm; thông báo vi phạm "
    "gửi Ông Trần Văn Bình qua hopdong@saomai.vn hoặc 0912 345 678."
)
ANONYMOUS = (
    "Bên B chịu phạt 8% giá trị phần nghĩa vụ bị vi phạm; thông báo vi phạm gửi Ông […] qua […] "
    "hoặc […]."
)


@pytest.fixture
def env(pg_engine: Engine, tmp_path: Path) -> Iterator[Env]:
    with review_env(pg_engine, tmp_path) as env:
        yield env


def _seed(env: Env, owner_id: int, contract_type: str | None = "dich_vu") -> Seeded:
    """Như Env.seed, thêm: hợp đồng có thông tin riêng của các bên, lần rà soát biết loại HĐ."""
    seeded = env.seed(owner_id)
    with Session(env.engine) as session:
        version = session.get_one(ContractVersion, seeded.version_id)
        version.parsed = PARSED.model_dump(mode="json")
        run = session.get_one(ReviewRun, seeded.run_id)
        run.profile = {"contract_type": contract_type, "x_role": "ben_mua", "condition": None}
        session.add_all([version, run])
        session.commit()
    return seeded


def _unique(text: str) -> str:
    """Các test của file dùng chung một database: mỗi test một câu riêng, không bị coi là trùng."""
    return f"{text} Ghi chú {uuid.uuid4().hex[:6]}."


def _edit(env: Env, token: str, finding_id: int, text: str = EDITED) -> int:
    decided = env.decide(token, finding_id, action="sua_chap_nhan", edited_text=text)
    assert decided.status_code == 201, decided.text
    return decided.json()["id"]


def _draft(env: Env, token: str, decision_id: int):
    return env.client.get(f"/decisions/{decision_id}/preferred-clause-draft", headers=bearer(token))


def _propose(env: Env, token: str, decision_id: int, **body):
    return env.client.post(
        f"/decisions/{decision_id}/preferred-clause", headers=bearer(token), json=body
    )


def _review(env: Env, token: str, clause_id: int, action: str, note: str | None = None):
    return env.client.post(
        f"/preferred-clauses/{clause_id}/review",
        headers=bearer(token),
        json={"action": action, "note": note},
    )


def _approved(env: Env) -> list[TemplateClause]:
    with Session(env.engine) as session:
        return library.approved_clauses(session)


# --- Thông tin riêng ------------------------------------------------------------------------


def test_anonymize_hides_names_ids_and_contacts_but_only_identifying_ones_block() -> None:
    assert library.anonymize(EDITED, PARSED) == ANONYMOUS
    assert library.private_info(EDITED, PARSED) == [
        "tên các bên",
        "họ tên người",
        "email",
        "số điện thoại",
    ]
    assert library.private_info("Người ký: Lê Thị Hoa; MST 0101234567.", PARSED) == [
        "họ tên người",
        "mã số thuế, số tài khoản hoặc số giấy tờ",
    ]
    # Địa chỉ của các bên: bản nháp thay sẵn, nhưng giữ lại thì là chủ ý của chuyên viên
    address = "Tranh chấp giải quyết tại Số 1 Tràng Tiền, Hà Nội."
    assert library.anonymize(address, PARSED) == "Tranh chấp giải quyết tại […]."
    assert library.private_info(address, PARSED) == []
    assert library.private_info(ANONYMOUS, PARSED) == []


# --- Đề nghị ----------------------------------------------------------------------------------


def test_owner_proposes_an_edited_clause_without_private_info(env: Env) -> None:
    owner_id, token = env.user()
    seeded = _seed(env, owner_id)
    decision_id = _edit(env, token, seeded.findings[0])

    draft = _draft(env, token, decision_id)
    assert draft.status_code == 200, draft.text
    assert draft.json() == {
        "decision_id": decision_id,
        "contract_type": "dich_vu",
        "contract_type_label": "Hợp đồng dịch vụ",
        "clause_type": "chu_the",
        "clause_type_label": draft.json()["clause_type_label"],
        "x_party": "A",
        "item": "CH-01",
        "title": draft.json()["clause_type_label"],
        "body": ANONYMOUS,
        "max_title_chars": 200,
        "max_body_chars": 1500,
    }

    # Gửi nguyên câu đã sửa: còn thông tin riêng → 422, chưa ghi gì
    leaked = _propose(env, token, decision_id, title="Phạt vi phạm", body=EDITED)
    assert leaked.status_code == 422
    assert "tên các bên, họ tên người, email, số điện thoại" in leaked.json()["detail"]
    assert _propose(env, token, decision_id, title="", body=ANONYMOUS).status_code == 422

    created = _propose(
        env, token, decision_id, title="Phạt 8% giá trị phần vi phạm", body=ANONYMOUS, note="  "
    )
    assert created.status_code == 201, created.text
    clause = created.json()
    assert clause["status"] == "cho_duyet" and clause["note"] is None
    assert (clause["contract_type"], clause["clause_type"], clause["x_party"]) == (
        "dich_vu",
        "chu_the",
        "A",
    )
    assert (clause["item"], clause["contract_id"], clause["contract_title"]) == (
        "CH-01",
        seeded.contract_id,
        "Hợp đồng thử",
    )
    assert clause["proposed_by_name"] == "Người chuyen_vien" and clause["reviewed_by"] is None

    # Một quyết định chỉ đề nghị một lần
    again = _propose(env, token, decision_id, title="Khác", body=ANONYMOUS + " Thêm.")
    assert again.status_code == 409 and "đã được đề nghị" in again.json()["detail"]
    assert _draft(env, token, decision_id).status_code == 409

    # Kết quả rà soát cho biết câu đã sửa đang chờ duyệt
    review = env.client.get(f"/reviews/{seeded.run_id}", headers=bearer(token)).json()
    decision = next(f for f in review["findings"] if f["id"] == seeded.findings[0])["decision"]
    assert decision["preferred_clause"] == {
        "id": clause["id"],
        "status": "cho_duyet",
        "review_note": None,
        "retire_note": None,
    }

    # Nhật ký của hợp đồng: mã và số, không có câu chữ
    with Session(env.engine) as session:
        log = session.exec(
            select(AuditLog).where(
                AuditLog.action == "de_nghi_kho", AuditLog.entity_id == seeded.contract_id
            )
        ).one()
    assert log.entity_type == "contract"
    assert log.details == {
        "clause_id": clause["id"],
        "item": "CH-01",
        "clause_type": "chu_the",
        "contract_type": "dich_vu",
        "source_contract_id": seeded.contract_id,
        "finding_id": seeded.findings[0],
    }
    entries = env.client.get(
        f"/contracts/{seeded.contract_id}/audit", headers=bearer(token)
    ).json()["entries"]
    assert entries[0]["summary"].startswith(
        f"Đề nghị đưa điều khoản #{clause['id']} (CH-01, "
    ) and entries[0]["summary"].endswith(") vào kho điều khoản ưa dùng")

    # Chưa duyệt: chưa dùng khi rà soát; chuyên viên khác không thấy đề nghị này
    assert _approved(env) == []
    _, other = env.user()
    assert env.client.get("/preferred-clauses", headers=bearer(other)).json() == []
    mine = env.client.get("/preferred-clauses", headers=bearer(token)).json()
    assert [c["id"] for c in mine] == [clause["id"]]


def test_only_the_current_edited_decision_of_the_owner_can_be_proposed(env: Env) -> None:
    owner_id, token = env.user()
    seeded = _seed(env, owner_id)
    accepted = env.decide(token, seeded.findings[0], action="chap_nhan").json()["id"]
    draft = _draft(env, token, accepted)
    assert draft.status_code == 409 and "Sửa rồi chấp nhận" in draft.json()["detail"]

    old = _edit(env, token, seeded.findings[0])
    _edit(env, token, seeded.findings[0], EDITED.replace("8%", "7%"))  # đổi ý
    stale = _propose(env, token, old, title="Phạt", body=ANONYMOUS)
    assert stale.status_code == 409 and "đã được thay" in stale.json()["detail"]

    _, head = env.user("truong_phong")
    current = _edit(env, token, seeded.findings[1], "Điều 9. Bảo hành 12 tháng.")
    assert _draft(env, head, current).status_code == 403  # trưởng phòng không đề nghị thay
    assert _propose(env, head, current, title="Bảo hành", body="Bảo hành.").status_code == 403
    _, other = env.user()
    assert _draft(env, other, current).status_code == 404  # không thấy hợp đồng của người khác

    # Lần rà soát không biết loại hợp đồng → không xếp vào kho được
    unknown = _seed(env, owner_id, contract_type=None)
    decision = _edit(env, token, unknown.findings[0])
    assert _draft(env, token, decision).status_code == 409


def test_head_approves_rejects_and_retires(env: Env) -> None:
    owner_id, token = env.user()
    seeded = _seed(env, owner_id)
    body = _unique(ANONYMOUS)
    first = _propose(
        env, token, _edit(env, token, seeded.findings[0]), title="Phạt 8%", body=body
    ).json()
    warranty = _unique("Điều 9. Bảo hành 12 tháng kể từ ngày nghiệm thu.")
    second = _propose(
        env,
        token,
        _edit(env, token, seeded.findings[1], warranty),
        title="Bảo hành",
        body=warranty,
    ).json()
    ids = {first["id"], second["id"]}
    _, head = env.user("truong_phong")

    assert _review(env, token, first["id"], "duyet").status_code == 403  # chuyên viên
    assert _review(env, head, first["id"], "tu_choi").status_code == 422  # thiếu lý do
    assert _review(env, head, 10**9, "duyet").status_code == 404

    approved = _review(env, head, first["id"], "duyet")
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "da_duyet"
    assert approved.json()["reviewed_by_name"] == "Người truong_phong"
    assert _review(env, head, first["id"], "duyet").status_code == 409  # bấm hai lần
    rejected = _review(env, head, second["id"], "tu_choi", "Chỉ hợp với hợp đồng này")
    assert rejected.json()["status"] == "tu_choi"
    assert rejected.json()["review_note"] == "Chỉ hợp với hợp đồng này"
    assert _review(env, head, second["id"], "duyet").status_code == 409

    # Chỉ điều khoản đã duyệt được bước đề xuất sửa dùng
    (offered,) = [c for c in _approved(env) if c.order in ids]
    assert (offered.body, offered.title, offered.preferred) == (body, "Phạt 8%", True)
    assert (offered.contract_type, offered.clause_types, offered.x_party) == (
        "dich_vu",
        ("chu_the",),
        "A",
    )
    assert offered.text == f"Phạt 8%\n{body}"

    # Chuyên viên khác thấy điều khoản đã duyệt, không thấy hợp đồng gốc, không thấy đề nghị bị
    # từ chối của người khác
    _, other = env.user()
    shown = env.client.get("/preferred-clauses", headers=bearer(other)).json()
    assert [(c["id"], c["contract_id"]) for c in shown if c["id"] in ids] == [(first["id"], None)]
    listed = env.client.get(
        "/preferred-clauses", params={"status": "tu_choi"}, headers=bearer(head)
    ).json()
    assert [c["id"] for c in listed if c["id"] in ids] == [second["id"]]

    assert _review(env, head, first["id"], "ngung_dung").status_code == 422
    retired = _review(env, head, first["id"], "ngung_dung", "Luật mới đổi mức phạt")
    assert retired.json()["status"] == "ngung_dung"
    assert retired.json()["retired_by_name"] == "Người truong_phong"
    assert retired.json()["reviewed_by_name"] == "Người truong_phong"  # vẫn còn người đã duyệt
    assert [c for c in _approved(env) if c.order in ids] == []

    review = env.client.get(f"/reviews/{seeded.run_id}", headers=bearer(token)).json()
    briefs = {f["id"]: f["decision"]["preferred_clause"] for f in review["findings"][:2]}
    assert briefs[seeded.findings[0]]["status"] == "ngung_dung"
    assert briefs[seeded.findings[1]]["review_note"] == "Chỉ hợp với hợp đồng này"

    page = env.client.get("/audit", params={"group": "kho_dieu_khoan"}, headers=bearer(head)).json()
    entries = [e for e in page["entries"] if e["details"]["clause_id"] in ids]
    assert [(e["action"], e["group"]) for e in entries] == [
        ("ngung_dung_kho", "kho_dieu_khoan"),
        ("tu_choi_kho", "kho_dieu_khoan"),
        ("duyet_kho", "kho_dieu_khoan"),
    ]
    assert entries[2]["summary"].startswith(f"Duyệt điều khoản #{first['id']} (CH-01")
    accounts = env.client.get("/audit", params={"group": "tai_khoan"}, headers=bearer(head)).json()[
        "entries"
    ]
    assert not {e["action"] for e in accounts} & {"duyet_kho", "tu_choi_kho", "ngung_dung_kho"}


def test_same_clause_twice_is_refused_and_carried_decisions_keep_their_clause(env: Env) -> None:
    owner_id, token = env.user()
    seeded = _seed(env, owner_id)
    body = _unique(ANONYMOUS)
    clause = _propose(
        env, token, _edit(env, token, seeded.findings[0]), title="Phạt", body=body
    ).json()
    # Cùng câu chữ (khác khoảng trắng, chữ hoa) từ quyết định khác: kho đã có
    other = _edit(env, token, seeded.findings[1], "Điều 9. Bảo hành.")
    twice = _propose(env, token, other, title="Phạt", body=f"  {body.upper()} ")
    assert twice.status_code == 409 and f"#{clause['id']}" in twice.json()["detail"]

    # Quyết định giữ từ lần rà soát bản trước (việc 5.2) mang điều khoản của quyết định gốc
    with Session(env.engine) as session:
        row = session.get_one(PreferredClause, clause["id"])
        assert row.decision_id is not None
        root = session.get_one(Decision, row.decision_id)
        copy = Decision(
            finding_id=seeded.findings[2],
            decided_by=owner_id,
            action=root.action,
            edited_text=root.edited_text,
            carried_from_id=root.id,
        )
        session.add(copy)
        session.commit()
        session.refresh(copy)
        found = library.clauses_of_decisions(session, [copy])
    assert found[copy.id].id == clause["id"]
    copied = _propose(env, token, copy.id, title="Phạt", body=_unique(ANONYMOUS))
    assert copied.status_code == 409


def test_deleting_the_contract_keeps_only_approved_clauses(env: Env) -> None:
    owner_id, token = env.user()
    seeded = _seed(env, owner_id)
    kept = _propose(
        env, token, _edit(env, token, seeded.findings[0]), title="Phạt", body=_unique(ANONYMOUS)
    ).json()
    warranty = _unique("Điều 9. Bảo hành.")
    pending = _propose(
        env,
        token,
        _edit(env, token, seeded.findings[1], warranty),
        title="Bảo hành",
        body=warranty,
    ).json()
    _, head = env.user("truong_phong")
    assert _review(env, head, kept["id"], "duyet").status_code == 200

    deleted = env.client.delete(f"/contracts/{seeded.contract_id}", headers=bearer(head))
    assert deleted.status_code == 200, deleted.text
    with Session(env.engine) as session:
        rows = session.exec(
            select(PreferredClause).where(col(PreferredClause.id).in_([kept["id"], pending["id"]]))
        ).all()
    assert [(r.id, r.status, r.contract_id, r.decision_id) for r in rows] == [
        (kept["id"], "da_duyet", None, None)
    ]
    [shown] = [
        c
        for c in env.client.get("/preferred-clauses", headers=bearer(head)).json()
        if c["id"] == kept["id"]
    ]
    assert (shown["contract_id"], shown["contract_title"]) == (None, None)


# --- Chọn điều khoản cho bước đề xuất sửa ------------------------------------------------------


def _clause(body: str, contract_type: str = "dich_vu", clause_type: str = "cham_dut", order=1):
    return TemplateClause(
        template_id="KHO",
        contract_type=contract_type,
        x_party="A",
        article="",
        title="Chấm dứt",
        clause_types=(clause_type,),
        body=body,
        order=order,
        preferred=True,
    )


class _Base:
    def __init__(self) -> None:
        self.asked: list[tuple[str, str, int]] = []

    def find(self, contract_type, clause_type, query, limit=2):
        self.asked.append((contract_type, clause_type, limit))
        return [_clause("Điều mẫu", order=99)]


class _Embedder:
    """Vector theo từ khóa: "chấm dứt" và "phạt" — đủ để xếp hạng."""

    fingerprint = "test"
    dimension = 2

    def __init__(self) -> None:
        self.texts: list[str] = []

    def embed(self, texts):
        import numpy as np

        self.texts += list(texts)
        return np.array(
            [[t.lower().count("chấm dứt") + 0.1, t.lower().count("phạt")] for t in texts],
            dtype=np.float32,
        )


def test_preferred_clauses_come_first_and_only_for_the_same_types() -> None:
    clauses = [
        _clause("Bên vi phạm chịu phạt.", order=1),
        _clause("Mỗi Bên được chấm dứt khi Bên kia vi phạm.", order=2),
        _clause("Chấm dứt hợp đồng mua bán.", contract_type="mua_ban_hang_hoa", order=3),
        _clause("Phạt vi phạm.", clause_type="phat_vi_pham", order=4),
    ]
    base, embedder, vectors = _Base(), _Embedder(), {}
    source = WithPreferred(base, clauses, embedder, vectors)
    found = source.find("dich_vu", "cham_dut", "đơn phương chấm dứt", limit=1)
    assert [c.order for c in found] == [2, 99]  # sát đoạn rủi ro nhất, rồi Điều mẫu
    assert base.asked == [("dich_vu", "cham_dut", 1)]
    # vector của điều khoản nhớ giữa các lần tìm (dùng chung giữa các lần rà soát)
    WithPreferred(None, clauses, embedder, vectors).find("dich_vu", "cham_dut", "phạt", limit=2)
    assert embedder.texts.count(clauses[1].embedding_text) == 1
    assert WithPreferred(None, clauses).find("lao_dong", "cham_dut", "x") == []
