"""LLM giả cho test: trả lời theo kịch bản, không gọi Anthropic (test_agent.py, test_reviews.py)."""

import re

from fake_retrieval import make_chunk

from legal_agent.llm import Usage
from legal_agent.review.agent import (
    Digest,
    ItemAnswer,
    PartAnswers,
    Proposals,
    WholeAnswer,
    WholeAnswers,
)
from legal_agent.review.open_issues import IssueVerdict, LawPick, OpenIssues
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


# --- Bước rủi ro ngoài checklist (việc 5.5) ---------------------------------------------

LAW = make_chunk(
    "BLDS2015#D421",
    "1. Các bên thỏa thuận sửa đổi hợp đồng.\n2. Hợp đồng có thể được sửa đổi theo quy định.",
    applies_to=["dich_vu"],
)


class FakeLaw:
    def __init__(self, chunks=(LAW,)):
        self.chunks = list(chunks)
        self.queries: list[tuple[str, str | None]] = []

    def find(self, query, contract_type, limit):
        self.queries.append((query, contract_type))
        return self.chunks[:limit]


def make_verdict(verdict="can_xem_xet", basis=((1, "khoản 2"),), kind="trai_luat"):
    return IssueVerdict(
        reasoning="Điều 421 cho sửa đổi khi các bên thỏa thuận.",
        verdict=verdict,
        basis=[LawPick(number=n, clause=c) for n, c in basis],
        risk_kind=kind,
        explanation="Hợp đồng cho một bên tự sửa đổi; luật yêu cầu các bên thỏa thuận.",
    )


class OpenLlm(FakeLlm):
    """FakeLlm + bước explore (trả `issues` cho lần gửi có Điều của vấn đề) và judge."""

    def __init__(self, issues=(), verdict=None, answers=None):
        super().__init__(answers or {})
        self.issues = list(issues)
        self.verdict = verdict or make_verdict()
        self.explore_bodies: list[str] = []
        self.judge_bodies: list[str] = []

    def parse(self, *, system, blocks, schema, cached_blocks=0):
        if schema is OpenIssues:
            self.sent += [system, *blocks]
            self.calls.append((schema.__name__, cached_blocks))
            self.explore_bodies.append(blocks[-1])
            wanted = [
                i
                for i in self.issues
                if f'phan="Điều {i.article.removeprefix("Điều ")}"' in blocks[-1]
            ]
            return OpenIssues(issues=wanted)
        if schema is IssueVerdict:
            self.sent += [system, *blocks]
            self.calls.append((schema.__name__, cached_blocks))
            self.judge_bodies.append(blocks[-1])
            return self.verdict
        return super().parse(
            system=system, blocks=blocks, schema=schema, cached_blocks=cached_blocks
        )
