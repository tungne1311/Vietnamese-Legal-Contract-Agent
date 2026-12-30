"""Cơ sở dữ liệu (việc 2.1): migration khớp model, ràng buộc, bảng chỉ-thêm, xóa hợp đồng theo
yêu cầu. Thiết kế: docs/database.md.

Các test có PostgreSQL cần `docker compose up -d postgres`; không kết nối được thì tự bỏ qua.
Mỗi lần chạy tạo một database tạm rồi xóa — không đụng database đang dùng.
"""

import re
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import get_args

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from pg import alembic_config, temporary_database
from sqlalchemy import CheckConstraint, Engine, delete, func, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from legal_agent.config import REPO_ROOT
from legal_agent.contract_reader.models import ParsedContract
from legal_agent.db import models as m
from legal_agent.db import purge_contract
from legal_agent.knowledge.loader import load_knowledge
from legal_agent.review.models import CheckMethod, Finding, Proposal

# --- Không cần PostgreSQL ----------------------------------------------------------------

NO_SERVER = "postgresql+psycopg://x:y@127.0.0.1:1/postgres"


def test_missing_database_is_skipped_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LCA_REQUIRE_DB", raising=False)
    with (
        pytest.raises(pytest.skip.Exception, match="Không có PostgreSQL"),
        temporary_database(NO_SERVER),
    ):
        pass


def test_missing_database_fails_when_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LCA_REQUIRE_DB", "1")
    with (
        pytest.raises(pytest.fail.Exception, match="LCA_REQUIRE_DB"),
        temporary_database(NO_SERVER),
    ):
        pass


def test_allowed_values_match_review_models() -> None:
    """Tập giá trị trong CHECK phải trùng với kết quả mà Agent rà soát sinh ra."""
    assert get_args(CheckMethod) == m.CHECK_METHODS
    assert get_args(Finding.model_fields["outcome"].annotation) == m.OUTCOMES
    assert get_args(Proposal.model_fields["kind"].annotation) == m.PROPOSAL_KINDS
    source_format = ParsedContract.model_fields["source_format"].annotation
    assert get_args(source_format) == m.SOURCE_FORMATS
    taxonomy = load_knowledge(REPO_ROOT / "data" / "knowledge").taxonomy
    assert set(m.SEVERITIES) == set(taxonomy.severity_levels)
    assert set(m.RISK_KINDS) == set(taxonomy.risk_kinds)
    assert set(m.CHECK_METHODS) == set(taxonomy.check_methods)
    assert set(m.CONTRACT_TYPES) == set(taxonomy.contract_types)  # kho điều khoản (việc 6.1)


# --- Có PostgreSQL ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine(pg_engine: Engine) -> Engine:
    """Database tạm của file này (conftest.pg_engine)."""
    return pg_engine


@dataclass(frozen=True)
class Seed:
    user: int
    contract: int
    version: int
    run: int
    finding: int
    key: str  # storage_key chưa dùng, cho câu INSERT phiên bản mới


def _seed(session: Session) -> Seed:
    """Một chuyên viên, một hợp đồng, phiên bản 1, một lần rà soát đang chạy, một đề xuất."""
    tag = uuid.uuid4().hex[:8]
    user = m.User(
        email=f"cv-{tag}@x.vn",
        full_name="Chuyên viên thử",
        role="chuyen_vien",
        password_hash="argon2-gia",
    )
    session.add(user)
    session.flush()
    assert user.id is not None
    contract = m.Contract(title="Hợp đồng mua bán thử", created_by=user.id)
    session.add(contract)
    session.flush()
    assert contract.id is not None
    version = m.ContractVersion(
        contract_id=contract.id,
        version_no=1,
        file_name="hd.docx",
        mime_type=m.DOCX_MIME,
        size_bytes=1234,
        sha256="a" * 64,
        storage_key=f"contracts/{tag}/v1.docx",
        read_status="da_doc",
        source_format="docx",
        parsed={"source": "hd.docx", "articles": [{"number": "6", "title": "Trả hàng"}]},
        uploaded_by=user.id,
    )
    session.add(version)
    session.flush()
    assert version.id is not None
    run = m.ReviewRun(
        version_id=version.id, started_by=user.id, llm_model="claude-haiku-5-5", llm_effort="medium"
    )
    session.add(run)
    session.flush()
    assert run.id is not None
    finding = m.Finding(
        run_id=run.id,
        position=0,
        item="MB-06",
        article="6",
        outcome="finding",
        method="llm",
        severity="cao",
        explanation="Bên mua chỉ được trả hàng, không được yêu cầu bồi thường.",
        quote="Bên A có quyền trả hàng",
        legal_basis=["LTM2005#D39"],
        proposal_kind="thay",
        proposal_before="Bên A có quyền trả hàng",
        proposal_after="Bên A có quyền trả hàng và yêu cầu bồi thường thiệt hại",
        proposal_note="Giữ quyền đòi bồi thường cho X",
    )
    session.add(finding)
    session.flush()
    assert finding.id is not None
    return Seed(user.id, contract.id, version.id, run.id, finding.id, f"contracts/{tag}/v2.pdf")


@pytest.fixture
def seed(engine: Engine) -> Seed:
    with Session(engine) as session:
        data = _seed(session)
        session.commit()
    return data


def test_migration_matches_models(engine: Engine) -> None:
    """Model (SQLModel) và migration (Alembic) mô tả cùng một lược đồ — như `alembic check`."""
    with engine.connect() as conn:
        context = MigrationContext.configure(conn, opts={"compare_server_default": True})
        assert compare_metadata(context, m.SQLModel.metadata) == []


def test_check_constraints_match_models(engine: Engine) -> None:
    """Autogenerate (và test trên) không so ràng buộc CHECK — so ở đây: mọi CHECK trong models.py
    có trong cơ sở dữ liệu với đúng tập giá trị (vd migration 0003 thêm 'dang_doc')."""
    with engine.connect() as conn:
        in_db = dict(
            conn.execute(
                text(
                    "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint"
                    " WHERE contype = 'c' AND connamespace = 'public'::regnamespace"
                )
            ).all()
        )
    in_models = {
        str(constraint.name): str(constraint.sqltext)
        for table in m.SQLModel.metadata.tables.values()
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert set(in_models) == set(in_db)

    def literals(sql: str) -> set[str]:
        return set(re.findall(r"'([^']*)'", sql))

    for name, sql in in_models.items():
        assert literals(sql) == literals(in_db[name]), name


def test_migration_downgrades_and_upgrades_again(engine: Engine) -> None:
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "base")
        assert inspect(conn).get_table_names() == ["alembic_version"]
        functions = conn.execute(
            text("SELECT count(*) FROM pg_proc WHERE proname = 'forbid_change'")
        )
        assert functions.scalar_one() == 0
        command.upgrade(alembic_config(conn), "head")
        assert "decisions" in inspect(conn).get_table_names()


def test_migration_0006_fills_the_risk_kind_of_existing_findings(engine: Engine) -> None:
    """Đề xuất có trước việc 5.3 được điền loại rủi ro theo checklist 0.3; item lạ để trống."""
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "0005")
        session = Session(bind=conn)
        data = _seed_without_findings(session)
        for position, item in enumerate(("CH-13", "CH-23", "NB-08", "XX-99")):
            conn.execute(
                text(
                    "INSERT INTO findings (run_id, position, item, outcome, method, explanation)"
                    " VALUES (:run, :position, :item, 'finding', 'llm', '')"
                ),
                {"run": data.run, "position": position, "item": item},
            )
        command.upgrade(alembic_config(conn), "head")
        kinds = conn.execute(
            text("SELECT item, risk_kind FROM findings WHERE run_id = :run ORDER BY position"),
            {"run": data.run},
        ).all()
    assert [tuple(row) for row in kinds] == [
        ("CH-13", "trai_luat"),
        ("CH-23", "bat_loi"),
        ("NB-08", "noi_bo"),
        ("XX-99", None),
    ]


@dataclass(frozen=True)
class _Run:
    run: int


def _seed_without_findings(session: Session) -> _Run:
    """Như _seed nhưng không có đề xuất (bảng findings lúc 0005 chưa có cột risk_kind)."""
    tag = uuid.uuid4().hex[:8]
    user = m.User(
        email=f"cv-{tag}@x.vn", full_name="Chuyên viên", role="chuyen_vien", password_hash="x"
    )
    session.add(user)
    session.flush()
    assert user.id is not None
    contract = m.Contract(title="Hợp đồng thử", created_by=user.id)
    session.add(contract)
    session.flush()
    assert contract.id is not None
    # SQL thay cho model: model có các cột thêm sau 0005 (vd `draft`, migration 0011)
    version_id = (
        session.connection()
        .execute(
            text(
                "INSERT INTO contract_versions (contract_id, version_no, file_name, mime_type,"
                " size_bytes, sha256, storage_key, read_status, source_format, parsed,"
                " uploaded_by) VALUES (:contract, 1, 'hd.docx', :mime, 1, :sha, :key, 'da_doc',"
                " 'docx', '{}', :user)"
                " RETURNING id"
            ),
            {
                "contract": contract.id,
                "mime": m.DOCX_MIME,
                "sha": "b" * 64,
                "key": f"contracts/{tag}/v1.docx",
                "user": user.id,
            },
        )
        .scalar_one()
    )
    # review_runs cũng vậy: `heartbeat_at` thêm ở migration 0013
    run_id = (
        session.connection()
        .execute(
            text("INSERT INTO review_runs (version_id, started_by) VALUES (:v, :u) RETURNING id"),
            {"v": version_id, "u": user.id},
        )
        .scalar_one()
    )
    return _Run(run_id)


def test_full_flow_and_latest_decision(engine: Engine) -> None:
    with Session(engine) as session:
        data = _seed(session)
        run = session.get_one(m.ReviewRun, data.run)
        run.status = "xong"
        run.finished_at = datetime.now(UTC)
        run.cost_usd = Decimal("0.021")
        run.usage = {"calls": 9, "input_tokens": 41000, "output_tokens": 5200}
        run.errors = ["Điều 2: không trả lời LD-15"]
        # đổi ý: chấp nhận rồi từ chối → thêm dòng mới, dòng mới nhất là quyết định hiện hành
        session.add(m.Decision(finding_id=data.finding, decided_by=data.user, action="chap_nhan"))
        session.add(
            m.Decision(
                finding_id=data.finding,
                decided_by=data.user,
                action="tu_choi",
                reason="Đã thương lượng với đối tác",
            )
        )
        session.add(
            m.Approval(
                contract_id=data.contract,
                version_id=data.version,
                actor_id=data.user,
                action="trinh",
            )
        )
        session.add(
            m.AuditLog(
                actor_id=data.user,
                action="quyet_dinh",
                entity_type="finding",
                entity_id=data.finding,
                details={"action": "tu_choi"},
            )
        )
        # Bản scan được đọc bằng OCR khi đã có người đồng ý
        session.add(
            m.ContractVersion(
                contract_id=data.contract,
                version_no=2,
                parent_version_id=data.version,
                file_name="scan.pdf",
                mime_type=m.PDF_MIME,
                size_bytes=99,
                sha256="b" * 64,
                storage_key=data.key,
                read_status="da_doc",
                source_format="ocr",
                parsed={"source": "scan.pdf"},
                ocr_consent_by=data.user,
                ocr_consent_at=datetime.now(UTC),
                uploaded_by=data.user,
            )
        )
        session.commit()

        latest = session.exec(
            select(m.Decision)
            .where(m.Decision.finding_id == data.finding)
            .order_by(col(m.Decision.id).desc())
        ).first()
        assert latest is not None and latest.action == "tu_choi"
        session.refresh(run)
        assert run.cost_usd == Decimal("0.021000")
        assert run.finished_at is not None and run.finished_at.tzinfo is not None
        assert run.usage["calls"] == 9 and run.errors == ["Điều 2: không trả lời LD-15"]
        finding = session.get_one(m.Finding, data.finding)
        assert finding.legal_basis == ["LTM2005#D39"]


def test_decisions_are_append_only(engine: Engine, seed: Seed) -> None:
    with Session(engine) as session:
        decision = m.Decision(finding_id=seed.finding, decided_by=seed.user, action="chap_nhan")
        session.add(decision)
        session.commit()
        for sql in (
            "UPDATE decisions SET action = 'tu_choi', reason = 'sửa lén' WHERE id = :id",
            "DELETE FROM decisions WHERE id = :id",
            # preferred_clauses trỏ tới decisions (việc 6.1): TRUNCATE thường đã bị khóa ngoại
            # chặn; CASCADE lách được khóa ngoại nhưng vẫn gặp trigger chỉ-thêm
            "TRUNCATE decisions CASCADE",
        ):
            with pytest.raises(IntegrityError, match="chỉ được thêm dòng mới"):
                session.connection().execute(text(sql), {"id": decision.id})
            session.rollback()
        # Xóa hợp đồng theo cách thông thường cũng bị chặn: quyết định đi kèm không được mất
        with pytest.raises(IntegrityError, match="chỉ được thêm dòng mới"):
            session.exec(delete(m.Contract).where(col(m.Contract.id) == seed.contract))
        session.rollback()


def test_purge_contract_removes_everything_but_audit_log(engine: Engine, seed: Seed) -> None:
    with Session(engine) as session:
        session.add(m.Decision(finding_id=seed.finding, decided_by=seed.user, action="chap_nhan"))
        session.add(
            m.Approval(
                contract_id=seed.contract,
                version_id=seed.version,
                actor_id=seed.user,
                action="trinh",
            )
        )
        session.add(
            m.AuditLog(
                actor_id=seed.user, action="upload", entity_type="contract", entity_id=seed.contract
            )
        )
        session.commit()

        assert purge_contract(session, seed.contract)
        session.add(
            m.AuditLog(
                actor_id=seed.user,
                action="xoa_hop_dong",
                entity_type="contract",
                entity_id=seed.contract,
            )
        )
        session.commit()

        remaining = {
            "contracts": (m.Contract.id, seed.contract),
            "contract_versions": (m.ContractVersion.contract_id, seed.contract),
            "review_runs": (m.ReviewRun.id, seed.run),
            "findings": (m.Finding.id, seed.finding),
            "decisions": (m.Decision.finding_id, seed.finding),
            "approvals": (m.Approval.contract_id, seed.contract),
        }
        for table, (column, value) in remaining.items():
            count = session.exec(select(func.count()).where(col(column) == value)).one()
            assert count == 0, table
        logs = session.exec(
            select(m.AuditLog.action)
            .where(m.AuditLog.entity_type == "contract", m.AuditLog.entity_id == seed.contract)
            .order_by(col(m.AuditLog.id))
        ).all()
        assert logs == ["upload", "xoa_hop_dong"]

    # Cờ xóa chỉ sống trong giao dịch đã bật nó
    with Session(engine) as session:
        other = _seed(session)
        session.add(m.Decision(finding_id=other.finding, decided_by=other.user, action="chap_nhan"))
        session.commit()
        with pytest.raises(IntegrityError):
            session.exec(delete(m.Contract).where(col(m.Contract.id) == other.contract))


def test_audit_log_cannot_be_changed_even_when_purging(engine: Engine) -> None:
    with Session(engine) as session:
        log = m.AuditLog(action="dang_nhap")
        session.add(log)
        session.commit()
        for sql in (
            "DELETE FROM audit_log WHERE id = :id",
            "UPDATE audit_log SET action = 'khac' WHERE id = :id",
            "TRUNCATE audit_log",
        ):
            conn = session.connection()
            conn.execute(text("SET LOCAL legal_agent.purge = 'on'"))
            with pytest.raises(IntegrityError, match="chỉ được thêm dòng mới"):
                conn.execute(text(sql), {"id": log.id})
            session.rollback()


_NEW_VERSION = (
    "INSERT INTO contract_versions (contract_id, version_no, file_name, mime_type, size_bytes,"
    " sha256, storage_key, read_status, source_format, parsed, uploaded_by)"
    " VALUES (:contract, {no}, 'scan.pdf', 'application/pdf', 10, repeat('b', 64), :key,"
    " 'da_doc', '{fmt}', '{{}}', :user)"
)
_DECISION = (
    "INSERT INTO decisions (finding_id, decided_by, action, reason, edited_text)"
    " VALUES (:finding, :user, {values})"
)
_FINDING = (
    "INSERT INTO findings (run_id, position, item, outcome, method, explanation, proposal_kind,"
    " proposal_before, proposal_after) VALUES (:run, 1, 'MB-06', 'finding', 'llm', 'x', {values})"
)
_USER = "INSERT INTO users (email, full_name, role, password_hash) VALUES ({values}, 'h')"
_CLAUSE = (
    "INSERT INTO preferred_clauses (id, contract_type, clause_type, x_party, title, body, status,"
    " proposed_by, reviewed_by, reviewed_at, {column}) OVERRIDING SYSTEM VALUE"
    " VALUES (987654, 'dich_vu', 'phat_vi_pham', 'A', 't', 'b', 'da_duyet', :user, :user, now(),"
    " {value})"
)

BAD_ROWS = {
    "email chữ hoa": (_USER.format(values="'Ab@x.vn', 'A', 'chuyen_vien'"), "ck_users_email"),
    "vai trò lạ": (_USER.format(values="'ab@x.vn', 'A', 'admin'"), "ck_users_role"),
    "OCR khi chưa đồng ý": (
        _NEW_VERSION.format(no=2, fmt="ocr"),
        "ck_contract_versions_ocr_needs_consent",
    ),
    "trùng số phiên bản": (
        _NEW_VERSION.format(no=1, fmt="pdf"),
        "uq_contract_versions_contract_id_version_no",
    ),
    "hai lần rà soát cùng chạy": (
        "INSERT INTO review_runs (version_id, started_by) VALUES (:version, :user)",
        "uq_review_runs_running_version",
    ),
    "rà soát xong không có giờ kết thúc": (
        "INSERT INTO review_runs (version_id, started_by, status) VALUES (:version, :user, 'xong')",
        "ck_review_runs_finished_at",
    ),
    "đề xuất thay thiếu câu cũ": (
        _FINDING.format(values="'thay', NULL, 'x'"),
        "ck_findings_proposal",
    ),
    "đề xuất chèn lại có câu cũ": (
        _FINDING.format(values="'chen', 'x', 'y'"),
        "ck_findings_proposal",
    ),
    "từ chối không lý do": (
        _DECISION.format(values="'tu_choi', NULL, NULL"),
        "ck_decisions_reason",
    ),
    "từ chối lý do để trống": (
        _DECISION.format(values="'tu_choi', '   ', NULL"),
        "ck_decisions_reason",
    ),
    "sửa mà không có câu sửa": (
        _DECISION.format(values="'sua_chap_nhan', NULL, NULL"),
        "ck_decisions_edited_text",
    ),
    "chấp nhận kèm câu sửa": (
        _DECISION.format(values="'chap_nhan', NULL, 'câu khác'"),
        "ck_decisions_edited_text",
    ),
    "bản sinh khi duyệt thiếu kết quả áp dụng": (
        _NEW_VERSION.format(no=2, fmt="docx")
        .replace("uploaded_by)", "uploaded_by, origin)")
        .replace(":user)", ":user, 'ap_dung')"),
        "ck_contract_versions_applied_changes",
    ),
    "bản tải lên lại có kết quả áp dụng": (
        _NEW_VERSION.format(no=2, fmt="pdf")
        .replace("uploaded_by)", "uploaded_by, applied_changes)")
        .replace(":user)", ":user, '[]')"),
        "ck_contract_versions_applied_changes",
    ),
    "dự thảo thiếu thông tin soạn": (
        _NEW_VERSION.format(no=2, fmt="docx")
        .replace("uploaded_by)", "uploaded_by, origin)")
        .replace(":user)", ":user, 'du_thao')"),
        "ck_contract_versions_draft",
    ),
    "bản tải lên lại có thông tin soạn": (
        _NEW_VERSION.format(no=2, fmt="pdf")
        .replace("uploaded_by)", "uploaded_by, draft)")
        .replace(":user)", ":user, '{}')"),
        "ck_contract_versions_draft",
    ),
    "điều khoản đã gộp vào chỗ khác mà vẫn đang dùng": (
        _CLAUSE.format(column="merged_into_id", value="1"),
        "ck_preferred_clauses_merged",
    ),
    "điều khoản là bản sửa của chính nó": (
        _CLAUSE.format(column="replaces_id", value="987654"),
        "ck_preferred_clauses_replaces",
    ),
    "trả lại không nhận xét": (
        "INSERT INTO approvals (contract_id, version_id, actor_id, action)"
        " VALUES (:contract, :version, :user, 'tra_lai')",
        "ck_approvals_comment",
    ),
}


@pytest.mark.parametrize(("sql", "constraint"), BAD_ROWS.values(), ids=BAD_ROWS.keys())
def test_constraints_reject_bad_rows(engine: Engine, seed: Seed, sql: str, constraint: str) -> None:
    with engine.connect() as conn, pytest.raises(IntegrityError, match=constraint):
        conn.execute(text(sql), asdict(seed))
