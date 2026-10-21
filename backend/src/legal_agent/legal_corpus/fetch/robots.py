"""Đọc robots.txt theo RFC 9309.

Không dùng urllib.robotparser vì nó áp luật theo thứ tự xuất hiện ("luật đầu tiên khớp
thắng"), trong khi RFC 9309 quy định luật khớp DÀI NHẤT thắng (hòa thì Allow thắng).
Ví dụ robots.txt của vbpl.vn có "Allow: /" đứng trước "Disallow: /api/": urllib cho phép
/api/, RFC 9309 thì cấm.
"""

import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass(frozen=True)
class _Rule:
    allow: bool
    pattern: str
    regex: re.Pattern[str]


def _compile(pattern: str) -> re.Pattern[str]:
    """'*' khớp mọi chuỗi, '$' ở cuối neo hết đường dẫn."""
    anchored = pattern.endswith("$")
    body = re.escape(pattern.removesuffix("$")).replace(r"\*", ".*")
    return re.compile(body + ("$" if anchored else ""))


@dataclass(frozen=True)
class RobotsRules:
    """Luật robots.txt áp cho một origin, đã chọn sẵn nhóm luật theo user-agent của crawler."""

    rules: tuple[_Rule, ...] = field(default=())
    allow_all: bool = True
    reason: str = ""

    def allows(self, url: str) -> bool:
        if not self.rules:
            return self.allow_all
        parts = urlsplit(url)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        matches = [r for r in self.rules if r.regex.match(path)]
        if not matches:
            return True
        best = max(matches, key=lambda r: (len(r.pattern), r.allow))  # dài nhất; hòa → Allow
        return best.allow

    @classmethod
    def parse(cls, text: str, product_token: str) -> "RobotsRules":
        groups: list[tuple[list[str], list[_Rule]]] = []
        agents: list[str] = []
        rules: list[_Rule] = []
        last_was_agent = False
        for raw in text.lstrip("﻿").splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (part.strip() for part in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if not last_was_agent:  # bắt đầu nhóm mới
                    agents, rules = [], []
                    groups.append((agents, rules))
                agents.append(value.lower())
                last_was_agent = True
            elif key in ("allow", "disallow") and groups:
                if value:  # "Disallow:" rỗng = không cấm gì
                    rules.append(_Rule(key == "allow", value, _compile(value)))
                last_was_agent = False

        token = product_token.lower()
        selected = [r for a, rs in groups if token in a for r in rs]
        if not any(token in a for a, _ in groups):
            selected = [r for a, rs in groups if "*" in a for r in rs]
        return cls(rules=tuple(selected), allow_all=True, reason="luật trong robots.txt")

    @classmethod
    def from_response(
        cls, status_code: int | None, text: str = "", product_token: str = "*", error: str = ""
    ) -> "RobotsRules":
        """Diễn giải kết quả tải robots.txt (status None = lỗi mạng/TLS)."""
        if status_code is not None and 200 <= status_code < 300:
            return cls.parse(text, product_token)
        if status_code is not None and 400 <= status_code < 500 and status_code != 429:
            return cls(allow_all=True, reason=f"không có robots.txt (HTTP {status_code})")
        detail = f"HTTP {status_code}" if status_code is not None else error
        return cls(allow_all=False, reason=f"không tải được robots.txt ({detail}) → coi như cấm")
