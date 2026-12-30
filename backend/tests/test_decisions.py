"""Chấp nhận / Từ chối / Sửa rồi chấp nhận (việc 2.5) — docs/decisions.md.

Dữ liệu rà soát tạo thẳng trong database tạm (conftest.pg_engine); không có server thì tự bỏ qua.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from review_env import Env, bearer, review_env
from sqlalchemy import Engine
from sqlmodel import Session, col, select

from legal_agent.db.models import AuditLog, Contract, ContractVersion, Decision
from legal_agent.db.models import Finding as FindingRow

REASON = "Đã thương lượng với đối tác, chấp nhận điều khoản này"
EDITED = "Bên B chịu phạt 8% giá trị phần nghĩa vụ bị vi phạm."


@pytest.fixture
def env(pg_engine: Engine, tmp_path: Path) -> Iterator[Env]:
    with review_env(pg_engine, tmp_path) as env:
        yield env


def test_accept_reject_edit_and_history(env: Env) -> None:
    owner_id, token = env.user()
    seeded = env.seed(owner_id)
    thay = seeded.findings[0]

    accepted = env.decide(token, thay, action="chap_nhan")
    assert accepted.status_code == 201, accepted.text
    assert accepted.json() | {"id": 0, "created_at": None} == {
        "id": 0,
        "finding_id": thay,
        "action": "chap_nhan",
        "reason": None,
        "edited_text": None,
        "decided_by": owner_id,
        "decided_by_name": "Người chuyen_vien",
        "created_at": None,
        "carried_from_id": None,  # quyết định mới, không giữ từ lần rà soát bản trước
        "preferred_clause": None,  # chưa đề nghị đưa vào kho điều khoản ưa dùng (việc 6.1)
    }
    again = env.decide(token, thay, action="chap_nhan")  # bấm hai lần
    assert again.status_code == 200 and again.json()["id"] == accepted.json()["id"]

    # Đổi ý: từ chối phải có lý do
    for reason in (None, "", "   "):
        assert env.decide(token, thay, action="tu_choi", reason=reason).status_code == 422
    rejected = env.decide(token, thay, action="tu_choi", reason=f"  {REASON}  ")
    assert rejected.status_code == 201 and rejected.json()["reason"] == REASON

    # Sửa rồi chấp nhận phải có câu đã sửa; chỉ hành động này mới gửi kèm câu sửa
    assert env.decide(token, thay, action="sua_chap_nhan").status_code == 422
    assert env.decide(token, thay, action="chap_nhan", edited_text=EDITED).status_code == 422
    edited = env.decide(token, thay, action="sua_chap_nhan", edited_text=EDITED)
    assert edited.status_code == 201 and edited.json()["edited_text"] == EDITED

    history = env.client.get(f"/findings/{thay}/decisions", headers=bearer(token)).json()
    assert [d["action"] for d in history] == ["chap_nhan", "tu_choi", "sua_chap_nhan"]

    review = env.client.get(f"/reviews/{seeded.run_id}", headers=bearer(token)).json()
    current = {f["id"]: f["decision"] for f in review["findings"]}
    assert current[thay]["action"] == "sua_chap_nhan" and current[thay]["edited_text"] == EDITED
    assert current[seeded.findings[1]] is None
    assert review["decided_count"] == 1
    assert review["decision_counts"] == {
        "chap_nhan": 0,
        "tu_choi": 0,
        "sua_chap_nhan": 1,
        "chua_quyet_dinh": 2,
    }

    # Nhật ký: mỗi quyết định mới một dòng, không có lý do hay câu đã sửa (nội dung hợp đồng)
    with Session(env.engine) as session:
        logs = session.exec(
            select(AuditLog)
            .where(AuditLog.action == "quyet_dinh", AuditLog.entity_id == seeded.contract_id)
            .order_by(col(AuditLog.id))
        ).all()
    assert [log.details["action"] for log in logs] == ["chap_nhan", "tu_choi", "sua_chap_nhan"]
    assert REASON not in repr([log.details for log in logs])
    assert EDITED not in repr([log.details for log in logs])


def test_every_kind_of_finding_can_be_decided(env: Env) -> None:
    owner_id, token = env.user()
    seeded = env.seed(owner_id)
    thay, chen, plain = seeded.findings
    assert env.decide(token, thay, action="chap_nhan").status_code == 201
    assert env.decide(token, chen, action="sua_chap_nhan", edited_text=EDITED).status_code == 201
    assert env.decide(token, plain, action="tu_choi", reason=REASON).status_code == 201
    review = env.client.get(f"/reviews/{seeded.run_id}", headers=bearer(token)).json()
    assert review["decided_count"] == 3 and review["decision_counts"]["chua_quyet_dinh"] == 0


def test_manager_sees_decisions_but_cannot_make_them(env: Env) -> None:
    owner_id, staff = env.user()
    _, manager = env.user("truong_phong")
    _, other = env.user()
    seeded = env.seed(owner_id)
    thay = seeded.findings[0]
    env.decide(staff, thay, action="chap_nhan")
    env.decide(staff, thay, action="tu_choi", reason=REASON)

    denied = env.decide(manager, thay, action="chap_nhan")
    assert denied.status_code == 403 and "trưởng phòng duyệt" in denied.json()["detail"]

    listed = env.client.get(f"/contracts/{seeded.contract_id}/decisions", headers=bearer(manager))
    assert listed.status_code == 200
    assert [(d["action"], d["is_current"], d["reason"]) for d in listed.json()] == [
        ("tu_choi", True, REASON),
        ("chap_nhan", False, None),
    ]
    first = listed.json()[0]
    assert first["item"] == "CH-01" and first["article"] == "5" and first["severity"] == "cao"
    assert first["run_id"] == seeded.run_id and first["version_no"] == 1
    assert first["decided_by_name"] == "Người chuyen_vien"
    assert env.client.get(f"/findings/{thay}/decisions", headers=bearer(manager)).status_code == 200

    # Chuyên viên khác không thấy hợp đồng → 404 ở mọi chỗ
    assert env.decide(other, thay, action="chap_nhan").status_code == 404
    assert env.client.get(f"/findings/{thay}/decisions", headers=bearer(other)).status_code == 404
    url = f"/contracts/{seeded.contract_id}/decisions"
    assert env.client.get(url, headers=bearer(other)).status_code == 404


def test_decisions_lock_once_the_contract_is_submitted(env: Env) -> None:
    owner_id, token = env.user()
    seeded = env.seed(owner_id)

    def set_status(value: str) -> None:
        with Session(env.engine) as session:
            contract = session.get_one(Contract, seeded.contract_id)
            contract.status = value
            session.add(contract)
            session.commit()

    for locked in ("da_trinh", "da_duyet"):
        set_status(locked)
        response = env.decide(token, seeded.findings[0], action="chap_nhan")
        assert response.status_code == 409 and "không đổi quyết định" in response.json()["detail"]
    set_status("tra_lai")  # trưởng phòng trả lại → chuyên viên sửa tiếp
    assert env.decide(token, seeded.findings[0], action="chap_nhan").status_code == 201


def test_only_the_latest_review_and_version_can_be_decided(env: Env) -> None:
    owner_id, token = env.user()
    seeded = env.seed(owner_id)
    newer = env.new_run(seeded, owner_id)
    old = env.decide(token, seeded.findings[0], action="chap_nhan")
    assert old.status_code == 409 and "lần rà soát mới hơn" in old.json()["detail"]
    assert env.decide(token, newer.findings[0], action="chap_nhan").status_code == 201

    with Session(env.engine) as session:  # tải lên phiên bản 2
        version = session.get_one(ContractVersion, seeded.version_id)
        session.add(
            ContractVersion(
                **version.model_dump(exclude={"id", "version_no", "storage_key", "created_at"}),
                version_no=2,
                storage_key=f"contracts/{uuid.uuid4().hex}.docx",
            )
        )
        session.commit()
    response = env.decide(token, newer.findings[0], action="tu_choi", reason=REASON)
    assert response.status_code == 409 and "phiên bản mới hơn" in response.json()["detail"]


def test_bad_requests(env: Env) -> None:
    owner_id, token = env.user()
    seeded = env.seed(owner_id)
    assert env.decide(token, 999999, action="chap_nhan").status_code == 404
    assert env.decide(token, seeded.findings[0], action="dong_y").status_code == 422
    too_long = env.decide(token, seeded.findings[0], action="tu_choi", reason="x" * 2001)
    assert too_long.status_code == 422
    with Session(env.engine) as session:  # yêu cầu sai không để lại dòng nào
        rows = session.exec(
            select(Decision).where(col(Decision.finding_id).in_(seeded.findings))
        ).all()
    assert rows == []


def test_decision_touches_the_contract(env: Env) -> None:
    owner_id, token = env.user()
    seeded = env.seed(owner_id)
    with Session(env.engine) as session:
        before = session.get_one(Contract, seeded.contract_id).updated_at
    env.decide(token, seeded.findings[0], action="chap_nhan")
    with Session(env.engine) as session:
        after = session.get_one(Contract, seeded.contract_id).updated_at
    assert after > before  # danh sách hợp đồng xếp theo lần cập nhật gần nhất


def test_illegal_findings_are_counted_and_rejections_flagged(env: Env) -> None:
    """Cảnh báo trái luật (việc 5.3): đếm riêng, và đếm số điều khoản trái luật bị Từ chối sửa."""
    owner_id, token = env.user()
    seeded = env.seed(owner_id)
    illegal, other, _ = seeded.findings
    with Session(env.engine) as session:
        for finding_id, kind in ((illegal, "trai_luat"), (other, "bat_loi")):
            row = session.get_one(FindingRow, finding_id)
            row.risk_kind = kind
            session.add(row)
        session.commit()

    def summary() -> dict:
        return env.client.get(f"/reviews/{seeded.run_id}", headers=bearer(token)).json()

    review = summary()
    assert (review["illegal_count"], review["illegal_rejected"]) == (1, 0)
    kinds = {f["id"]: f["risk_kind"] for f in review["findings"]}
    assert kinds == {illegal: "trai_luat", other: "bat_loi", seeded.findings[2]: None}

    # Từ chối sửa điều khoản trái luật: trưởng phòng cần thấy hợp đồng giữ nguyên điều khoản đó
    assert env.decide(token, illegal, action="tu_choi", reason=REASON).status_code == 201
    assert env.decide(token, other, action="tu_choi", reason=REASON).status_code == 201
    assert (summary()["illegal_count"], summary()["illegal_rejected"]) == (1, 1)
    listed = env.client.get("/contracts", headers=bearer(token)).json()
    latest = next(c for c in listed if c["id"] == seeded.contract_id)["latest_review"]
    assert (latest["illegal_count"], latest["illegal_rejected"]) == (1, 1)
    # Nhật ký nêu rõ quyết định trên cảnh báo trái luật (chỉ mã, không nội dung)
    with Session(env.engine) as session:
        flags = session.exec(
            select(AuditLog.details)
            .where(AuditLog.action == "quyet_dinh", AuditLog.entity_id == seeded.contract_id)
            .order_by(col(AuditLog.id))
        ).all()
    assert [d.get("trai_luat") for d in flags] == [True, None]

    # Đổi ý: chấp nhận đoạn sửa → không còn bị đếm là giữ nguyên
    assert env.decide(token, illegal, action="chap_nhan").status_code == 201
    assert summary()["illegal_rejected"] == 0

    # "Cần xem xét" của item trái luật chưa phải kết luận: không đếm
    with Session(env.engine) as session:
        row = session.get_one(FindingRow, illegal)
        row.outcome = "needs_review"
        session.add(row)
        session.commit()
    assert summary()["illegal_count"] == 0
