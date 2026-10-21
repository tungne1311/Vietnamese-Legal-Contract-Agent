from legal_agent.legal_corpus.fetch.robots import RobotsRules

TOKEN = "LegalContractAgent"
VBPL_ROBOTS = "User-Agent: *\nAllow: /\nDisallow: /api/\nDisallow: /Pages/\n"


def _rules(text: str) -> RobotsRules:
    return RobotsRules.from_response(200, text, product_token=TOKEN)


def test_longest_match_wins_even_if_allow_comes_first():
    # urllib.robotparser sẽ cho phép /api/ ở đây vì "Allow: /" đứng trước — RFC 9309 thì cấm
    rules = _rules(VBPL_ROBOTS)
    assert rules.allows("https://vbpl.vn/van-ban/chi-tiet/luat-thuong-mai-so-36-2005-qh11--26117")
    assert rules.allows("https://vbpl.vn/sitemap/1.xml")
    assert not rules.allows("https://vbpl.vn/api/document/26117")
    assert not rules.allows("https://vbpl.vn/Pages/vbpq-toanvan.aspx?ItemID=1")


def test_allow_wins_a_tie_and_wildcards_work():
    rules = _rules("User-agent: *\nDisallow: /a\nAllow: /a\nDisallow: /*.pdf$\n")
    assert rules.allows("https://x.vn/a")
    assert not rules.allows("https://x.vn/files/luat.pdf")
    assert rules.allows("https://x.vn/files/luat.pdf?download=1")


def test_specific_group_overrides_wildcard_group():
    text = "User-agent: *\nDisallow: /\n\nUser-agent: LegalContractAgent\nDisallow: /private/\n"
    rules = _rules(text)
    assert rules.allows("https://x.vn/van-ban/1")
    assert not rules.allows("https://x.vn/private/1")


def test_byte_order_mark_comments_and_empty_disallow():
    rules = _rules("﻿User-agent: *  # mọi bot\nDisallow:\n")
    assert rules.allows("https://congbao.chinhphu.vn/van-ban/x.htm")


def test_missing_robots_file_allows_everything():
    # RFC 9309: 4xx (trừ 429) → coi như không có robots.txt
    assert RobotsRules.from_response(404).allows("https://g7.cdnchinhphu.vn/api/download/stream")
    assert RobotsRules.from_response(403).allows("https://x.vn/a")


def test_unreachable_robots_file_disallows_everything():
    # RFC 9309: 5xx, 429 hoặc lỗi mạng/TLS → coi như cấm toàn bộ
    for status in (500, 503, 429, None):
        rules = RobotsRules.from_response(status, error="timeout")
        assert not rules.allows("https://x.vn/a")
        assert "coi như cấm" in rules.reason
