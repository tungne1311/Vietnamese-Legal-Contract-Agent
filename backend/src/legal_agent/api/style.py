"""Quy ước văn phong của X (việc 6.3) — chỉ đọc, cho trang "Bộ nhớ tổ chức" (việc 6.5).

Quy ước nằm trong `data/knowledge/style.yaml` (trong git, có người chịu trách nhiệm như checklist);
`legal-agent knowledge validate` kiểm khớp với hợp đồng mẫu của X. Sửa quy ước là sửa file đó và
sửa mẫu cho khớp — không sửa qua giao diện (docs/style.md).
"""

from datetime import date

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from legal_agent.api.deps import CurrentUserDep, SettingsDep
from legal_agent.api.reviews import knowledge
from legal_agent.knowledge.models import NumberStyle

router = APIRouter(tags=["bộ nhớ tổ chức"])

# Ví dụ đánh số khoản thứ nhất của Điều 9
NUMBERING_EXAMPLES: dict[str, str] = {"dieu_khoan": "9.1.", "khoan": "1.", "ngoac": "(1)"}


class StyleTypeOut(BaseModel):
    contract_type: str
    name: str  # "Hợp đồng dịch vụ"
    template: str | None  # hợp đồng mẫu của X cho loại này (đối chiếu khi kiểm quy ước)
    x: str  # X tự gọi mình trong thân hợp đồng, vd "Bên A"
    other: str
    x_label: str  # tên vai trò của X ở nhãn các bên, vd "Bên sử dụng dịch vụ"
    other_label: str
    currency: str  # đơn vị viết sau số tiền


class StyleOut(BaseModel):
    version: str
    numbering: NumberStyle
    numbering_example: str  # "9.1."
    points: str  # "(a)" | "a)"
    blank: str  # "[●]"
    reviewed_on: date | None
    reviewer: str | None
    pending: str | None  # việc còn chờ (vd trưởng phòng xác nhận)
    contract_types: list[StyleTypeOut]


@router.get("/style")
def x_style(user: CurrentUserDep, settings: SettingsDep) -> StyleOut:
    """Quy ước văn phong của X: cách gọi các bên, đánh số khoản / điểm, ô trống, đơn vị tiền theo
    từng loại hợp đồng X tự soạn. Bước đề xuất sửa và soạn dự thảo dùng quy ước này."""
    kb = knowledge(settings)
    style = kb.style
    if style is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chưa có quy ước văn phong của X")
    templates = (
        {code: form.template for code, form in kb.drafting.forms.items()} if kb.drafting else {}
    )
    return StyleOut(
        version=style.version,
        numbering=style.numbering,
        numbering_example=NUMBERING_EXAMPLES[style.numbering],
        points=style.points,
        blank=style.blank,
        reviewed_on=style.review.date if style.review else None,
        reviewer=style.review.reviewer if style.review else None,
        pending=style.review.pending if style.review else None,
        contract_types=[
            StyleTypeOut(
                contract_type=code,
                name=kb.taxonomy.contract_types[code].name
                if code in kb.taxonomy.contract_types
                else code,
                template=templates.get(code),
                x=entry.x,
                other=entry.other,
                x_label=entry.x_label,
                other_label=entry.other_label,
                currency=entry.currency,
            )
            for code, entry in style.contract_types.items()
        ],
    )
