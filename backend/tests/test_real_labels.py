"""Nhãn hợp đồng thật (data/contracts/real/): định dạng, kiểm tra, cách chấm "acceptable".

Không cần file hợp đồng thật (data/private/ không có trong git): trích dẫn được kiểm tra bằng
một hàm tra cứu giả.
"""

import pytest

from legal_agent.config import REPO_ROOT
from legal_agent.contracts.real import (
    RealContractLabels,
    load_manifest,
    load_real_labels,
    validate_real_labels,
)
from legal_agent.knowledge import load_knowledge
from legal_agent.review.agent import quote_in
from legal_agent.review.evaluation import score_findings
from legal_agent.review.models import Finding

CONTRACTS = REPO_ROOT / "data" / "contracts"


@pytest.fixture(scope="module")
def items():
    return load_knowledge(REPO_ROOT / "data" / "knowledge").checklist.items


def test_every_manifest_entry_has_valid_labels(items):
    manifest = load_manifest(CONTRACTS)
    labels = load_real_labels(CONTRACTS)
    assert {m["id"] for m in manifest} == {lb.id for lb in labels}
    errors, _ = validate_real_labels(labels, manifest, items)
    assert errors == []
    for label in labels:
        # chưa duyệt: labeled_by ghi "CHƯA … duyệt"; đã duyệt: người duyệt ở reviewed_by
        assert (label.status == "draft") == ("CHƯA" in label.labeled_by), label.id


def _label(**overrides):
    data = {
        "id": "R-T",
        "contract_type": "dich_vu",
        "condition": "thuong_mai",
        "x_party": "A",
        "x_role": "ben_mua",
        "labeled_by": "test",
        "labeled_at": "2026-11-14",
        "status": "draft",
        "summary": "thử",
        "expected": [
            {"item": "NB-01", "article": "4", "quote": "trong thời hạn 02 ngày", "note": "x"}
        ],
    }
    return RealContractLabels.model_validate({**data, **overrides})


def test_validation_catches_wrong_quote_inapplicable_item_and_duplicates(items):
    manifest = [{"id": "R-T", "x_party": "A"}]
    texts = {"4": "Điều 4. Thanh toán\nBên A thanh toán trong thời hạn 30 ngày."}

    def lookup(_cid, article):
        return texts.get(article, "")

    errors, _ = validate_real_labels([_label()], manifest, items, lookup, quote_in)
    assert any("không có nguyên văn" in e for e in errors)

    bad = _label(
        expected=[{"item": "LD-26", "note": "x"}],  # item lao động cho hợp đồng dịch vụ
        not_expected=[{"item": "CH-07", "article": "2", "reason": "x"}],
        acceptable=[{"item": "CH-07", "article": "2", "reason": "x"}],
    )
    errors, _ = validate_real_labels([bad], manifest, items)
    assert any("LD-26 không áp dụng" in e for e in errors)
    assert any("CH-07" in e and "cả" in e for e in errors)


def test_reviewed_labels_must_name_the_reviewer(items):
    errors, _ = validate_real_labels([_label(status="reviewed")], [{"id": "R-T"}], items)
    assert any("reviewed_by" in e for e in errors)
    ok = _label(status="reviewed", reviewed_by="Nguyễn Văn B", reviewed_at="2026-11-20")
    assert validate_real_labels([ok], [{"id": "R-T"}], items)[0] == []


def test_unreadable_contract_is_a_todo_not_an_error(items):
    errors, todos = validate_real_labels(
        [_label()], [{"id": "R-T"}], items, lambda *_: None, quote_in
    )
    assert errors == [] and todos == ["R-T: 1 trích dẫn chưa kiểm tra (bản scan — cần OCR)"]


def test_acceptable_items_are_not_counted_as_false_alarms(items):
    label = _label(acceptable=[{"item": "NB-05", "reason": "để trống"}])
    findings = [
        Finding(item="NB-01", article="4", explanation="x", method="rule"),
        Finding(item="NB-05", explanation="x", method="rule"),  # chấp nhận được
        Finding(item="CH-07", explanation="x", method="llm"),  # báo nhầm
    ]
    score = score_findings(findings, label, items)
    assert score.found == ["NB-01"]
    assert score.false == ["CH-07"]
