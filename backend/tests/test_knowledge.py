import pytest
from pydantic import ValidationError

from legal_agent.knowledge import KnowledgeBase, load_knowledge, validate_knowledge
from legal_agent.knowledge.models import Checklist, TextSource


@pytest.fixture
def kb(knowledge_dir) -> KnowledgeBase:
    return load_knowledge(knowledge_dir)


def _with_items(kb: KnowledgeBase, items) -> KnowledgeBase:
    return KnowledgeBase(kb.taxonomy, Checklist(version="test", items=items), kb.legal_sources)


def test_real_knowledge_files_are_consistent(kb):
    report = validate_knowledge(kb)
    assert report.errors == []


def test_duplicate_item_id_is_reported(kb):
    items = kb.checklist.items
    report = validate_knowledge(_with_items(kb, [*items, items[0]]))
    assert any("bị trùng" in e for e in report.errors)


def test_unknown_clause_type_and_legal_source_are_reported(kb):
    broken = kb.checklist.items[0].model_copy(
        update={"id": "X-01", "clause_type": "khong_ton_tai", "legal_basis": ["LUATMA#D1"]}
    )
    report = validate_knowledge(_with_items(kb, [*kb.checklist.items, broken]))
    assert any("X-01: clause_type 'khong_ton_tai'" in e for e in report.errors)
    assert any("văn bản 'LUATMA'" in e for e in report.errors)


def test_missing_check_for_mandatory_clause_is_reported(kb):
    items = [i for i in kb.checklist.items if i.id != "CH-03"]  # CH-03: thiếu đối tượng HĐ
    report = validate_knowledge(_with_items(kb, items))
    assert any("'doi_tuong' bắt buộc" in e for e in report.errors)


def test_unknown_article_reference_becomes_todo(kb):
    item = kb.checklist.items[0].model_copy(update={"id": "X-02", "legal_basis": ["BLDS2015#?"]})
    report = validate_knowledge(_with_items(kb, [*kb.checklist.items, item]))
    assert "X-02: tra điều cụ thể cho 'BLDS2015'" in report.todos


def test_text_source_needs_exactly_one_location():
    with pytest.raises(ValidationError):
        TextSource()
    with pytest.raises(ValidationError):
        TextSource(congbao="https://congbao.chinhphu.vn/x.htm", file="raw/manual/x.pdf")


def test_verified_item_must_have_legal_basis(kb):
    policy = next(i for i in kb.checklist.items if not i.legal_basis)
    claimed = policy.model_copy(update={"id": "X-03", "verified": True})
    report = validate_knowledge(_with_items(kb, [*kb.checklist.items, claimed]))
    assert "X-03: verified=true nhưng không có legal_basis" in report.errors


def test_rule_unit_must_exist_in_taxonomy(kb):
    item = next(i for i in kb.checklist.items if i.check_method == "rule" and i.rule is not None)
    bad_rule = item.rules[0].model_copy(update={"unit": "ngay_am_lich"})
    broken = item.model_copy(update={"id": "X-04", "rule": bad_rule})
    report = validate_knowledge(_with_items(kb, [*kb.checklist.items, broken]))
    assert any("X-04: đơn vị 'ngay_am_lich'" in e for e in report.errors)


def test_rule_groups_need_display_names(kb):
    item = next(i for i in kb.checklist.items if any(r.value_by for r in i.rules))
    rule = next(r for r in item.rules if r.value_by)
    renamed = rule.model_copy(update={"values": {**(rule.values or {}), "nhom_la": 1.0}})
    unknown = rule.model_copy(update={"value_by": "chieu_la"})
    for n, bad in enumerate((renamed, unknown)):
        broken = item.model_copy(update={"id": f"X-1{n}", "rule": bad})
        report = validate_knowledge(_with_items(kb, [*kb.checklist.items, broken]))
        expected = "nhóm 'nhom_la'" if n == 0 else "value_by 'chieu_la'"
        assert any(e.startswith(f"X-1{n}: {expected}") for e in report.errors), report.errors


def test_group_if_found_must_name_another_quantity_and_a_known_group(kb):
    item = next(i for i in kb.checklist.items if any(r.group_if_found for r in i.rules))
    cond = next(r for r in item.rules if r.group_if_found)
    assert cond.group_if_found is not None
    bad = cond.model_copy(
        update={
            "group_if_found": cond.group_if_found.model_copy(
                update={"extract": cond.extract, "group": "khong_ro"}
            )
        }
    )
    rules = [bad if r is cond else r for r in item.rules]
    broken = item.model_copy(update={"id": "X-06", "rule": rules})
    report = validate_knowledge(_with_items(kb, [*kb.checklist.items, broken]))
    assert any(e.startswith("X-06: group_if_found.extract") for e in report.errors)
    assert any(e.startswith("X-06: group_if_found.group 'khong_ro'") for e in report.errors)


def test_all_items_are_settled(kb):
    assert all(i.is_settled for i in kb.checklist.items)


def test_policy_without_approval_is_a_todo(kb):
    policy = next(i for i in kb.checklist.items if i.is_policy)
    pending = policy.model_copy(update={"id": "X-05", "approval": None})
    report = validate_knowledge(_with_items(kb, [*kb.checklist.items, pending]))
    assert "X-05: chính sách chưa được phê duyệt (approval)" in report.todos
    assert not pending.is_settled


def test_approval_is_not_for_items_with_legal_basis(kb):
    policy = next(i for i in kb.checklist.items if i.is_policy)
    legal = next(i for i in kb.checklist.items if not i.is_policy)
    misuse = legal.model_copy(update={"id": "X-06", "approval": policy.approval})
    report = validate_knowledge(_with_items(kb, [*kb.checklist.items, misuse]))
    assert any(e.startswith("X-06: có legal_basis") for e in report.errors)
