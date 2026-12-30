"""Đọc hợp đồng mẫu (data/contracts/templates/), hợp đồng thử (data/contracts/test/) và hợp đồng
thử dài (data/contracts/long/, việc 7.3 — không thuộc bộ 35 hợp đồng, không vào splits)."""

from pathlib import Path

import yaml
from pydantic import ValidationError

from legal_agent.contracts.models import ContractDoc

TEMPLATES_DIR = "templates"
TEST_DIR = "test"
LONG_DIR = "long"


class ContractFileError(Exception):
    """File hợp đồng không đọc được hoặc sai cấu trúc."""


def load_contract(path: Path) -> ContractDoc:
    try:
        with path.open(encoding="utf-8") as f:
            doc = ContractDoc.model_validate(yaml.safe_load(f))
    except (OSError, yaml.YAMLError) as exc:
        raise ContractFileError(f"{path.name}: {exc}") from exc
    except ValidationError as exc:
        raise ContractFileError(f"{path.name}: sai cấu trúc\n{exc}") from exc
    if doc.id != path.stem:
        raise ContractFileError(f"{path.name}: id '{doc.id}' phải trùng tên file")
    return doc


def load_contracts(contracts_dir: Path) -> list[ContractDoc]:
    """Mọi hợp đồng: mẫu trước, hợp đồng thử sau, mỗi nhóm theo thứ tự tên file."""
    return [
        load_contract(path)
        for sub in (TEMPLATES_DIR, TEST_DIR)
        for path in sorted((contracts_dir / sub).glob("*.yaml"))
    ]


def load_long_contracts(contracts_dir: Path) -> list[ContractDoc]:
    """Hợp đồng thử dài (trên 30 trang) — chỉ để thử bộ đọc, OCR, giao diện và thời gian rà soát."""
    return [load_contract(path) for path in sorted((contracts_dir / LONG_DIR).glob("*.yaml"))]


SPLITS_FILE = "splits.yaml"
SPLITS = ("tune", "holdout", "all")


def select_split(contracts_dir: Path, docs: list[ContractDoc], split: str) -> list[ContractDoc]:
    """Lọc hợp đồng theo phần đã chốt trong splits.yaml.

    tune: hợp đồng mẫu + hợp đồng thử không thuộc holdout; holdout: chỉ để báo cáo số liệu.
    """
    if split not in SPLITS:
        raise ContractFileError(f"split phải là một trong {', '.join(SPLITS)}")
    if split == "all":
        return docs
    try:
        with (contracts_dir / SPLITS_FILE).open(encoding="utf-8") as f:
            holdout = set(yaml.safe_load(f)["holdout"])
    except (OSError, yaml.YAMLError, KeyError, TypeError) as exc:
        raise ContractFileError(f"{SPLITS_FILE}: {exc}") from exc
    known = {d.id for d in docs if d.kind == "test"}
    if unknown := holdout - known:
        raise ContractFileError(f"{SPLITS_FILE}: không có hợp đồng thử {sorted(unknown)}")
    return [d for d in docs if (d.id in holdout) == (split == "holdout")]
