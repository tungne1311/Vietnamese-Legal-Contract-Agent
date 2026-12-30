"""Học từ quyết định (việc 6.2) — docs/item-notes.md.

Trưởng phòng xem quyết định gom theo item, viết / sửa / bỏ ghi chú áp dụng: quyền, item không hỏi
LLM, thông tin riêng, nhật ký, tỷ lệ chấp nhận trước / sau khi có ghi chú. Agent đọc ghi chú:
test_agent.py, test_reviews.py. Không gọi LLM.

Các test của file dùng chung một database: mỗi test một item riêng, so số trước / sau.
"""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from review_env import Env, bearer, review_env
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from legal_agent.db.models import ITEM_NOTE_CHARS, AuditLog, Decision, ItemNote, ReviewRun
from legal_agent.db.models import Finding as FindingRow
from legal_agent.llm.redact import private_patterns

HEAD_NAME = "Người truong_phong"  # Env.user đặt tên theo vai trò


@pytest.fixture
def env(pg_engine: Engine, tmp_path: Path) -> Iterator[Env]:
    with review_env(pg_engine, tmp_path) as env:
        yield env


def _unique(text: str) -> str:
    return f"{text} ({uuid.uuid4().hex[:6]})."


def _save(env: Env, token: str, item: str, body: str):
    return env.client.post("/item-notes", headers=bearer(token), json={"item": item, "body": body})


def _retire(env: Env, token: str, note_id: int, reason: str = "Không cần nữa."):
    return env.client.post(
        f"/item-notes/{note_id}/retire", headers=bearer(token), json={"reason": reason}
    )


def _notes(env: Env, token: str, **params) -> list[dict]:
    response = env.client.get("/item-notes", headers=bearer(token), params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _feedback(env: Env, token: str) -> dict[str, dict]:
    response = env.client.get("/checklist-feedback", headers=bearer(token))
    assert response.status_code == 200, response.text
    return {item["item"]: item for item in response.json()["items"]}


def test_private_patterns_name_what_must_not_go_with_every_review() -> None:
    general = (
        "Chỉ coi là rủi ro khi phạt trên 8%, báo trước dưới 30 ngày, giá trên 2.000.000.000 đ."
    )
    assert private_patterns(general) == []
    assert private_patterns("Gửi Ông Trần Văn Bình qua hopdong@saomai.vn, 0912 345 678.") == [
        "họ tên người",
        "email",
        "số điện thoại",
    ]
    assert private_patterns("MST 0101234567") == ["mã số thuế, số tài khoản hoặc số giấy tờ"]


def test_head_writes_replaces_and_retires_a_note(env: Env) -> None:
    _, owner = env.user()
    head_id, head = env.user("truong_phong")
    label = "Giá và thanh toán"  # CH-05
    body = _unique("Chỉ coi là rủi ro khi thời hạn thanh toán dài hơn 30 ngày")
    assert _save(env, owner, "CH-05", body).status_code == 403

    created = _save(env, head, "CH-05", body)
    assert created.status_code == 201, created.text
    first = created.json()
    assert first["active"] and first["replaces_id"] is None
    assert (first["item"], first["clause_type_label"], first["body"]) == ("CH-05", label, body)
    assert first["created_by_name"] == HEAD_NAME
    # cùng câu, chỉ khác khoảng trắng và hoa thường: không thêm bản mới
    same = _save(env, head, "CH-05", f"  {body.upper()} ")
    assert same.status_code == 409
    second = _save(env, head, "CH-05", f"{body} Hợp đồng mua bán thì 45 ngày.").json()
    assert second["replaces_id"] == first["id"] and second["active"]

    # chuyên viên cũng xem được: ghi chú đi kèm câu hỏi ở mọi lần rà soát
    history = _notes(env, owner, item="CH-05")
    assert [n["id"] for n in history] == [second["id"], first["id"]]
    assert not history[1]["active"] and history[1]["retired_by_name"] == HEAD_NAME
    assert history[1]["retire_note"] is None  # thôi dùng vì có bản mới, không phải bỏ hẳn
    active = {n["id"] for n in _notes(env, owner, active="true")}
    assert second["id"] in active and first["id"] not in active

    # bỏ hẳn: chỉ trưởng phòng, bắt buộc lý do
    assert _retire(env, owner, second["id"]).status_code == 403
    assert _retire(env, head, second["id"], reason="").status_code == 422
    assert _retire(env, head, second["id"], reason="   ").status_code == 422
    retired = _retire(env, head, second["id"], reason="Đã đưa vào checklist.")
    assert retired.status_code == 200, retired.text
    assert not retired.json()["active"] and retired.json()["retire_note"] == "Đã đưa vào checklist."
    assert _retire(env, head, second["id"]).status_code == 409  # bấm hai lần
    assert _retire(env, head, first["id"]).status_code == 409  # đã được thay
    assert _retire(env, head, 10**9).status_code == 404
    assert _notes(env, owner, item="CH-05", active="true") == []
    # bỏ rồi vẫn viết lại được — bản mới không thay bản nào
    again = _save(env, head, "CH-05", body).json()
    assert again["replaces_id"] is None
    assert _retire(env, head, again["id"]).status_code == 200

    # nhật ký: chỉ mã, không có câu ghi chú
    ids = [first["id"], second["id"]]
    with Session(env.engine) as session:
        rows = session.exec(
            select(AuditLog)
            .where(AuditLog.entity_type == "item_note", col(AuditLog.entity_id).in_(ids))
            .order_by(col(AuditLog.id))
        ).all()
    assert [(r.action, r.entity_id, r.details.get("replaces_id")) for r in rows] == [
        ("ghi_chu_item", first["id"], None),
        ("ghi_chu_item", second["id"], first["id"]),
        ("bo_ghi_chu_item", second["id"], None),
    ]
    assert all(r.actor_id == head_id and r.details["item"] == "CH-05" for r in rows)
    assert body not in json.dumps([r.details for r in rows], ensure_ascii=False)
    page = env.client.get(
        "/audit", headers=bearer(head), params={"group": "ghi_chu_checklist", "limit": 200}
    ).json()
    assert all(e["group"] == "ghi_chu_checklist" for e in page["entries"])
    assert [e["summary"] for e in page["entries"] if e["details"]["note_id"] in ids] == [
        f"Bỏ ghi chú áp dụng của CH-05 ({label})",
        f"Sửa ghi chú áp dụng cho CH-05 ({label})",
        f"Viết ghi chú áp dụng cho CH-05 ({label})",
    ]


@pytest.mark.parametrize(
    ("item", "body", "code", "message"),
    [
        ("CH-01", "Ghi chú chung.", 422, "do code kiểm"),  # thiếu điều khoản: code kiểm
        ("CC-01", "Ghi chú chung.", 422, "do code kiểm"),  # phần căn cứ
        ("NC-01", "Ghi chú chung.", 422, "ngoài checklist"),
        ("CH-99", "Ghi chú chung.", 404, "Không có item"),
        ("CH-06", "Hỏi Ông Trần Văn Bình trước khi sửa.", 422, "họ tên người"),
        ("CH-06", "Gửi bản sửa tới hopdong@saomai.vn.", 422, "email"),
        ("CH-06", "Gọi 0912 345 678 trước khi sửa.", 422, "số điện thoại"),
        ("CH-06", "   ", 422, "ký tự"),
        ("CH-06", "x" * (ITEM_NOTE_CHARS + 1), 422, None),
    ],
)
def test_note_is_refused_when_it_would_not_work_or_carries_private_info(
    env: Env, item: str, body: str, code: int, message: str | None
) -> None:
    _, head = env.user("truong_phong")
    response = _save(env, head, item, body)
    assert response.status_code == code, response.text
    if message is not None:
        assert message in response.json()["detail"]
    assert _notes(env, head, item=item) == []


def test_database_keeps_one_active_note_per_item(env: Env) -> None:
    head_id, _ = env.user("truong_phong")
    now = datetime.now(UTC)
    with Session(env.engine) as session:
        session.add(ItemNote(item="CH-07", body="Một.", created_by=head_id))
        session.commit()
        session.add(ItemNote(item="CH-07", body="Hai.", created_by=head_id))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
        # bản đã thôi dùng thì bao nhiêu cũng được
        session.add(
            ItemNote(
                item="CH-07", body="Ba.", created_by=head_id, retired_by=head_id, retired_at=now
            )
        )
        session.commit()
        # lý do bỏ mà chưa thôi dùng
        session.add(ItemNote(item="CH-08", body="Bốn.", created_by=head_id, retire_note="Lý do."))
        with pytest.raises(IntegrityError):
            session.commit()


def test_feedback_counts_current_decisions_and_splits_the_rate_by_note(env: Env) -> None:
    owner_id, owner = env.user()
    _, head = env.user("truong_phong")
    assert env.client.get("/checklist-feedback", headers=bearer(owner)).status_code == 403
    before = _feedback(env, head)

    # Env.seed: CH-01 (thiếu điều khoản), CH-02 (hỏi LLM), CH-03 — lần rà soát chưa có ghi chú
    first = env.seed(owner_id)
    reason = _unique("Bên B là đối tác lâu năm, X đã nhận điều khoản này")
    assert env.decide(owner, first.findings[0], action="chap_nhan").status_code == 201
    assert env.decide(owner, first.findings[1], action="chap_nhan").status_code == 201
    # đổi ý: chỉ quyết định hiện hành được đếm
    assert env.decide(owner, first.findings[1], action="tu_choi", reason=reason).status_code == 201

    created = _save(env, head, "CH-02", _unique("X nhận người ký là phó giám đốc có ủy quyền"))
    assert created.status_code == 201, created.text
    note_id = created.json()["id"]
    second = env.new_run(first, owner_id)
    with Session(env.engine) as session:
        run = session.get_one(ReviewRun, second.run_id)
        run.diagnostics = {"item_notes": {"CH-02": note_id}}
        # CH-01 không đổi so với lần trước: đề xuất và quyết định chép theo (việc 5.2) — không đếm
        carried = session.get_one(FindingRow, second.findings[0])
        carried.carried_from_id = first.findings[0]
        original = session.exec(
            select(Decision).where(Decision.finding_id == first.findings[0])
        ).one()
        session.add_all([run, carried])
        session.add(
            Decision(
                finding_id=second.findings[0],
                decided_by=original.decided_by,
                action=original.action,
                created_at=original.created_at,
                carried_from_id=original.id,
            )
        )
        session.commit()
    assert env.decide(owner, second.findings[1], action="chap_nhan").status_code == 201
    # lần rà soát lỗi: không đếm, kể cả quyết định ghi thẳng vào database
    failed = env.new_run(first, owner_id)
    with Session(env.engine) as session:
        session.get_one(ReviewRun, failed.run_id).status = "loi"
        session.add(
            Decision(
                finding_id=failed.findings[1], decided_by=owner_id, action="tu_choi", reason="Lỗi."
            )
        )
        session.commit()

    after = _feedback(env, head)

    def grew(item: str, key: str) -> int:
        return after[item][key] - before[item][key]

    def rate_grew(item: str, which: str) -> tuple[int, int]:
        a, b = after[item][which], before[item][which]
        return a["decided"] - b["decided"], a["accepted"] - b["accepted"]

    assert [grew("CH-02", k) for k in ("findings", "chap_nhan", "tu_choi", "undecided")] == [
        2,
        1,
        1,
        0,
    ]
    assert rate_grew("CH-02", "without_note") == (1, 0)  # trước ghi chú: bị từ chối
    assert rate_grew("CH-02", "with_note") == (1, 1)  # sau ghi chú: được chấp nhận
    assert grew("CH-02", "rejected_total") == 1
    shown = after["CH-02"]["reasons"][0]
    assert shown["reason"] == reason and not shown["with_note"]
    assert (shown["contract_id"], shown["contract_title"]) == (first.contract_id, "Hợp đồng thử")
    assert shown["decided_by_name"] == "Người chuyen_vien"
    assert after["CH-02"]["note"]["id"] == note_id and after["CH-02"]["note_blocker"] is None
    # bản chép theo không đếm lại: CH-01 chỉ một đề xuất, một lần chấp nhận
    assert (grew("CH-01", "findings"), grew("CH-01", "chap_nhan")) == (1, 1)
    assert after["CH-01"]["note_blocker"] and after["CH-01"]["note"] is None
    assert grew("CH-03", "findings") == grew("CH-03", "undecided") == 2
    assert after["CH-02"]["question"] and after["CH-02"]["clause_type_label"]

    assert _retire(env, head, note_id).status_code == 200
