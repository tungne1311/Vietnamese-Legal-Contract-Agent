"""Gọi LLM và nhận về dữ liệu có cấu trúc (Pydantic) — mọi lần gọi đều qua `StructuredLlm.parse`.

Nhờ đi qua một chỗ:
- test chạy bằng LLM giả (không mạng, không tốn tiền);
- đổi mô hình hoặc nhà cung cấp chỉ sửa một file;
- token và chi phí của từng lần gọi được cộng dồn vào `Usage`.

KHÔNG ghi nội dung prompt hay câu trả lời vào log: nội dung hợp đồng là dữ liệu mật.
"""

import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

import anthropic
from pydantic import BaseModel

# USD cho 1 triệu token (input, output) — bảng giá Anthropic API, 11/2026. Chỉ để ƯỚC TÍNH chi phí.
# Haiku 5.5: giá cho prompt ≤ 100K token (prompt dài hơn tính giá cao hơn; ở đây không gặp).
PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-fable-5-2": (8.00, 40.00),
}
CACHE_WRITE_MULTIPLIER = 1.25  # ghi cache 5 phút
CACHE_READ_MULTIPLIER = 0.10


class LlmError(Exception):
    """Gọi LLM thất bại hoặc câu trả lời không dùng được."""


class LlmRefusal(LlmError):
    """Mô hình từ chối trả lời (stop_reason = refusal)."""


@dataclass
class Usage:
    """Token và chi phí ước tính, cộng dồn qua nhiều lần gọi (an toàn khi gọi song song)."""

    calls: int = 0
    input_tokens: int = 0  # không tính phần đọc/ghi cache
    output_tokens: int = 0  # gồm cả token suy nghĩ (thinking)
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    cost_usd: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def add(self, model: str, input_tokens: int, output_tokens: int, write: int, read: int) -> None:
        price_in, price_out = PRICES_PER_MTOK.get(model, (0.0, 0.0))
        cost = (
            input_tokens * price_in
            + write * price_in * CACHE_WRITE_MULTIPLIER
            + read * price_in * CACHE_READ_MULTIPLIER
            + output_tokens * price_out
        ) / 1_000_000
        with self._lock:
            self.calls += 1
            self.input_tokens += input_tokens
            self.output_tokens += output_tokens
            self.cache_write_tokens += write
            self.cache_read_tokens += read
            self.cost_usd += cost

    def to_dict(self) -> dict[str, float]:
        return {
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cache_write_tokens": self.cache_write_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "cost_usd": round(self.cost_usd, 6),
        }


class StructuredLlm(Protocol):
    model: str
    usage: Usage

    def parse[M: BaseModel](
        self, *, system: str, blocks: Sequence[str], schema: type[M], cached_blocks: int = 0
    ) -> M:
        """Gửi `system` + các khối nội dung của tin nhắn người dùng, nhận về một `schema`.

        system luôn được cache. cached_blocks: số khối đầu của `blocks` dùng chung giữa nhiều lần
        gọi (vd bối cảnh của cùng một hợp đồng) → đánh dấu cache sau khối thứ cached_blocks.
        """
        ...


class AnthropicLlm:
    """Claude qua Anthropic API, structured output bằng `messages.parse`."""

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        effort: str = "medium",
        max_tokens: int = 16000,
        max_retries: int = 4,
        timeout: float = 300.0,
    ) -> None:
        self.model = model
        self.effort = effort  # vào dấu vân tay của lần rà soát (review/incremental.py)
        self.usage = Usage()
        self._effort = effort
        self._max_tokens = max_tokens
        self._client = anthropic.Anthropic(
            api_key=api_key, max_retries=max_retries, timeout=timeout
        )

    def parse[M: BaseModel](
        self, *, system: str, blocks: Sequence[str], schema: type[M], cached_blocks: int = 0
    ) -> M:
        content = []
        for i, text in enumerate(blocks, 1):
            block: dict = {"type": "text", "text": text}
            if i == cached_blocks:
                block["cache_control"] = {"type": "ephemeral"}
            content.append(block)
        try:
            # Không gửi temperature/top_p: các mô hình hiện tại từ chối (400). Thinking để mặc
            # định (adaptive), độ sâu điều khiển bằng effort.
            response = self._client.messages.parse(
                model=self.model,
                max_tokens=self._max_tokens,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": content}],
                output_config={"effort": self._effort},
                output_format=schema,
            )
        except anthropic.AuthenticationError as exc:
            raise LlmError("Khóa API không hợp lệ (LCA_ANTHROPIC_API_KEY)") from exc
        except anthropic.PermissionDeniedError as exc:
            raise LlmError(f"Khóa API không có quyền dùng {self.model}") from exc
        except anthropic.NotFoundError as exc:
            raise LlmError(f"Không có mô hình {self.model}") from exc
        except anthropic.BadRequestError as exc:
            raise LlmError(f"Yêu cầu bị từ chối (400): {exc.message}") from exc
        except anthropic.APIStatusError as exc:  # 429/5xx đã được SDK thử lại max_retries lần
            raise LlmError(f"Lỗi API {exc.status_code} (request {exc.request_id})") from exc
        except anthropic.APIConnectionError as exc:
            raise LlmError("Không kết nối được tới Anthropic API") from exc

        u = response.usage
        self.usage.add(
            self.model,
            u.input_tokens,
            u.output_tokens,
            u.cache_creation_input_tokens or 0,
            u.cache_read_input_tokens or 0,
        )
        if response.stop_reason == "refusal":
            category = response.stop_details.category if response.stop_details else None
            raise LlmRefusal(f"Mô hình từ chối trả lời (loại: {category})")
        if response.stop_reason == "max_tokens":
            raise LlmError(f"Câu trả lời bị cắt vì vượt max_tokens={self._max_tokens}")
        if response.parsed_output is None:
            raise LlmError(f"Không đọc được câu trả lời (stop_reason={response.stop_reason})")
        return response.parsed_output
