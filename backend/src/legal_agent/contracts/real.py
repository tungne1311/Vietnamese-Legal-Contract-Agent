"""Nhãn rủi ro cho hợp đồng THẬT (data/contracts/real/) — bộ chấm bên ngoài.

Khác hợp đồng thử: nội dung hợp đồng không nằm trong YAML (file gốc ở data/private/real/, không
có trong git), nên file nhãn chỉ ghi hồ sơ hợp đồng (Plan) và đáp án:

    expected      rủi ro Agent phải báo (như hợp đồng thử)
    not_expected  bẫy: chỗ dễ báo nhầm nhưng không phải rủi ro
    acceptable    báo hay không báo đều chấp nhận, không tính điểm — ô để trống trong mẫu, nội
                  dung nằm ở tài liệu dẫn chiếu không đính kèm, hoặc nhận định còn tranh cãi

Ngoài ba nhóm trên, item áp dụng được mà Agent báo → báo nhầm (thế giới đóng, như hợp đồng thử).
"""

from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import ValidationError

from legal_agent.contracts.loader import ContractFileError
from legal_agent.contracts.models import ExpectedFinding, NotExpected, _Strict
from legal_agent.contracts.validation import applies
from legal_agent.knowledge.models import ChecklistItem

REAL_DIR = "real"
LABELS_DIR = "labels"
MANIFEST_FILE = "manifest.yaml"


class Acceptable(_Strict):
    item: str
    article: str | None = None
    reason: str


class RealContractLabels(_Strict):
    id: str  # = tên file nhãn = id trong manifest
    contract_type: str
    condition: Literal["thuong_mai", "dan_su"] | None = None
    x_party: Literal["A", "B"]
    x_role: str
    labeled_by: str
    labeled_at: date
    status: Literal["draft", "reviewed"]
    reviewed_by: str | None = None  # người duyệt (bắt buộc khi status: reviewed)
    reviewed_at: date | None = None
    summary: str
    notes: list[str] = []  # nhận xét chung của người gắn nhãn (không tính điểm)
    expected: list[ExpectedFinding] = []
    not_expected: list[NotExpected] = []
    acceptable: list[Acceptable] = []


def load_manifest(contracts_dir: Path) -> list[dict]:
    path = contracts_dir / REAL_DIR / MANIFEST_FILE
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))["contracts"]
    except (OSError, yaml.YAMLError, KeyError, TypeError) as exc:
        raise ContractFileError(f"{MANIFEST_FILE}: {exc}") from exc


def load_real_labels(contracts_dir: Path) -> list[RealContractLabels]:
    labels = []
    for path in sorted((contracts_dir / REAL_DIR / LABELS_DIR).glob("*.yaml")):
        try:
            label = RealContractLabels.model_validate(
                yaml.safe_load(path.read_text(encoding="utf-8"))
            )
        except (OSError, yaml.YAMLError) as exc:
            raise ContractFileError(f"{path.name}: {exc}") from exc
        except ValidationError as exc:
            raise ContractFileError(f"{path.name}: sai cấu trúc\n{exc}") from exc
        if label.id != path.stem:
            raise ContractFileError(f"{path.name}: id '{label.id}' phải trùng tên file")
        labels.append(label)
    return labels


# Tra nội dung một Điều của hợp đồng thật: (id hợp đồng, số Điều) → "tiêu đề\nnội dung";
# "" nếu hợp đồng không có Điều đó; None nếu chưa đọc được hợp đồng (vd bản scan chưa OCR).
ArticleLookup = Callable[[str, str], str | None]


def validate_real_labels(
    labels: Sequence[RealContractLabels],
    manifest: Sequence[dict],
    items: Sequence[ChecklistItem],
    article_text: ArticleLookup | None = None,
    quote_in: Callable[[str, str], bool] | None = None,
) -> tuple[list[str], list[str]]:
    """Trả về (lỗi, việc cần làm). Kiểm tra trích dẫn chỉ khi có article_text và quote_in."""
    by_id = {i.id: i for i in items}
    known = {m["id"]: m for m in manifest}
    errors: list[str] = []
    todos: list[str] = []
    for label in labels:
        where = label.id
        entry = known.get(label.id)
        if entry is None:
            errors.append(f"{where}: không có trong manifest")
        elif entry.get("x_party") not in (None, label.x_party):
            errors.append(f"{where}: x_party khác manifest ({entry.get('x_party')})")
        if label.status == "reviewed" and not (label.reviewed_by and label.reviewed_at):
            errors.append(f"{where}: status reviewed cần reviewed_by và reviewed_at")
        groups = {
            "expected": [(e.item, e.article) for e in label.expected],
            "not_expected": [(n.item, n.article) for n in label.not_expected],
            "acceptable": [(a.item, a.article) for a in label.acceptable],
        }
        seen: dict[tuple[str, str | None], str] = {}
        for group, keys in groups.items():
            for item_id, article in keys:
                item = by_id.get(item_id)
                if item is None:
                    errors.append(f"{where}: {group} có item lạ {item_id}")
                    continue
                if not applies(item, label):
                    errors.append(f"{where}: {item_id} không áp dụng cho hợp đồng này ({group})")
                key = (item_id, article)
                if key in seen:
                    errors.append(
                        f"{where}: {item_id} (Điều {article}) nằm ở cả {seen[key]} và {group}"
                    )
                seen[key] = group
        for expected in label.expected:
            for other in expected.accept_also:
                if other not in by_id:
                    errors.append(f"{where}: accept_also có item lạ {other}")
        if article_text is None or quote_in is None:
            continue
        checked = 0
        for expected in label.expected:
            if expected.article is None:
                continue
            text = article_text(label.id, expected.article)
            if text is None:
                continue
            checked += 1
            if text == "":
                errors.append(f"{where}: {expected.item} — không có Điều {expected.article}")
            elif expected.quote and not quote_in(expected.quote, text):
                errors.append(
                    f"{where}: {expected.item} — trích dẫn không có nguyên văn trong Điều "
                    f"{expected.article}: “{expected.quote[:60]}”"
                )
        unchecked = sum(1 for e in label.expected if e.article) - checked
        if unchecked:
            todos.append(f"{where}: {unchecked} trích dẫn chưa kiểm tra (bản scan — cần OCR)")
    return errors, todos
