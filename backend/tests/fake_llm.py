"""LLM giả cho test: trả lời theo kịch bản, không gọi Anthropic (test_agent.py, test_reviews.py)."""

import re

from legal_agent.llm import Usage
from legal_agent.review.agent import (
    Digest,
    ItemAnswer,
    PartAnswers,
    Proposals,
    WholeAnswer,
    WholeAnswers,
)
from legal_agent.review.rules import ExtractedValue


def extracted_value(
    item, extract, value, unit, group=None, found=True, *, quote="đoạn trích", group_quote=""
):
    return ExtractedValue(
        item=item,
        extract=extract,
        quote=quote,
        found=found,
        value=value,
        unit=unit,
        group=group,
        group_quote=group_quote,
        note="",
    )


class FakeLlm:
    """Trả lời theo kịch bản; ghi lại mọi khối nội dung được gửi đi."""

    model = "fake"

    def __init__(self, answers: dict[tuple[str, str], ItemAnswer], fixes=(), values=None):
        self.usage = Usage()
        self.sent: list[str] = []
        self.calls: list[tuple[str, int]] = []
        self._answers = answers  # (nhãn phần, item) → câu trả lời
        self._fixes = list(fixes)  # đề xuất sửa trả về khi được hỏi đúng item
        # (nhãn phần, item `rule`) → giá trị trích; không có thì "hợp đồng không nói tới"
        self._values: dict[tuple[str, str], list[ExtractedValue]] = dict(values or {})

    def parse(self, *, system, blocks, schema, cached_blocks=0):
        self.sent += [system, *blocks]
        self.calls.append((schema.__name__, cached_blocks))
        self.usage.add("claude-haiku-5-5", 1000, 200, 0, 0)
        body = blocks[-1]
        if schema is Digest:
            return Digest(summary="Hợp đồng dịch vụ vệ sinh tòa nhà.", facts=[])
        if schema is Proposals:
            return Proposals(fixes=[f for f in self._fixes if f"## {f.item} · " in body])
        asked = re.findall(r"^## ([A-Z]{2}-\d+) · (ĐÁNH GIÁ|TRÍCH)", body, re.M)
        if schema is WholeAnswers:
            return WholeAnswers(
                answers=[
                    WholeAnswer(item=i, reasoning="", article=None, quote="", answer="khong")
                    for i, _ in asked
                ]
            )
        part = re.search(r"^# PHẦN CẦN RÀ SOÁT: (?:Điều (\S+)|(.+))$", body, re.M)
        label = part.group(1) or part.group(2)
        answers, values = [], []
        for item, kind in asked:
            if kind == "TRÍCH":
                if (label, item) in self._values:
                    values += self._values[(label, item)]
                    continue
                for extract in re.findall(rf"(?s)## {item} .*?extract `(\w+)`", body)[:1]:
                    values.append(extracted_value(item, extract, None, None, found=False))
                continue
            answers.append(
                self._answers.get(
                    (label, item), ItemAnswer(item=item, reasoning="", quote="", answer="khong")
                )
            )
        return PartAnswers(answers=answers, values=values)


class FakeLegal:
    def cite(self, ref_text):
        return f"Nội dung giả của {ref_text}"
