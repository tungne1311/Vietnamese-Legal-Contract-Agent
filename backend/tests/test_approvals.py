"""Trình trưởng phòng / duyệt / trả lại (việc 4.1) — docs/approvals.md.

Dữ liệu rà soát tạo thẳng trong database tạm (tests/review_env.py); không có server thì tự bỏ qua.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from review_env import Env, Seeded, bearer, review_env
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, col, select

from legal_agent.contract_reader import read_contract
from legal_agent.db.models import DOCX_MIME, AuditLog, Contract, ContractVersion, ReviewRun
from legal_agent.review import approvals, decisions, runs
from legal_agent.storage import LocalStorage, StorageError

NOTE = "Đối tác đề nghị giữ mức phạt 5%, cần cân nhắc lại Điều 9"


@pytest.fixture
def env(pg_engine: Engine, tmp_path: Path) -> Iterator[Env]:
    with review_env(pg_engine, tmp_path) as env:
        yield env


def _act(env: Env, token: str, contract_id: int, action: str, comment: str | None = None):
    body = {"action": action} | ({"comment": comment} if comment is not None else {})
    return env.client.post(f"/contracts/{contract_id}/approvals", headers=bearer(token), json=body)


def _decide_all(env: Env, token: str, seeded: Seeded) -> None:
    for finding in seeded.findings:
        assert env.decide(token, finding, action="chap_nhan").status_code in (200, 201)


def _status(env: Env, contract_id: int) -> str:
    with Session(env.engine) as session:
        return session.get_one(Contract, contract_id).status


def test_submit_then_approve(env: Env) -> None:
    owner_id, token = env.user()
    _, manager = env.user("truong_phong")
    seeded = env.seed(owner_id)
    _decide_all(env, token, seeded)

    submitted = _act(env, token, seeded.contract_id, "trinh", "Đã xem kỹ phần phạt vi phạm")
    assert submitted.status_code == 201
    body = submitted.json()
    assert body["status"] == "da_trinh"
    assert body["approval"]["action"] == "trinh" and body["approval"]["version_no"] == 1
    assert body["approval"]["actor_name"] == "Người chuyen_vien"

    # Đã trình: khóa quyết định và rà soát lại, kể cả gọi thẳng API
    locked = env.decide(token, seeded.findings[0], action="tu_choi", reason="Đổi ý")
    assert locked.status_code == 409 and "đang chờ duyệt" in locked.json()["detail"]
    rerun = env.client.post(
        f"/contracts/{seeded.contract_id}/versions/1/reviews", headers=bearer(token)
    )
    assert rerun.status_code == 409 and "không rà soát lại" in rerun.json()["detail"]

    # Trưởng phòng thấy hợp đồng trong hàng chờ "đã trình"
    queue = env.client.get("/contracts", params={"status": "da_trinh"}, headers=bearer(manager))
    assert seeded.contract_id in [c["id"] for c in queue.json()]

    approved = _act(env, manager, seeded.contract_id, "duyet")
    assert approved.status_code == 201 and approved.json()["status"] == "da_duyet"
    assert _status(env, seeded.contract_id) == "da_duyet"

    history = env.client.get(
        f"/contracts/{seeded.contract_id}/approvals", headers=bearer(token)
    ).json()
    assert [(h["action"], h["actor_name"]) for h in history] == [
        ("trinh", "Người chuyen_vien"),
        ("duyet", "Người truong_phong"),
    ]
    assert history[0]["comment"] == "Đã xem kỹ phần phạt vi phạm" and history[1]["comment"] is None

    # Nhật ký: ai, lúc nào, chuyển trạng thái nào — không chép nhận xét
    with Session(env.engine) as session:
        logs = session.exec(
            select(AuditLog)
            .where(
                AuditLog.entity_id == seeded.contract_id,
                col(AuditLog.action).in_(["trinh", "duyet"]),
            )
            .order_by(col(AuditLog.id))
        ).all()
    assert [(log.action, log.details["from"], log.details["to"]) for log in logs] == [
        ("trinh", "dang_ra_soat", "da_trinh"),
        ("duyet", "da_trinh", "da_duyet"),
    ]
    assert logs[0].details["run_id"] == seeded.run_id
    assert all("Đã xem kỹ" not in str(log.details) for log in logs)


def test_return_with_comment_reopens_the_contract(env: Env) -> None:
    owner_id, token = env.user()
    _, manager = env.user("truong_phong")
    seeded = env.seed(owner_id)
    _decide_all(env, token, seeded)
    assert _act(env, token, seeded.contract_id, "trinh").status_code == 201

    # Trả lại bắt buộc có nhận xét (khoảng trắng không tính)
    for empty in (None, "   "):
        assert _act(env, manager, seeded.contract_id, "tra_lai", empty).status_code == 422
    returned = _act(env, manager, seeded.contract_id, "tra_lai", f"  {NOTE}  ")
    assert returned.status_code == 201 and returned.json()["status"] == "tra_lai"
    assert returned.json()["approval"]["comment"] == NOTE

    # Chuyên viên đọc được nhận xét, đổi quyết định, rồi trình lại
    history = env.client.get(f"/contracts/{seeded.contract_id}/approvals", headers=bearer(token))
    assert history.json()[-1]["comment"] == NOTE
    changed = env.decide(token, seeded.findings[0], action="tu_choi", reason="Giữ mức phạt 5%")
    assert changed.status_code == 201
    assert _act(env, token, seeded.contract_id, "trinh").json()["status"] == "da_trinh"
    actions = [
        h["action"]
        for h in env.client.get(
            f"/contracts/{seeded.contract_id}/approvals", headers=bearer(manager)
        ).json()
    ]
    assert actions == ["trinh", "tra_lai", "trinh"]


def test_cannot_submit_before_every_finding_is_decided(env: Env) -> None:
    owner_id, token = env.user()
    seeded = env.seed(owner_id)

    first = _act(env, token, seeded.contract_id, "trinh")
    assert first.status_code == 409 and "Còn 3 đề xuất chưa quyết định" in first.json()["detail"]
    env.decide(token, seeded.findings[0], action="chap_nhan")
    env.decide(token, seeded.findings[1], action="tu_choi", reason="Không cần")
    assert "Còn 1 đề xuất" in _act(env, token, seeded.contract_id, "trinh").json()["detail"]

    # Rà soát lại → phải quyết định trên kết quả mới
    env.decide(token, seeded.findings[2], action="chap_nhan")
    newer = env.new_run(seeded, owner_id)
    assert "Còn 3 đề xuất" in _act(env, token, seeded.contract_id, "trinh").json()["detail"]

    # Đang có lần rà soát chạy → chờ xong
    _decide_all(env, token, newer)
    with Session(env.engine) as session:
        session.add(ReviewRun(version_id=seeded.version_id, started_by=owner_id))
        session.commit()
    running = _act(env, token, seeded.contract_id, "trinh")
    assert running.status_code == 409 and "Đang rà soát" in running.json()["detail"]
    assert _status(env, seeded.contract_id) == "dang_ra_soat"


def test_contract_without_findings_can_be_submitted(env: Env) -> None:
    owner_id, token = env.user()
    seeded = env.seed(owner_id)
    with Session(env.engine) as session:
        run = ReviewRun(
            version_id=seeded.version_id,
            started_by=owner_id,
            status="xong",
            finished_at=datetime.now(UTC),
        )
        session.add(run)
        session.commit()
    assert _act(env, token, seeded.contract_id, "trinh").status_code == 201


def test_contract_never_reviewed_cannot_be_submitted(env: Env) -> None:
    owner_id, token = env.user()
    seeded = env.seed(owner_id)
    with Session(env.engine) as session:  # phiên bản 2 mới tải lên, chưa rà soát
        version = session.get_one(ContractVersion, seeded.version_id)
        session.add(
            ContractVersion(
                **version.model_dump(exclude={"id", "version_no", "storage_key", "created_at"}),
                version_no=2,
                storage_key="contracts/v2.docx",
            )
        )
        session.commit()
    response = _act(env, token, seeded.contract_id, "trinh")
    assert response.status_code == 409 and "Chưa rà soát" in response.json()["detail"]


def test_who_can_do_what(env: Env) -> None:
    owner_id, owner = env.user()
    _, other = env.user()
    manager_id, manager = env.user("truong_phong")
    seeded = env.seed(owner_id)
    _decide_all(env, owner, seeded)

    # Trưởng phòng không trình thay; chuyên viên khác không thấy hợp đồng
    assert _act(env, manager, seeded.contract_id, "trinh").status_code == 403
    assert _act(env, other, seeded.contract_id, "trinh").status_code == 404
    url = f"/contracts/{seeded.contract_id}/approvals"
    assert env.client.get(url, headers=bearer(other)).status_code == 404
    # Chưa trình thì chưa duyệt được
    not_yet = _act(env, manager, seeded.contract_id, "duyet")
    assert not_yet.status_code == 409 and "chưa được trình" in not_yet.json()["detail"]

    assert _act(env, owner, seeded.contract_id, "trinh").status_code == 201
    twice = _act(env, owner, seeded.contract_id, "trinh")
    assert twice.status_code == 409 and "đã trình" in twice.json()["detail"]
    # Chuyên viên không tự duyệt / trả lại hợp đồng của mình, kể cả gọi thẳng API (FR-02)
    for action, comment in (("duyet", None), ("tra_lai", NOTE)):
        denied = _act(env, owner, seeded.contract_id, action, comment)
        assert denied.status_code == 403 and "trưởng phòng" in denied.json()["detail"]
    assert _status(env, seeded.contract_id) == "da_trinh"

    assert _act(env, manager, seeded.contract_id, "duyet").status_code == 201
    for action, comment in (("duyet", None), ("tra_lai", NOTE)):
        done = _act(env, manager, seeded.contract_id, action, comment)
        assert done.status_code == 409 and "đã được duyệt" in done.json()["detail"]

    # Trưởng phòng tự tải hợp đồng lên thì cũng là người phụ trách → trình được
    mine = env.seed(manager_id)
    _decide_all(env, manager, mine)
    assert _act(env, manager, mine.contract_id, "trinh").status_code == 201


def test_bad_requests(env: Env) -> None:
    owner_id, token = env.user()
    seeded = env.seed(owner_id)
    assert _act(env, token, seeded.contract_id, "xoa").status_code == 422
    too_long = _act(env, token, seeded.contract_id, "trinh", "x" * 4001)
    assert too_long.status_code == 422
    assert _act(env, token, 10**9, "trinh").status_code == 404
    assert env.client.post(f"/contracts/{seeded.contract_id}/approvals", json={}).status_code == 401


def test_review_cannot_start_on_a_submitted_contract(env: Env) -> None:
    """start_run kiểm tra lại khi đã khóa dòng hợp đồng — không chen được vào giữa lúc trình."""
    owner_id, token = env.user()
    seeded = env.seed(owner_id)
    _decide_all(env, token, seeded)
    assert _act(env, token, seeded.contract_id, "trinh").status_code == 201
    with Session(env.engine) as session:
        contract = session.get_one(Contract, seeded.contract_id)
        version = session.get_one(ContractVersion, seeded.version_id)
        with pytest.raises(runs.ContractLocked):
            runs.start_run(session, contract, version, owner_id, llm_model=None, llm_effort=None)
        running = session.exec(
            select(ReviewRun).where(
                ReviewRun.version_id == seeded.version_id, ReviewRun.status == "dang_chay"
            )
        ).all()
    assert running == []


def test_submit_waits_while_a_decision_is_being_written(env: Env) -> None:
    """Quyết định đang ghi giữ khóa dòng hợp đồng → lúc trình phải chờ, không chen ngang được."""
    owner_id, token = env.user()
    seeded = env.seed(owner_id)
    _decide_all(env, token, seeded)
    with Session(env.engine) as deciding, Session(env.engine) as submitting:
        contract = deciding.get_one(Contract, seeded.contract_id)
        version = deciding.get_one(ContractVersion, seeded.version_id)
        run = deciding.get_one(ReviewRun, seeded.run_id)
        decisions.check_can_decide(deciding, owner_id, contract, version, run)  # giữ khóa
        submitting.exec(text("SET LOCAL lock_timeout = '300ms'"))
        same = submitting.get_one(Contract, seeded.contract_id)
        with pytest.raises(OperationalError, match="lock timeout"):
            approvals.transition(
                submitting, contract=same, user_id=owner_id, role="chuyen_vien", action="trinh"
            )
        submitting.rollback()
        deciding.rollback()  # nhả khóa → trình được
        assert _act(env, token, seeded.contract_id, "trinh").status_code == 201


def test_list_shows_the_queue_details(env: Env) -> None:
    """Hàng chờ của trưởng phòng: ai trình, lúc nào, ghi chú gì, đã quyết định ra sao."""
    owner_id, token = env.user()
    _, manager = env.user("truong_phong")
    seeded = env.seed(owner_id)
    untouched = env.seed(owner_id)
    thay, chen, plain = seeded.findings
    env.decide(token, thay, action="chap_nhan")
    env.decide(token, chen, action="tu_choi", reason="Không cần")
    env.decide(token, chen, action="sua_chap_nhan", edited_text="Điều 9. Bảo hành 12 tháng.")
    env.decide(token, plain, action="tu_choi", reason="Đã thương lượng")
    assert _act(env, token, seeded.contract_id, "trinh", NOTE).status_code == 201

    queue = env.client.get("/contracts", params={"status": "da_trinh"}, headers=bearer(manager))
    [item] = [c for c in queue.json() if c["id"] == seeded.contract_id]
    assert item["last_approval"]["action"] == "trinh"
    assert item["last_approval"]["comment"] == NOTE
    assert item["last_approval"]["actor_name"] == "Người chuyen_vien"
    # Quyết định HIỆN HÀNH: NB đổi từ "từ chối" sang "sửa" chỉ tính một lần
    assert item["latest_review"]["decision_counts"] == {
        "chap_nhan": 1,
        "tu_choi": 1,
        "sua_chap_nhan": 1,
        "chua_quyet_dinh": 0,
    }
    assert item["latest_review"]["decided_count"] == 3

    everything = env.client.get("/contracts", headers=bearer(manager)).json()
    [other] = [c for c in everything if c["id"] == untouched.contract_id]
    assert other["last_approval"] is None
    assert other["latest_review"]["decision_counts"]["chua_quyet_dinh"] == 3

    assert _act(env, manager, seeded.contract_id, "tra_lai", "Xem lại Điều 9").status_code == 201
    mine = env.client.get("/contracts", headers=bearer(token)).json()
    [returned] = [c for c in mine if c["id"] == seeded.contract_id]
    assert returned["status"] == "tra_lai"
    assert returned["last_approval"]["action"] == "tra_lai"
    assert returned["last_approval"]["comment"] == "Xem lại Điều 9"
    assert returned["last_approval"]["actor_name"] == "Người truong_phong"


# --- Phiên bản đã duyệt (việc 4.3) --------------------------------------------------------


def _approve(env: Env, token: str, manager: str, seeded: Seeded) -> dict:
    assert _act(env, token, seeded.contract_id, "trinh").status_code == 201
    approved = _act(env, manager, seeded.contract_id, "duyet")
    assert approved.status_code == 201, approved.text
    return approved.json()


def _content(env: Env, token: str, contract_id: int, version_no: int) -> dict:
    url = f"/contracts/{contract_id}/versions/{version_no}/content"
    response = env.client.get(url, headers=bearer(token))
    assert response.status_code == 200
    return response.json()


def test_approving_creates_a_version_with_the_accepted_changes(env: Env, tmp_path: Path) -> None:
    owner_id, token = env.user()
    _, manager = env.user("truong_phong")
    seeded = env.seed(owner_id)
    thay, chen, plain = seeded.findings
    env.decide(token, thay, action="chap_nhan")
    env.decide(
        token, chen, action="sua_chap_nhan", edited_text="Điều 9. Bảo hành\nBảo hành 12 tháng."
    )
    env.decide(token, plain, action="tu_choi", reason="Đã thương lượng")
    body = _approve(env, token, manager, seeded)
    assert body["approved_version_no"] == 2 and body["approval"]["version_no"] == 1

    detail = env.client.get(f"/contracts/{seeded.contract_id}", headers=bearer(token)).json()
    first, second = detail["versions"]
    assert (first["origin"], first["parent_version_no"], first["applied_changes"]) == (
        "upload",
        None,
        None,
    )
    assert (second["origin"], second["parent_version_no"]) == ("ap_dung", 1)
    assert second["file_name"] == "hd (đã duyệt, phiên bản 2).docx"
    assert [
        (c["item"], c["kind"], c["article"], c["applied"]) for c in second["applied_changes"]
    ] == [
        ("CH-01", "thay", "5", True),
        ("CH-02", "chen", "7", True),  # hợp đồng có Điều 5, 6 → chèn cuối, đánh số tiếp theo
    ]

    content = _content(env, token, seeded.contract_id, 2)
    assert content["articles"][0]["lines"] == ["5.1. Bên vi phạm chịu phạt 8% giá trị hợp đồng."]
    inserted = content["articles"][2]
    assert (inserted["number"], inserted["title"], inserted["lines"]) == (
        "7",
        "Bảo hành",
        ["Bảo hành 12 tháng."],
    )
    # Bản gốc giữ nguyên
    assert _content(env, token, seeded.contract_id, 1)["articles"][0]["lines"] == [
        "5.1. Bên vi phạm chịu phạt 2% giá trị hợp đồng."
    ]

    # File Word tải về đọc lại ra đúng nội dung đã áp dụng; trưởng phòng cũng tải được
    file = env.client.get(
        f"/contracts/{seeded.contract_id}/versions/2/file", headers=bearer(manager)
    )
    assert file.status_code == 200 and file.headers["content-type"] == DOCX_MIME
    (path := tmp_path / "ban-da-duyet.docx").write_bytes(file.content)
    article = read_contract(path).article("5")
    assert article is not None and article.lines == content["articles"][0]["lines"]

    # Danh sách: phiên bản mới nhất là bản đã duyệt; lần rà soát vẫn là của bản được trình
    [listed] = [
        c
        for c in env.client.get("/contracts", headers=bearer(token)).json()
        if c["id"] == seeded.contract_id
    ]
    assert (listed["latest_version"]["version_no"], listed["latest_version"]["origin"]) == (
        2,
        "ap_dung",
    )
    assert listed["latest_review"]["id"] == seeded.run_id

    with Session(env.engine) as session:
        audit = session.exec(
            select(AuditLog).where(
                AuditLog.action == "ap_dung", AuditLog.entity_id == seeded.contract_id
            )
        ).one()
    assert audit.details == {
        "version_no": 2,
        "from_version_no": 1,
        "run_id": seeded.run_id,
        "da_ap_dung": 2,
        "chua_ap_dung": 0,
    }


def test_nothing_accepted_keeps_the_content(env: Env) -> None:
    """FR-34: không có bản ghi Chấp nhận thì nội dung không đổi."""
    owner_id, token = env.user()
    _, manager = env.user("truong_phong")
    seeded = env.seed(owner_id)
    thay, chen, plain = seeded.findings
    env.decide(token, thay, action="tu_choi", reason="Giữ mức phạt đã thương lượng")
    env.decide(token, chen, action="tu_choi", reason="Không cần")
    env.decide(token, plain, action="chap_nhan")  # chấp nhận nhưng không có đoạn sửa
    _approve(env, token, manager, seeded)

    def body(content: dict) -> dict:
        return {k: v for k, v in content.items() if k not in ("source", "source_format")}

    original = _content(env, token, seeded.contract_id, 1)
    assert body(_content(env, token, seeded.contract_id, 2)) == body(original)
    versions = env.client.get(f"/contracts/{seeded.contract_id}", headers=bearer(token)).json()
    [result] = versions["versions"][1]["applied_changes"]
    assert (result["item"], result["applied"]) == ("CH-03", False)
    assert "không có đoạn sửa" in result["note"]


def test_approval_waits_until_the_file_is_saved(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Không ghi được file bản đã duyệt → chưa duyệt (503), bấm lại được."""
    owner_id, token = env.user()
    _, manager = env.user("truong_phong")
    seeded = env.seed(owner_id)
    _decide_all(env, token, seeded)
    assert _act(env, token, seeded.contract_id, "trinh").status_code == 201

    def broken(self: LocalStorage, key: str, data: bytes, content_type: str) -> None:
        raise StorageError("mất kết nối")

    with monkeypatch.context() as patch:
        patch.setattr(LocalStorage, "save", broken)
        failed = _act(env, manager, seeded.contract_id, "duyet")
    assert failed.status_code == 503 and "chưa duyệt" in failed.json()["detail"]
    assert _status(env, seeded.contract_id) == "da_trinh"
    detail = env.client.get(f"/contracts/{seeded.contract_id}", headers=bearer(manager)).json()
    assert len(detail["versions"]) == 1

    approved = _act(env, manager, seeded.contract_id, "duyet")
    assert approved.status_code == 201 and approved.json()["approved_version_no"] == 2
    history = env.client.get(f"/contracts/{seeded.contract_id}/approvals", headers=bearer(token))
    assert [h["action"] for h in history.json()] == ["trinh", "duyet"]
