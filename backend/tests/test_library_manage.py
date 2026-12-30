"""Quản lý bộ nhớ tổ chức (việc 6.5) — docs/preferred-clauses.md, docs/frontend.md.

Trưởng phòng sửa điều khoản đang dùng (bản sửa mới, bản cũ ngừng dùng), gộp điều khoản gần giống,
tìm theo chữ không dấu; quy ước văn phong của X chỉ đọc. Đề nghị / duyệt: test_library.py.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from review_env import Env, bearer, review_env
from sqlalchemy import Engine
from sqlmodel import Session, select
from test_library import ANONYMOUS, _edit, _propose, _review, _seed

from legal_agent.db.models import AuditLog, PreferredClause
from legal_agent.review import library

PENALTY = (
    "Bên B chịu phạt 0,1% giá trị phần nghĩa vụ chậm thực hiện cho mỗi ngày chậm, tổng mức phạt "
    "không quá 8% giá trị phần nghĩa vụ bị vi phạm; Bên A thông báo vi phạm bằng văn bản."
)
# Cùng ý, khác vài chữ: hai chuyên viên đề nghị gần như cùng một câu sửa
PENALTY_AGAIN = (
    "Bên B chịu phạt 0,1% giá trị phần nghĩa vụ chậm thực hiện cho mỗi ngày chậm, tổng mức phạt "
    "không vượt quá 8% giá trị phần nghĩa vụ bị vi phạm; Bên A gửi thông báo vi phạm bằng văn bản."
)
CONFIDENTIAL = (
    "Mỗi Bên giữ bí mật mọi thông tin nhận được từ Bên kia trong thời hạn Hợp đồng và 02 năm sau "
    "khi Hợp đồng chấm dứt, trừ thông tin đã công khai."
)


@pytest.fixture
def env(pg_engine: Engine, tmp_path: Path) -> Iterator[Env]:
    with review_env(pg_engine, tmp_path) as env:
        yield env


def _tag() -> str:
    """Các test dùng chung database: mỗi câu một đuôi riêng để không bị coi là trùng."""
    return f" Mã {uuid.uuid4().hex[:6]}."


def _clause(env: Env, user_id: int, body: str, **extra) -> int:
    """Một điều khoản đã duyệt, thêm thẳng vào bảng."""
    with Session(env.engine) as session:
        now = datetime.now(UTC)
        clause = PreferredClause(
            contract_type=extra.get("contract_type", "dich_vu"),
            clause_type=extra.get("clause_type", "phat_vi_pham"),
            x_party="A",
            title=extra.get("title", "Phạt chậm thực hiện"),
            body=body,
            note=extra.get("note"),
            item=extra.get("item", "CH-13"),
            status="da_duyet",
            proposed_by=user_id,
            reviewed_by=user_id,
            reviewed_at=now,
        )
        session.add(clause)
        session.commit()
        assert clause.id is not None
        return clause.id


def _revise(env: Env, token: str, clause_id: int, **body):
    payload = {"title": "Phạt chậm thực hiện", "clause_type": "phat_vi_pham"} | body
    return env.client.post(
        f"/preferred-clauses/{clause_id}/revise", headers=bearer(token), json=payload
    )


def _merge(env: Env, token: str, clause_id: int, into_id: int, note: str | None = None):
    return env.client.post(
        f"/preferred-clauses/{clause_id}/merge",
        headers=bearer(token),
        json={"into_id": into_id, "note": note},
    )


def _listed(env: Env, token: str, **params) -> dict[int, dict]:
    response = env.client.get("/preferred-clauses", params=params, headers=bearer(token))
    assert response.status_code == 200, response.text
    return {c["id"]: c for c in response.json()}


def _approved_ids(env: Env) -> set[int]:
    with Session(env.engine) as session:
        return {c.order for c in library.approved_clauses(session)}


# --- Sửa điều khoản đang dùng ---------------------------------------------------------------


def test_head_revises_a_clause_as_a_new_approved_version(env: Env) -> None:
    head_id, head = env.user("truong_phong")
    old_id = _clause(env, head_id, PENALTY + _tag(), note="Đã đàm phán với nhiều đối tác")
    new_body = PENALTY.replace("0,1%", "0,05%") + _tag()

    _, specialist = env.user()
    assert _revise(env, specialist, old_id, body=new_body).status_code == 403
    assert _revise(env, head, 10**9, body=new_body).status_code == 404

    response = _revise(env, head, old_id, body=new_body, reason="Hạ mức phạt theo chính sách mới")
    assert response.status_code == 201, response.text
    revised = response.json()
    assert (revised["status"], revised["body"], revised["replaces_id"]) == (
        "da_duyet",
        new_body,
        old_id,
    )
    # Bản sửa giữ nguồn của bản cũ: người đề nghị, item, lý do nên dùng
    assert (revised["item"], revised["note"]) == ("CH-13", "Đã đàm phán với nhiều đối tác")
    assert revised["review_note"] == "Hạ mức phạt theo chính sách mới"
    assert revised["reviewed_by_name"] == "Người truong_phong"

    shown = _listed(env, head, status="ngung_dung")[old_id]
    assert shown["replaced_by_id"] == revised["id"]
    assert shown["body"] != new_body  # câu chữ cũ không bị sửa tại chỗ
    assert shown["retire_note"] == (
        f"Thay bằng bản sửa #{revised['id']}: Hạ mức phạt theo chính sách mới"
    )
    approved = _approved_ids(env)
    assert revised["id"] in approved and old_id not in approved

    # Bấm hai lần: bản cũ đã ngừng dùng
    assert _revise(env, head, old_id, body=new_body + " x").status_code == 409
    # Không đổi gì
    unchanged = _revise(env, head, revised["id"], body=new_body)
    assert unchanged.status_code == 409 and "Chưa sửa gì" in unchanged.json()["detail"]
    # Đổi loại điều khoản là một lần sửa; loại không có trong checklist thì không được
    assert (
        _revise(env, head, revised["id"], body=new_body, clause_type="khong_co").status_code == 409
    )
    assert (
        _revise(env, head, revised["id"], body=new_body, clause_type="ngoai_checklist").status_code
        == 409
    )
    # Loại điều khoản chỉ có ở hợp đồng lao động, điều khoản này của hợp đồng dịch vụ
    wrong_kind = _revise(env, head, revised["id"], body=new_body, clause_type="ld_thu_viec")
    assert wrong_kind.status_code == 409 and "loại hợp đồng này" in wrong_kind.json()["detail"]

    with Session(env.engine) as session:
        row = session.exec(
            select(AuditLog).where(
                AuditLog.action == "sua_kho", AuditLog.entity_id == revised["id"]
            )
        ).one()
    assert row.details["thay_cho"] == old_id and "body" not in row.details
    page = env.client.get("/audit", params={"group": "kho_dieu_khoan"}, headers=bearer(head))
    summary = next(
        e["summary"]
        for e in page.json()["entries"]
        if e["details"].get("clause_id") == revised["id"]
    )
    assert summary == (
        f"Sửa câu chữ trong kho điều khoản ưa dùng: điều khoản #{revised['id']} "
        f"(CH-13, Phạt vi phạm) thay cho điều khoản #{old_id}"
    )


def test_revision_blocks_private_info_and_duplicates(env: Env) -> None:
    head_id, head = env.user("truong_phong")
    clause_id = _clause(env, head_id, PENALTY + _tag())
    other_body = CONFIDENTIAL + _tag()
    _clause(env, head_id, other_body, clause_type="phat_vi_pham")

    blocked = _revise(env, head, clause_id, body=PENALTY + " Liên hệ phaply@doitac.vn.")
    assert blocked.status_code == 422
    assert "email" in blocked.json()["detail"]
    named = _revise(env, head, clause_id, body=PENALTY + " Ông Trần Văn Bình ký xác nhận.")
    assert named.status_code == 422 and "họ tên người" in named.json()["detail"]
    duplicate = _revise(env, head, clause_id, body=other_body)
    assert duplicate.status_code == 409 and "Kho đã có điều khoản này" in duplicate.json()["detail"]
    assert clause_id in _approved_ids(env)  # không ghi gì


def test_revision_blocks_names_of_the_source_contract_and_cards_follow_it(env: Env) -> None:
    owner_id, token = env.user()
    seeded = _seed(env, owner_id)
    body = ANONYMOUS + _tag()
    proposed = _propose(
        env, token, _edit(env, token, seeded.findings[0]), title="Phạt 8%", body=body
    ).json()
    _, head = env.user("truong_phong")
    assert _review(env, head, proposed["id"], "duyet").status_code == 200

    # Tên công ty của hợp đồng gốc: chỉ biết được nhờ hợp đồng đó
    leaked = _revise(
        env,
        head,
        proposed["id"],
        title="Phạt 8%",
        clause_type="chu_the",
        body=body.replace("Bên B", "Công ty TNHH Dịch vụ Sao Mai"),
    )
    assert leaked.status_code == 422 and "tên các bên" in leaked.json()["detail"]

    revised = _revise(
        env, head, proposed["id"], title="Phạt 8%", clause_type="chu_the", body=body + " Sửa."
    ).json()
    # Thẻ đề xuất của chuyên viên cho biết bản hiện nay của câu đã đề nghị
    review = env.client.get(f"/reviews/{seeded.run_id}", headers=bearer(token)).json()
    brief = next(f for f in review["findings"] if f["id"] == seeded.findings[0])["decision"][
        "preferred_clause"
    ]
    assert (brief["id"], brief["status"]) == (revised["id"], "da_duyet")


# --- Gộp điều khoản gần giống -----------------------------------------------------------------


def test_similar_clauses_are_paired_and_merged(env: Env) -> None:
    head_id, head = env.user("truong_phong")
    # Loại điều khoản riêng của test: các test khác cũng thêm câu phạt gần giống vào database chung
    kind = f"thu_{uuid.uuid4().hex[:6]}"
    tag = _tag()
    first = _clause(env, head_id, PENALTY + tag, clause_type=kind)
    second = _clause(env, head_id, PENALTY_AGAIN + tag, clause_type=kind)
    other_type = _clause(env, head_id, PENALTY + tag, clause_type=f"{kind}_khac")
    distinct = _clause(env, head_id, CONFIDENTIAL + tag, clause_type=kind)

    assert library.similarity(PENALTY, PENALTY_AGAIN) >= library.SIMILAR_MIN
    assert library.similarity(PENALTY, CONFIDENTIAL) < 0.5

    _, specialist = env.user()
    assert (
        env.client.get("/preferred-clauses/similar", headers=bearer(specialist)).status_code == 403
    )
    pairs = env.client.get("/preferred-clauses/similar", headers=bearer(head)).json()
    ours = [p for p in pairs if p["first"]["clause_type"] == kind]
    assert [(p["first"]["id"], p["second"]["id"]) for p in ours] == [(first, second)]
    assert ours[0]["similarity"] >= library.SIMILAR_MIN
    assert all(distinct not in (p["first"]["id"], p["second"]["id"]) for p in pairs)
    # Khác loại điều khoản thì không gợi ý gộp, dù cùng câu chữ
    assert all(other_type not in (p["first"]["id"], p["second"]["id"]) for p in pairs)

    assert _merge(env, specialist, second, first).status_code == 403
    assert _merge(env, head, second, second).status_code == 409
    assert _merge(env, head, second, other_type).status_code == 409  # khác loại điều khoản

    merged = _merge(env, head, second, first, "Trùng ý với #first")
    assert merged.status_code == 200, merged.text
    body = merged.json()
    assert (body["status"], body["merged_into_id"]) == ("ngung_dung", first)
    assert body["retire_note"] == f"Gộp vào điều khoản #{first}: Trùng ý với #first"
    assert _listed(env, head)[first]["merged_ids"] == [second]
    approved = _approved_ids(env)
    assert first in approved and second not in approved
    assert _merge(env, head, second, first).status_code == 409  # bấm hai lần

    pairs = env.client.get("/preferred-clauses/similar", headers=bearer(head)).json()
    assert all(second not in (p["first"]["id"], p["second"]["id"]) for p in pairs)
    page = env.client.get("/audit", params={"group": "kho_dieu_khoan"}, headers=bearer(head))
    summary = next(
        e["summary"]
        for e in page.json()["entries"]
        if e["action"] == "gop_kho" and e["details"]["clause_id"] == second
    )
    assert summary == f"Gộp điều khoản #{second} (CH-13, Phạt vi phạm) vào điều khoản #{first}"


def test_merged_into_then_revised_cards_follow_the_chain(env: Env) -> None:
    head_id, _ = env.user("truong_phong")
    with Session(env.engine) as session:
        a, b = _clause(env, head_id, PENALTY + _tag()), _clause(env, head_id, PENALTY + _tag())
        library.merge(
            session, clause_id=a, into_id=b, user_id=head_id, role="truong_phong", note=None
        )
        revised = library.revise(
            session,
            clause_id=b,
            user_id=head_id,
            role="truong_phong",
            title="Phạt",
            body=PENALTY + _tag(),
            clause_type="phat_vi_pham",
            reason=None,
            clause_names={"dich_vu": {"phat_vi_pham": "Phạt vi phạm"}},
        )
        rows = session.exec(select(PreferredClause).where(PreferredClause.id == a)).all()
        current = library.current_clauses(session, rows)
    assert current[a].id == revised.id


# --- Tìm theo chữ ---------------------------------------------------------------------------


def test_search_ignores_accents_and_matches_labels_and_ids(env: Env) -> None:
    head_id, head = env.user("truong_phong")
    tag = _tag()
    penalty = _clause(env, head_id, PENALTY + tag)
    secret = _clause(env, head_id, CONFIDENTIAL + tag, clause_type="bao_mat", title="Bảo mật")

    def found(q: str) -> set[int]:
        return set(_listed(env, head, q=q)) & {penalty, secret}

    assert found("chậm thực hiện") == {penalty}
    assert found("cham THUC hien") == {penalty}  # gõ không dấu, khác hoa thường
    assert found("bao mat") == {secret}  # tên loại điều khoản / tên điều khoản
    assert found("hợp đồng dịch vụ") == {penalty, secret}  # tên loại hợp đồng
    assert secret in found(str(secret))  # mã điều khoản
    assert found("phạt bí mật") == set()  # mọi từ đều phải có
    assert found("   ") == {penalty, secret}
    assert library.matches("pha", "Phạt vi phạm")  # đang gõ dở từ
    assert not library.matches("hat", "Phạt vi phạm")


# --- Quy ước văn phong (chỉ đọc) ------------------------------------------------------------


def test_style_conventions_are_readable_by_everyone(env: Env) -> None:
    _, specialist = env.user()
    response = env.client.get("/style", headers=bearer(specialist))
    assert response.status_code == 200, response.text
    style = response.json()
    assert (style["numbering"], style["numbering_example"], style["points"], style["blank"]) == (
        "dieu_khoan",
        "9.1.",
        "(a)",
        "[●]",
    )
    assert style["reviewer"].startswith("AI (Claude)") and style["pending"]
    types = {t["contract_type"]: t for t in style["contract_types"]}
    assert set(types) == {"mua_ban_hang_hoa", "dich_vu", "lao_dong"}
    service = types["dich_vu"]
    assert (service["name"], service["template"], service["x"], service["other_label"]) == (
        "Hợp đồng dịch vụ",
        "MAU-DV",
        "Bên A",
        "Bên cung ứng dịch vụ",
    )
    assert types["lao_dong"]["currency"] == "đồng"
    assert env.client.get("/style").status_code == 401


def test_clause_types_to_choose_when_revising(env: Env) -> None:
    _, specialist = env.user()
    response = env.client.get("/clause-types", headers=bearer(specialist))
    assert response.status_code == 200, response.text
    kinds = {k["code"]: k for k in response.json()}
    assert "ngoai_checklist" not in kinds
    assert kinds["phat_vi_pham"]["name"] == "Phạt vi phạm"
    assert kinds["phat_vi_pham"]["contract_types"] == ["mua_ban_hang_hoa", "dich_vu"]
    assert kinds["ld_thu_viec"]["contract_types"] == ["lao_dong"]
    assert env.client.get("/clause-types").status_code == 401
