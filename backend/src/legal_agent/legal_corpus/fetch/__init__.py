"""Tầng tải dữ liệu: HTTP client lịch sự + robots.txt. Không biết gì về từng website."""

from legal_agent.legal_corpus.fetch.client import PoliteClient, RobotsDisallowedError
from legal_agent.legal_corpus.fetch.robots import RobotsRules

__all__ = ["PoliteClient", "RobotsDisallowedError", "RobotsRules"]
