"""Dữ liệu rà soát mẫu cho test quyết định / trình duyệt: người dùng, hợp đồng, lần rà soát đã xong.

Tạo thẳng trong database tạm (conftest.pg_engine) — không gọi LLM.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fake_retrieval import FakeEmbedder
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlmodel import Session, col, select

from legal_agent import auth
from legal_agent.api.main import create_app
from legal_agent.config import Settings
from legal_agent.contract_reader import ParsedContract, ParsedParty
from legal_agent.contract_reader.structure import build_article
from legal_agent.db.models import DOCX_MIME, Contract, ContractVersion, ReviewRun
from legal_agent.db.models import Finding as FindingRow
from legal_agent.storage import LocalStorage

PASSWORD = "mat-khau-du-dai-123"
# Hợp đồng đã đọc của phiên bản 1: câu "phạt 2%" ở Điều 5 là chỗ đề xuất "thay" nhắm tới
PARSED = ParsedContract(
    source="hd.docx",
    source_format="docx",
    title="HỢP ĐỒNG DỊCH VỤ",
    parties=[
        ParsedParty(role="A", label="BÊN A", name="CÔNG TY X", details=[("Địa chỉ", "Hà Nội")]),
        ParsedParty(role="B", label="BÊN B", name="CÔNG TY Y", details=[("Địa chỉ", "Huế")]),
    ],
    articles=[
        build_article("5", "Phạt vi phạm", ["5.1. Bên vi phạm chịu phạt 2% giá trị hợp đồng."]),
        build_article("6", "Điều khoản chung", ["Hợp đồng có hiệu lực từ ngày ký."]),
    ],
)


@dataclass
class Seeded:
    contract_id: int
    version_id: int
    run_id: int
    findings: list[int]  # [thay, chen, không có đoạn sửa]


class Env:
    def __init__(self, client: TestClient, engine: Engine) -> None:
        self.client = client
        self.engine = engine

    def user(self, role: str = "chuyen_vien") -> tuple[int, str]:
        email = f"{role}-{uuid.uuid4().hex[:8]}@x.example"
        with Session(self.engine) as session:
            user = auth.create_user(
                session, email=email, full_name=f"Người {role}", role=role, password=PASSWORD
            )
            session.commit()
            user_id = user.id
        token = self.client.post(
            "/auth/token", data={"username": email, "password": PASSWORD}
        ).json()["access_token"]
        assert user_id is not None
        return user_id, token

    def seed(self, owner_id: int) -> Seeded:
        """Hợp đồng + phiên bản 1 + một lần rà soát đã xong với 3 đề xuất."""
        with Session(self.engine) as session:
            contract = Contract(title="Hợp đồng thử", created_by=owner_id)
            session.add(contract)
            session.flush()
            version = ContractVersion(
                contract_id=contract.id,
                version_no=1,
                file_name="hd.docx",
                mime_type=DOCX_MIME,
                size_bytes=10,
                sha256="c" * 64,
                storage_key=f"contracts/{uuid.uuid4().hex}.docx",
                read_status="da_doc",
                source_format="docx",
                parsed=PARSED.model_dump(mode="json"),
                uploaded_by=owner_id,
            )
            session.add(version)
            session.flush()
            seeded = Seeded(contract.id, version.id, self._run(session, version.id, owner_id), [])
            session.commit()
            seeded.findings = self._findings(seeded.run_id)
            return seeded

    def _run(self, session: Session, version_id: int, owner_id: int) -> int:
        run = ReviewRun(
            version_id=version_id,
            started_by=owner_id,
            status="xong",
            finished_at=datetime.now(UTC),
        )
        session.add(run)
        session.flush()
        rows = [
            {"proposal_kind": "thay", "proposal_before": "phạt 2%", "proposal_after": "phạt 8%"},
            {"proposal_kind": "chen", "proposal_after": "Điều 9. Bảo hành …"},
            {},
        ]
        for position, extra in enumerate(rows):
            session.add(
                FindingRow(
                    run_id=run.id,
                    position=position,
                    item=f"CH-{position + 1:02d}",
                    article="5" if position != 1 else None,
                    outcome="finding",
                    method="llm",
                    severity="cao",
                    explanation="Giải thích",
                    **extra,
                )
            )
        session.flush()
        assert run.id is not None
        return run.id

    def new_run(self, seeded: Seeded, owner_id: int) -> Seeded:
        with Session(self.engine) as session:
            run_id = self._run(session, seeded.version_id, owner_id)
            session.commit()
        return Seeded(seeded.contract_id, seeded.version_id, run_id, self._findings(run_id))

    def _findings(self, run_id: int) -> list[int]:
        with Session(self.engine) as session:
            return list(
                session.exec(
                    select(FindingRow.id)
                    .where(FindingRow.run_id == run_id)
                    .order_by(col(FindingRow.position))
                ).all()
            )

    def decide(self, token: str, finding_id: int, **body):
        return self.client.post(
            f"/findings/{finding_id}/decisions", headers=bearer(token), json=body
        )


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@contextmanager
def review_env(engine: Engine, tmp_path: Path, **settings: Any) -> Iterator[Env]:
    """`settings`: cấu hình đổi riêng cho test (vd giới hạn tần suất)."""
    app = create_app(
        FakeEmbedder,
        settings=Settings(session_cookie_secure=False, **settings),
        engine=engine,
        storage=LocalStorage(tmp_path),
    )
    with TestClient(app) as client:
        yield Env(client, engine)
