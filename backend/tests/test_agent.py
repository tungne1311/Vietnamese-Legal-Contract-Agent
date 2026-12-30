"""Rà soát có LLM: ẩn danh hóa, kiểm chứng trích dẫn, so ngưỡng rule, cả luồng với LLM giả.

Không gọi API thật: FakeLlm trả lời theo kịch bản và ghi lại mọi nội dung được gửi đi.
"""

import dataclasses

import pytest
from fake_llm import FakeLegal, FakeLlm
from fake_llm import extracted_value as _value

from legal_agent.config import REPO_ROOT
from legal_agent.contract_reader import read_contract
from legal_agent.contract_reader.models import ParsedParty
from legal_agent.contracts import load_contracts, render_docx, select_split
from legal_agent.knowledge import load_knowledge
from legal_agent.llm import LlmError, Redactor
from legal_agent.retrieval.templates import (
    FileTemplateClauses,
    TemplateClause,
    WithPreferred,
    template_clauses_from_docs,
)
from legal_agent.review import ClauseClassifier, review_contract
from legal_agent.review.agent import (
    _PROPOSE_SYSTEM,
    NOTE_LABEL,
    ContractAgent,
    ItemAnswer,
    PartAnswers,
    ProposedFix,
    quote_in,
)
from legal_agent.review.evaluation import score_findings, summarize_findings
from legal_agent.review.rules import evaluate_item
from legal_agent.review.style import CONVENTIONS_HEADING

X_TAX_CODES = ["0100000001", "0100000002", "0100000003", "0100000004"]


@pytest.fixture(scope="module")
def kb():
    return load_knowledge(REPO_ROOT / "data" / "knowledge")


@pytest.fixture(scope="module")
def items(kb):
    return {i.id: i for i in kb.checklist.items}


@pytest.fixture(scope="module")
def units(kb):
    return dict(kb.taxonomy.units)


# --- Ẩn danh hóa --------------------------------------------------------------------


def test_redactor_hides_identities_and_restores_them():
    parties = [
        ParsedParty(
            role="A",
            label="BÊN MUA (Bên A):",
            name="CÔNG TY CỔ PHẦN TẬP ĐOÀN X",
            details=[
                ("Mã số doanh nghiệp", "0100000001"),
                ("Địa chỉ", "Tầng 18, Tòa nhà X Tower, số 99 đường Trần Duy Hưng, Hà Nội"),
                ("Người đại diện", "Ông Nguyễn Văn An"),
                ("Chức vụ", "Tổng Giám đốc"),
            ],
            is_x=True,
        ),
        ParsedParty(
            role="B",
            label="NGƯỜI LAO ĐỘNG (Bên B):",
            name="Bà Phan Thị Hồng Nhung",
            details=[("Giới tính", "Nữ"), ("Số CCCD", "001190012345")],
        ),
    ]
    redactor = Redactor(parties)
    text = (
        "Công ty Cổ phần Tập đoàn X (MST 0100000001) do ông Nguyễn Văn An – Tổng Giám đốc đại "
        "diện, trả lương cho Bà Phan Thị Hồng Nhung qua tài khoản 19034567890123, email "
        "nhung.pt@example.com, điện thoại 0912 345 678. Mức lương 12.500.000 đồng/tháng, "
        "phạt 8% giá trị phần nghĩa vụ bị vi phạm."
    )
    hidden = redactor.redact(text)
    for secret in (
        "Tập đoàn X",
        "0100000001",
        "Nguyễn Văn An",
        "Phan Thị Hồng Nhung",
        "19034567890123",
        "nhung.pt@example.com",
        "0912 345 678",
    ):
        assert secret.lower() not in hidden.lower()
    # số tiền, tỷ lệ, chức vụ được giữ vì checklist cần
    assert "12.500.000 đồng/tháng" in hidden and "8%" in hidden and "Tổng Giám đốc" in hidden
    assert "[BÊN_A_TÊN]" in hidden
    assert redactor.restore(hidden).lower() == text.lower()


def test_redactor_skips_short_values_that_would_break_text():
    party = ParsedParty(role="B", label="NLĐ", name="Ông Lê Văn Tư", details=[("Dân tộc", "Kinh")])
    hidden = Redactor([party]).redact("Kinh doanh, Kinh tế")
    assert hidden == "Kinh doanh, Kinh tế"


# --- Kiểm chứng trích dẫn ------------------------------------------------------------


def test_quote_must_be_verbatim():
    text = (
        "17.2. Bên B có quyền đơn phương chấm dứt Hợp đồng\n"
        "vào bất kỳ thời điểm nào, bằng “thông báo”."
    )
    assert quote_in("Bên B có quyền đơn phương chấm dứt Hợp đồng vào bất kỳ thời điểm nào", text)
    assert quote_in('bằng "thông báo".', text)  # ngoặc kép thẳng/cong như nhau
    assert quote_in("Bên B có quyền … vào bất kỳ thời điểm nào", text)  # các đoạn con đúng thứ tự
    assert not quote_in("vào bất kỳ thời điểm nào … Bên B có quyền", text)
    assert not quote_in("Bên A có quyền đơn phương chấm dứt Hợp đồng", text)  # sửa một chữ
    assert not quote_in("Bên B", text)  # quá ngắn
    assert not quote_in("", text)


# --- Rule: Python so ngưỡng ---------------------------------------------------------------


def test_rule_penalty_cap(items, units):
    extract = "muc_phat_tren_gia_tri_phan_nghia_vu_vi_pham"
    assert (
        evaluate_item(items["CH-13"], [_value("CH-13", extract, 12, "phan_tram")], units).outcome
        == "finding"
    )
    assert (
        evaluate_item(items["CH-13"], [_value("CH-13", extract, 8, "phan_tram")], units).outcome
        == "ok"
    )
    # không nói tới → không có rủi ro; nói tới mà không ra số → cần xem xét
    assert (
        evaluate_item(
            items["CH-13"], [_value("CH-13", extract, None, None, found=False)], units
        ).outcome
        == "ok"
    )
    assert (
        evaluate_item(items["CH-13"], [_value("CH-13", extract, None, "phan_tram")], units).outcome
        == "needs_review"
    )


def test_rule_unit_conversion(items, units):
    extract = "thoi_han_bao_mat_sau_cham_dut"  # NB-05: < 3 năm
    assert (
        evaluate_item(items["NB-05"], [_value("NB-05", extract, 24, "thang")], units).outcome
        == "finding"
    )
    assert (
        evaluate_item(items["NB-05"], [_value("NB-05", extract, 36, "thang")], units).outcome
        == "ok"
    )

    # LD-17: kỳ trả lương > 1 tháng/lần
    def pay_period(value, unit):
        values = [_value("LD-17", "ky_tra_luong_thang", value, unit)]
        return evaluate_item(items["LD-17"], values, units).outcome

    assert pay_period(1, "tuan") == "ok"  # hằng tuần ≈ 0,23 tháng
    assert pay_period(0.5, "thang") == "ok"  # nửa tháng/lần
    assert pay_period(5, "tuan") == "finding"  # ≈ 1,17 tháng
    assert pay_period(2, "thang") == "finding"
    assert pay_period(4, "tuan") == "ok"  # 28 ngày, chưa tới 1 tháng
    # tuần → ngày là quy đổi chính xác (LD-28 tính bằng ngày làm việc nên vẫn cần xem xét)
    ld28_weeks = [_value("LD-28", "thoi_han_thanh_toan_khi_cham_dut_hdld", 1, "tuan")]
    assert evaluate_item(items["LD-28"], ld28_weeks, units).outcome == "needs_review"
    # LD-28: > 14 ngày làm việc; hợp đồng ghi ngày theo lịch → không quy đổi chắc chắn được
    ld28 = [_value("LD-28", "thoi_han_thanh_toan_khi_cham_dut_hdld", 30, "ngay")]
    assert evaluate_item(items["LD-28"], ld28, units).outcome == "needs_review"


def test_rule_threshold_by_group(items, units):
    extract = "thoi_gian_thu_viec"  # LD-12: ngưỡng theo vị trí

    def run(value, unit, group):
        return evaluate_item(
            items["LD-12"], [_value("LD-12", extract, value, unit, group)], units
        ).outcome

    assert run(90, "ngay", "cao_dang_tro_len") == "finding"  # > 60 ngày
    assert run(3, "thang", "cao_dang_tro_len") == "finding"  # ≈ 90 ngày, xa ngưỡng
    assert run(2, "thang", "cao_dang_tro_len") == "needs_review"  # ≈ 60 ngày, sát ngưỡng
    assert run(45, "ngay", "cao_dang_tro_len") == "ok"
    assert run(10, "ngay_lam_viec", "cong_viec_khac") == "finding"  # > 6 ngày làm việc
    assert run(90, "ngay", None) == "needs_review"  # không biết vị trí, kết luận tùy vị trí
    assert run(90, "ngay", "giam_doc") == "needs_review"  # nhóm lạ
    # không biết vị trí nhưng ngắn hơn mọi mức tối đa (3 ngày theo lịch ≤ 3 ngày làm việc < 6)
    assert run(3, "ngay", None) == "ok"
    # 200 ngày theo lịch: vượt 180/60/30, nhưng chưa chắc vượt 6 ngày làm việc → vẫn hỏi người
    assert run(200, "ngay", None) == "needs_review"
    # biết nhóm "công việc khác": ngày theo lịch chỉ là cận trên của ngày làm việc
    assert run(5, "ngay", "cong_viec_khac") == "ok"  # tối đa 5 ngày làm việc ≤ 6
    assert run(10, "ngay", "cong_viec_khac") == "needs_review"  # có thể chỉ 6 ngày làm việc
    # ngày làm việc chỉ là cận dưới của ngày theo lịch: 200 ngày làm việc ≥ 200 ngày > 180
    assert run(200, "ngay_lam_viec", "quan_ly_doanh_nghiep") == "finding"
    assert run(10, "ngay_lam_viec", "quan_ly_doanh_nghiep") == "needs_review"


def test_rule_explanations_name_groups_instead_of_codes(kb, items, units):
    """Câu giải thích cho người dùng dùng tên nhóm (taxonomy.rule_groups), không hiện mã."""
    from legal_agent.review.rules import readable

    groups = kb.taxonomy.rule_groups
    extract = "so_ngay_nghi_hang_nam_khi_du_12_thang"  # LD-24: 12 / 14 / 16 ngày tùy điều kiện
    value = _value("LD-24", extract, 12, "ngay_lam_viec")
    result = evaluate_item(items["LD-24"], [value], units, groups)
    assert result.outcome == "needs_review"
    assert result.explanation.startswith("Chưa xác định được điều kiện làm việc để chọn ngưỡng")
    assert "vi phạm nếu là “chưa thành niên, khuyết tật, hoặc nghề nặng nhọc" in result.explanation
    assert "đạt nếu là “điều kiện bình thường”" in result.explanation
    assert "_" not in result.explanation
    # Không truyền tên nhóm (vd công cụ đo cũ): vẫn chạy, giữ mã
    assert "dieu_kien_lam_viec" in evaluate_item(items["LD-24"], [value], units).explanation

    # Đề xuất lưu trước khi có tên nhóm: API đổi mã sang tên khi trả về; mã lạ, mã một từ giữ nguyên
    old = (
        "Chưa xác định được dieu_kien_lam_viec để chọn ngưỡng; kết luận tùy nhóm: vi phạm nếu là"
        " dac_biet_nang_nhoc_doc_hai; đạt nếu là binh_thuong, khong, ma_la"
    )
    assert readable(old, groups) == (
        "Chưa xác định được điều kiện làm việc để chọn ngưỡng; kết luận tùy nhóm: vi phạm nếu là"
        " “nghề đặc biệt nặng nhọc, độc hại, nguy hiểm”; đạt nếu là “điều kiện bình thường”,"
        " khong, ma_la"
    )
    # Ghi chú của LLM chép mã từ câu hỏi cũng được đổi
    noted = _value("LD-24", extract, 13, "ngay_lam_viec").model_copy(
        update={"note": "không rõ nhóm binh_thuong hay không"}
    )
    explained = evaluate_item(items["LD-24"], [noted], units, groups).explanation
    assert "nhóm “điều kiện bình thường” hay không" in explained

    # Ghi chú hết câu bằng dấu chấm: không thành ".)", cả câu mới lẫn câu đã lưu
    # (API đổi khi trả về)
    stopped = _value("LD-24", extract, 12, "ngay_lam_viec").model_copy(
        update={"note": "nếu nặng nhọc thì mức luật cao hơn (14 hoặc 16 ngày)."}
    )
    explained = evaluate_item(items["LD-24"], [stopped], units, groups).explanation
    assert "(nếu nặng nhọc thì mức luật cao hơn (14 hoặc 16 ngày)); kết luận tùy nhóm" in explained
    stored = "để chọn ngưỡng (Hợp đồng ghi 12 ngày.); kết luận tùy nhóm: x.; y"
    assert (
        readable(stored, groups) == "để chọn ngưỡng (Hợp đồng ghi 12 ngày); kết luận tùy nhóm: x; y"
    )
    assert readable("(bốc xếp, v.v.); (ghi ...)", groups) == "(bốc xếp, v.v.); (ghi ...)"
    assert readable("mức 5.31 triệu (vùng I)", {}) == "mức 5.31 triệu (vùng I)"
    # Không có ghi chú: không có ngoặc rỗng
    bare = _value("LD-24", extract, 12, "ngay_lam_viec").model_copy(update={"note": ""})
    assert "()" not in evaluate_item(items["LD-24"], [bare], units, groups).explanation


def test_rule_without_group_decides_when_every_group_agrees(items, units):
    extract = (
        "muc_luong_theo_thang"  # LD-16: lương tối thiểu vùng I–IV: 5,31 / 4,73 / 4,14 / 3,70 tr
    )

    def wage(amount):
        result = evaluate_item(
            items["LD-16"], [_value("LD-16", extract, amount, "vnd_thang")], units
        )
        return result.outcome, result.explanation

    assert wage(7_200_000)[0] == "ok"  # cao hơn cả mức vùng I
    outcome, why = wage(3_500_000)
    assert outcome == "finding" and "mọi vung_luong_toi_thieu" in why  # thấp hơn cả mức vùng IV
    outcome, why = wage(4_500_000)  # vùng III, IV thì đạt; vùng I, II thì không
    assert outcome == "needs_review"
    assert "vi phạm nếu là vung_I, vung_II" in why and "đạt nếu là vung_III, vung_IV" in why


def test_rule_complaint_period_depends_on_where_it_starts(items, units):
    # MB-04 (Điều 318.2 LTM): hàng không bảo hành 06 tháng kể từ ngày giao hàng; hàng có bảo
    # hành 03 tháng kể từ ngày HẾT bảo hành
    delivery = "thoi_han_khieu_nai_chat_luong_tu_ngay_giao_hang"
    warranty_end = "thoi_han_khieu_nai_chat_luong_tu_ngay_het_bao_hanh"

    def quality(extract, months, group=None):
        values = [_value("MB-04", extract, months, "thang", group)]
        return evaluate_item(items["MB-04"], values, units)

    # "03 tháng kể từ ngày giao hàng, kể cả hàng có bảo hành": luật cho tới (bảo hành + 03 tháng)
    assert quality(delivery, 3, "co").outcome == "finding"
    assert quality(delivery, 3).outcome == "finding"  # ngắn hơn luật dù có bảo hành hay không
    # dài hơn 03 tháng từ ngày giao: hàng có bảo hành thì còn tùy thời hạn bảo hành
    result = quality(delivery, 5, "co")
    assert result.outcome == "needs_review" and "HẾT bảo hành" in result.explanation
    assert quality(delivery, 5, "khong").outcome == "finding"
    assert quality(delivery, 5).outcome == "needs_review"
    assert quality(delivery, 6, "khong").outcome == "ok"
    assert quality(delivery, 12).outcome == "needs_review"
    assert quality(warranty_end, 3).outcome == "ok"
    assert quality(warranty_end, 1).outcome == "finding"


def test_rule_delivery_period_is_for_goods_without_warranty_when_both_starts_are_given(
    items, units
):
    # "06 tháng kể từ ngày giao hàng; với hàng có bảo hành, 03 tháng kể từ ngày hết bảo hành" —
    # đúng luật. LLM gắn mức 06 tháng vào nhóm "co" (vì hàng có bảo hành) hoặc để trống nhóm.
    delivery = "thoi_han_khieu_nai_chat_luong_tu_ngay_giao_hang"
    warranty_end = _value("MB-04", "thoi_han_khieu_nai_chat_luong_tu_ngay_het_bao_hanh", 3, "thang")

    def both(months, group):
        values = [_value("MB-04", delivery, months, "thang", group), warranty_end]
        return evaluate_item(items["MB-04"], values, units)

    assert both(6, "co").outcome == "ok"
    assert both(6, None).outcome == "ok"
    # hàng không bảo hành chỉ được 03 tháng (luật: 06 tháng)
    assert both(3, "co").outcome == "finding"
    # mốc riêng có nhắc tới nhưng không ra con số → không suy ra nhóm
    vague = _value("MB-04", warranty_end.extract, None, None)
    result = evaluate_item(
        items["MB-04"], [_value("MB-04", delivery, 6, "thang", "co"), vague], units
    )
    assert result.outcome == "needs_review"


def test_rule_several_values_for_one_quantity_take_the_worst(items, units):
    # "bảo hành 06 tháng, riêng máy điện tim 12 tháng" — NB-06: dưới 12 tháng
    six, twelve = (_value("NB-06", "thoi_han_bao_hanh", n, "thang") for n in (6, 12))
    for values in ([six, twelve], [twelve, six]):  # không phụ thuộc thứ tự LLM liệt kê
        result = evaluate_item(items["NB-06"], values, units)
        assert result.outcome == "finding" and "6 tháng" in result.explanation
    assert evaluate_item(items["NB-06"], [twelve, twelve], units).outcome == "ok"
    # mỗi giá trị xét nhóm riêng: 90 ngày chưa rõ vị trí (tùy vị trí), 30 ngày trung cấp (đạt)
    ld12 = [
        _value("LD-12", "thoi_gian_thu_viec", 90, "ngay"),
        _value("LD-12", "thoi_gian_thu_viec", 30, "ngay", "trung_cap_cnkt_nghiep_vu"),
    ]
    assert evaluate_item(items["LD-12"], ld12, units).outcome == "needs_review"


# --- Cả luồng với LLM giả --------------------------------------------------------------


def test_agent_end_to_end_with_fake_llm(kb, items, tmp_path):
    doc = next(d for d in load_contracts(REPO_ROOT / "data" / "contracts") if d.id == "HD-DV-03")
    render_docx(doc, path := tmp_path / "HD-DV-03.docx")
    contract = read_contract(path, x_tax_codes=X_TAX_CODES, x_name_pattern=r"(?<!\w)X(?!\w)")
    base = review_contract(contract, kb.taxonomy, kb.checklist.items, ClauseClassifier(kb.taxonomy))

    ch23 = next(e for e in doc.expected if e.item == "CH-23")
    llm = FakeLlm(
        {
            (ch23.article, "CH-23"): ItemAnswer(
                item="CH-23", reasoning="Chỉ Bên B được chấm dứt.", quote=ch23.quote, answer="co"
            ),
            # trích dẫn bịa → phải bị loại, không đến tay luật sư
            ("12", "CH-16"): ItemAnswer(
                item="CH-16", reasoning="…", quote="Bên A chịu phạt 50% giá trị", answer="co"
            ),
        }
    )
    agent = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal(), workers=2)
    review = agent.review(contract, base)

    found = {f.item: f for f in review.findings}
    assert found["CH-23"].article == ch23.article
    assert found["CH-23"].quote == ch23.quote
    assert found["CH-23"].severity == items["CH-23"].severity  # mức độ lấy từ checklist
    assert found["CH-23"].fix == items["CH-23"].fix
    assert found["CH-23"].method == "llm"
    assert found["CH-23"].risk_kind == items["CH-23"].risk_kind == "bat_loi"
    assert found["NB-08"].risk_kind == "noi_bo"  # rủi ro "thiếu" cũng mang loại rủi ro
    assert "NB-08" in found  # rủi ro "thiếu" vẫn còn
    assert "CH-16" not in found
    # trích dẫn bịa: hỏi lại một lần, vẫn bịa → bị loại cả hai lần, không đến tay luật sư
    assert [(r.item, r.article) for r in review.rejected] == [("CH-16", "12"), ("CH-16", "12")]
    assert review.rejected[1].reason.endswith("(sau khi hỏi lại)")
    assert review.retried == ["12: CH-16"]
    assert not review.errors

    # bối cảnh chung được cache; không gửi tên, mã số của các bên ra ngoài
    assert ("PartAnswers", 1) in llm.calls
    sent = "\n".join(llm.sent).lower()
    for party in contract.parties:
        assert party.name.lower() not in sent
        for key, value in party.details:
            if "mã số" in key.lower():
                assert value.lower() not in sent
    assert review.usage["calls"] == len(llm.calls)

    score = score_findings(review.findings, doc, kb.checklist.items)
    assert {"CH-23", "NB-08"} <= set(score.found)
    assert score.article_ok >= 1
    s = summarize_findings([score])
    assert s["found"] == len(score.found) and s["false"] == len(score.false)


def test_illegal_findings_come_first(kb):
    """Cảnh báo trái luật (việc 5.3) đứng trước mọi rủi ro khác, kể cả rủi ro mức cao."""
    from legal_agent.review.agent import Part
    from legal_agent.review.models import Finding

    def finding(item, article, severity, kind, outcome="finding"):
        return Finding(
            item=item,
            article=article,
            severity=severity,
            risk_kind=kind,
            outcome=outcome,
            explanation="",
        )

    parts = [Part(None, "Thông tin các bên", ""), Part("1", "Điều 1", ""), Part("2", "Điều 2", "")]
    agent = ContractAgent(FakeLlm({}), kb.taxonomy, kb.checklist.items, FakeLegal())
    ordered = agent.order(
        [
            finding("CH-23", "1", "cao", "bat_loi"),
            finding("CH-13", "2", "trung_binh", "trai_luat"),
            finding("LD-12", "1", "cao", "trai_luat", "needs_review"),  # chưa kết luận
        ],
        parts,
    )
    assert [f.item for f in ordered] == ["CH-13", "CH-23", "LD-12"]


def test_split_is_fixed_and_disjoint():
    contracts_dir = REPO_ROOT / "data" / "contracts"
    docs = load_contracts(contracts_dir)
    tune = select_split(contracts_dir, docs, "tune")
    holdout = select_split(contracts_dir, docs, "holdout")
    assert not {d.id for d in tune} & {d.id for d in holdout}
    assert len(tune) + len(holdout) == len(docs)
    assert all(d.kind == "test" for d in holdout)
    assert {d.contract_type for d in holdout} == {"mua_ban_hang_hoa", "dich_vu", "lao_dong"}
    assert any(d.condition == "dan_su" for d in holdout)


def test_signature_block_reaches_the_llm_with_signer_names_hidden():
    from legal_agent.contract_reader.models import ParsedContract, ParsedParty
    from legal_agent.llm.redact import signature_names
    from legal_agent.review.agent import SIGNATURE_HEADING, contract_parts

    signature = [
        "ĐẠI DIỆN BÊN A ĐẠI DIỆN BÊN B",
        "GIÁM ĐỐC HIỆU TRƯỞNG",
        "TRẦN VĂN BÌNH Lê Thị Hoa",
    ]
    assert signature_names(signature) == ["TRẦN VĂN BÌNH", "Lê Thị Hoa"]  # chức danh không phải tên
    # tên trùng với một họ không bị cắt mất
    assert signature_names(["Nguyễn Thị Mai", "Trần Thu Hà"]) == ["Nguyễn Thị Mai", "Trần Thu Hà"]

    contract = ParsedContract(
        source="t.pdf",
        source_format="pdf",
        parties=[ParsedParty(role="A", label="BÊN A:", name="CÔNG TY SỮA MỘT HAI BA")],
        signature=signature,
    )
    parties_part = contract_parts(contract)[0]
    assert parties_part.label is None and SIGNATURE_HEADING in parties_part.text

    redactor = Redactor(contract.parties, contract.signature)
    sent = redactor.redact(parties_part.text)
    assert "GIÁM ĐỐC HIỆU TRƯỞNG" in sent  # chức danh giữ nguyên để xét thẩm quyền ký
    assert "TRẦN VĂN BÌNH" not in sent and "Lê Thị Hoa" not in sent
    assert "[NGƯỜI_KÝ_1] [NGƯỜI_KÝ_2]" in sent
    assert redactor.restore(sent) == parties_part.text


def test_redactor_keeps_the_title_and_one_mark_per_person():
    party = ParsedParty(
        role="B",
        label="BÊN B:",
        name="CÔNG TY TNHH HOÀN MỸ",
        details=[
            ("Người đại diện", "Bà Nguyễn Thị Lan – Chức vụ: Giám đốc"),
            (
                "Văn bản ủy quyền (nếu người ký không phải người đại diện theo pháp luật)",
                "Không áp dụng – Bà Nguyễn Thị Lan là người đại diện theo pháp luật của Bên B",
            ),
            ("Địa chỉ", "Ông Lê Văn Tám, số 12 phố Hàng Bài, Hà Nội"),
        ],
    )
    redactor = Redactor([party], ["ĐẠI DIỆN BÊN B", "Nguyễn Thị Lan"])
    lines = [f"{k}: {v}" for k, v in party.details] + ["ĐẠI DIỆN BÊN B", "Nguyễn Thị Lan"]
    representative, authority, address, _, signer = redactor.redact("\n".join(lines)).split("\n")
    # chức vụ và thông tin ủy quyền tới được LLM; họ tên thì không
    assert representative == "Người đại diện: Bà [BÊN_B_1] – Chức vụ: Giám đốc"
    assert authority.endswith("Bà [BÊN_B_1] là người đại diện theo pháp luật của Bên B")
    assert signer == "[BÊN_B_1]"  # cùng người → cùng ký hiệu với dòng người đại diện
    # phần còn lại của giá trị (địa chỉ) vẫn được thay
    assert "Hàng Bài" not in address and "Lê Văn Tám" not in address


# --- Hỏi lại câu bị bỏ sót / trích dẫn sai / lần gọi lỗi ----------------------------------


class RetryLlm(FakeLlm):
    """Lần hỏi đầu: bỏ qua `skip`, trả lời theo `first`, hoặc lỗi ở `fail_part`; lần hỏi lại
    (có khối "# HỎI LẠI"): trả lời theo `second`."""

    def __init__(self, first, second, skip=(), fail_part=None):
        super().__init__(first)
        self._second, self._skip, self._fail_part = second, set(skip), fail_part
        self.retry_bodies: list[str] = []

    def parse(self, *, system, blocks, schema, cached_blocks=0):
        body = blocks[-1]
        retry = "# HỎI LẠI" in body
        if retry:
            self.retry_bodies.append(body)
            self._answers = self._second
        elif self._fail_part and f"# PHẦN CẦN RÀ SOÁT: Điều {self._fail_part}" + chr(10) in body:
            self.calls.append((schema.__name__, cached_blocks))
            raise LlmError("mất kết nối")
        result = super().parse(
            system=system, blocks=blocks, schema=schema, cached_blocks=cached_blocks
        )
        if not retry and isinstance(result, PartAnswers):
            result.answers = [a for a in result.answers if a.item not in self._skip]
        if retry:
            self._answers = {}
        return result


@pytest.fixture(scope="module")
def hd_dv_03(kb, tmp_path_factory):
    doc = next(d for d in load_contracts(REPO_ROOT / "data" / "contracts") if d.id == "HD-DV-03")
    render_docx(doc, path := tmp_path_factory.mktemp("hd") / "HD-DV-03.docx")
    contract = read_contract(path, x_tax_codes=X_TAX_CODES, x_name_pattern=r"(?<!\w)X(?!\w)")
    base = review_contract(contract, kb.taxonomy, kb.checklist.items, ClauseClassifier(kb.taxonomy))
    ch23 = next(e for e in doc.expected if e.item == "CH-23")
    return contract, base, ch23


def _ch23(quote):
    return ItemAnswer(item="CH-23", reasoning="Chỉ Bên B được chấm dứt.", quote=quote, answer="co")


def test_unanswered_question_is_asked_again(kb, hd_dv_03):
    contract, base, ch23 = hd_dv_03
    llm = RetryLlm({}, {(ch23.article, "CH-23"): _ch23(ch23.quote)}, skip={"CH-23"})
    review = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal()).review(contract, base)
    assert "CH-23" in {f.item for f in review.findings}
    assert review.retried == [f"{ch23.article}: CH-23"]
    assert not review.errors
    (body,) = llm.retry_bodies
    assert "## CH-23 · ĐÁNH GIÁ" in body and "chưa trả lời" in body  # chỉ hỏi lại đúng câu đó
    assert body.count(" · ĐÁNH GIÁ") + body.count(" · TRÍCH") == 1


def test_wrong_quote_is_asked_again_and_the_reminder_is_redacted(kb, hd_dv_03):
    contract, base, ch23 = hd_dv_03
    partner = next(p for p in contract.parties if not p.is_x)
    wrong = f"{partner.name} được đơn phương chấm dứt bất cứ lúc nào"  # không có trong Điều này
    llm = RetryLlm(
        {(ch23.article, "CH-23"): _ch23(wrong)}, {(ch23.article, "CH-23"): _ch23(ch23.quote)}
    )
    review = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal()).review(contract, base)
    assert {f.item: f.quote for f in review.findings}["CH-23"] == ch23.quote
    assert [r.item for r in review.rejected] == ["CH-23"]  # chỉ lần đầu bị loại
    (body,) = llm.retry_bodies
    assert "không có nguyên văn" in body and "bất cứ lúc nào" in body
    assert partner.name.lower() not in body.lower()  # lời nhắc cũng được ẩn danh


def test_failed_call_is_asked_again(kb, hd_dv_03):
    contract, base, ch23 = hd_dv_03
    llm = RetryLlm({}, {(ch23.article, "CH-23"): _ch23(ch23.quote)}, fail_part=ch23.article)
    review = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal()).review(contract, base)
    assert "CH-23" in {f.item for f in review.findings}
    assert f"{ch23.article}: CH-23" in review.retried
    assert not review.errors


# --- Item `rule`: nhóm phải có chứng minh, tên đại lượng phải đúng, lưu mọi lần so ---------


class ValuesLlm(FakeLlm):
    """Giá trị cho item `rule` theo kịch bản: `first` ở lần hỏi đầu, `second` ở lần hỏi lại."""

    def __init__(self, first, second=None):
        super().__init__({}, values=first)
        self._second = second or {}
        self.retry_bodies: list[str] = []

    def parse(self, *, system, blocks, schema, cached_blocks=0):
        if "# HỎI LẠI" in blocks[-1]:
            self.retry_bodies.append(blocks[-1])
            self._values = self._second
        return super().parse(
            system=system, blocks=blocks, schema=schema, cached_blocks=cached_blocks
        )


@pytest.fixture(scope="module")
def hd_ld_02(kb, tmp_path_factory):
    """Kỹ sư phần mềm (Điều 1: yêu cầu tốt nghiệp đại học), thử việc 90 ngày (Điều 2)."""
    doc = next(d for d in load_contracts(REPO_ROOT / "data" / "contracts") if d.id == "HD-LD-02")
    render_docx(doc, path := tmp_path_factory.mktemp("hd") / "HD-LD-02.docx")
    contract = read_contract(path, x_tax_codes=X_TAX_CODES, x_name_pattern=r"(?<!\w)X(?!\w)")
    base = review_contract(contract, kb.taxonomy, kb.checklist.items, ClauseClassifier(kb.taxonomy))
    return contract, base


_PROBATION = "Thời gian thử việc: 90 ngày"
_DEGREE = "Yêu cầu trình độ: tốt nghiệp đại học chuyên ngành công nghệ thông tin hoặc tương đương"


def _probation(group, group_quote, extract="thoi_gian_thu_viec"):
    return _value("LD-12", extract, 90, "ngay", group, quote=_PROBATION, group_quote=group_quote)


@pytest.mark.parametrize(
    ("group", "group_quote", "outcome"),
    [
        # nhóm có câu chứng minh ở Điều khác (Điều 1) → so với ngưỡng 60 ngày của nhóm đó
        ("cao_dang_tro_len", _DEGREE, "finding"),
        # nhóm đoán, câu "chứng minh" không có trong hợp đồng → coi như chưa rõ nhóm; 90 ngày
        # vượt mức của một số nhóm, không vượt mức của nhóm quản lý → cần xem xét, không phải đạt
        ("quan_ly_doanh_nghiep", "Bên B giữ chức danh quản lý doanh nghiệp", "needs_review"),
        ("quan_ly_doanh_nghiep", "", "needs_review"),
    ],
)
def test_rule_group_counts_only_with_a_verbatim_proof(kb, hd_ld_02, group, group_quote, outcome):
    contract, base = hd_ld_02
    llm = ValuesLlm({("2", "LD-12"): [_probation(group, group_quote)]})
    review = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal()).review(contract, base)
    (ld12,) = [f for f in review.findings if f.item == "LD-12"]
    assert (ld12.article, ld12.outcome, ld12.quote) == ("2", outcome, _PROBATION)
    if outcome == "needs_review":
        # luật sư thấy vì sao chưa kết luận, bằng tên nhóm
        label = kb.taxonomy.rule_groups["nhom_vi_tri"].values[group]
        assert f"bỏ nhóm “{label}”" in ld12.explanation
    # mỗi dòng đại lượng của LD-12 đều đủ danh sách nhóm (hai đơn vị: ngày, ngày làm việc)
    groups = "quan_ly_doanh_nghiep, cao_dang_tro_len, trung_cap_cnkt_nghiep_vu, cong_viec_khac"
    assert "\n".join(llm.sent).count(f"group `nhom_vi_tri`: một trong {groups}") == 2
    # mọi lần so ngưỡng đều được lưu, kể cả item đạt (hợp đồng không nói tới)
    checks = {(c.item, c.article): c for c in review.rule_checks}
    assert checks[("LD-12", "2")].outcome == outcome
    assert checks[("LD-12", "2")].values[0].group_quote == group_quote
    assert checks[("LD-22", "3")].outcome == "ok"
    assert not review.retried and not review.errors


def test_wrong_quantity_name_is_asked_again(kb, hd_ld_02):
    contract, base = hd_ld_02
    llm = ValuesLlm(
        {("2", "LD-12"): [_probation(None, "", extract="thoi_gian_thu_viec_toi_da")]},
        {("2", "LD-12"): [_probation("cao_dang_tro_len", _DEGREE)]},
    )
    review = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal()).review(contract, base)
    assert {f.item: f.outcome for f in review.findings}["LD-12"] == "finding"
    assert review.retried == ["2: LD-12"] and not review.errors
    (body,) = llm.retry_bodies
    assert "thoi_gian_thu_viec_toi_da" in body and "Chép đúng một trong: thoi_gian_thu_viec" in body
    first, second = [c for c in review.rule_checks if c.item == "LD-12"]
    assert (first.outcome, first.retried) == (None, True)
    assert (second.outcome, second.retried) == ("finding", False)


def test_wrong_quantity_name_twice_is_an_error_not_a_pass(kb, hd_ld_02):
    contract, base = hd_ld_02
    wrong = {("2", "LD-12"): [_probation(None, "", extract="thoi_gian_thu_viec_toi_da")]}
    llm = ValuesLlm(wrong, wrong)
    review = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal()).review(contract, base)
    assert "LD-12" not in {f.item for f in review.findings}
    assert review.errors == [
        "2: LD-12 có đại lượng không có trong câu hỏi: thoi_gian_thu_viec_toi_da (sau khi hỏi lại)"
    ]


# --- Đồ thị LangGraph ------------------------------------------------------------------


def _nodes(app, state):
    """Tên các nút đã chạy, theo thứ tự."""
    return [name for update in app.stream(state, stream_mode="updates") for name in update]


def test_graph_runs_from_a_file_with_the_same_result_as_review(kb, hd_dv_03, tmp_path):
    from legal_agent.review.graph import build_review_graph, make_planner

    contract, base, ch23 = hd_dv_03
    doc = next(d for d in load_contracts(REPO_ROOT / "data" / "contracts") if d.id == "HD-DV-03")
    render_docx(doc, path := tmp_path / "HD-DV-03.docx")

    def answers():
        return {(ch23.article, "CH-23"): _ch23(ch23.quote)}

    direct = ContractAgent(FakeLlm(answers()), kb.taxonomy, kb.checklist.items, FakeLegal())
    expected = direct.review(contract, base)

    agent = ContractAgent(FakeLlm(answers()), kb.taxonomy, kb.checklist.items, FakeLegal())
    app = build_review_graph(
        agent,
        planner=make_planner(kb.taxonomy, kb.checklist.items, ClauseClassifier(kb.taxonomy)),
        reader=lambda p: read_contract(
            p, x_tax_codes=X_TAX_CODES, x_name_pattern=r"(?<!\w)X(?!\w)"
        ),
    )
    state = app.invoke({"source": path})
    assert state["base"].profile == base.profile  # bước plan chạy trong đồ thị
    result = state["result"]
    assert [(f.item, f.article, f.outcome) for f in result.findings] == [
        (f.item, f.article, f.outcome) for f in expected.findings
    ]
    assert result.errors == expected.errors and result.retried == expected.retried


def test_graph_asks_again_only_when_needed(kb, hd_dv_03):
    from legal_agent.review.graph import build_review_graph

    contract, base, ch23 = hd_dv_03
    common = ["prepare", "digest", "assign", "ask", "verify"]

    quiet = ContractAgent(FakeLlm({}), kb.taxonomy, kb.checklist.items, FakeLegal())
    app = build_review_graph(quiet)
    assert _nodes(app, {"contract": contract, "base": base}) == [
        *common,
        "explore",
        "propose",
        "finalize",
    ]

    skipping = RetryLlm({}, {(ch23.article, "CH-23"): _ch23(ch23.quote)}, skip={"CH-23"})
    agent = ContractAgent(skipping, kb.taxonomy, kb.checklist.items, FakeLegal())
    app = build_review_graph(agent)
    assert _nodes(app, {"contract": contract, "base": base}) == [
        *common,
        "ask_again",
        "verify_again",
        "explore",
        "propose",
        "finalize",
    ]


def test_graph_without_reader_or_planner_needs_contract_and_plan(kb, hd_dv_03):
    from legal_agent.review.graph import build_review_graph

    contract, _, _ = hd_dv_03
    app = build_review_graph(
        ContractAgent(FakeLlm({}), kb.taxonomy, kb.checklist.items, FakeLegal())
    )
    with pytest.raises(ValueError, match="bước plan"):
        app.invoke({"contract": contract})


# --- Đề xuất sửa riêng cho hợp đồng (nút propose) ------------------------------------------

CH23_CLAUSE = (
    "17.3. Ngoài trường hợp tại khoản 17.2, Bên B có quyền đơn phương chấm dứt Hợp đồng vào bất "
    "kỳ thời điểm nào mà không cần nêu lý do, bằng thông báo bằng văn bản cho Bên A trước 15 ngày."
)


def _review_with_fixes(kb, hd_dv_03, fixes, answer="co", preferred=None, notes=None, x_style=None):
    contract, base, ch23 = hd_dv_03
    first = {
        (ch23.article, "CH-23"): ItemAnswer(
            item="CH-23", reasoning="Chỉ Bên B được chấm dứt.", quote=ch23.quote, answer=answer
        )
    }
    llm = FakeLlm(first, fixes)
    templates = [
        d for d in load_contracts(REPO_ROOT / "data" / "contracts") if d.kind == "template"
    ]
    files = FileTemplateClauses(template_clauses_from_docs(templates))
    agent = ContractAgent(
        llm,
        kb.taxonomy,
        kb.checklist.items,
        FakeLegal(),
        template_clauses=files if preferred is None else WithPreferred(files, preferred),
        item_notes=notes,
        x_style=x_style,
    )
    return llm, agent.review(contract, base)


def _thay(after, before=CH23_CLAUSE):
    return ProposedFix(
        item="CH-23", kind="thay", before=before, after=after, note="Cân bằng quyền."
    )


def test_proposal_is_kept_when_the_clause_is_verbatim_and_numbers_are_known(kb, hd_dv_03):
    after = CH23_CLAUSE.replace("Bên B có quyền", "mỗi Bên có quyền").replace(
        "cho Bên A", "cho Bên kia"
    )
    llm, review = _review_with_fixes(kb, hd_dv_03, [_thay(after)])
    ch23 = next(f for f in review.findings if f.item == "CH-23")
    assert ch23.proposal is not None and ch23.proposal.kind == "thay"
    assert ch23.proposal.before == CH23_CLAUSE and ch23.proposal.after == after
    assert ch23.fix  # hướng sửa chung của checklist vẫn còn
    assert "CH-23" not in {r.item for r in review.proposals_rejected}


@pytest.mark.parametrize(
    ("fix", "reason"),
    [
        # 60 ngày không có trong hợp đồng, mẫu của X hay hướng sửa → bịa
        (_thay(CH23_CLAUSE.replace("15 ngày", "60 ngày")), "con số không rõ nguồn: 60"),
        # câu "trước" không có trong hợp đồng → web không tô / thay đúng chỗ được
        (
            _thay("Mỗi Bên có quyền chấm dứt.", before="Bên B được chấm dứt bất cứ lúc nào."),
            "không đúng nguyên văn",
        ),
        (_thay(CH23_CLAUSE), "không thay đổi gì"),
        # hợp đồng gọi hai bên là Bên A / Bên B, không có "Bên cho thuê" (việc 6.3)
        (
            _thay(CH23_CLAUSE.replace("Bên B có quyền", "Bên cho thuê có quyền")),
            "gọi các bên bằng tên hợp đồng không dùng: Bên cho thuê",
        ),
    ],
)
def test_proposal_breaking_a_rule_falls_back_to_the_checklist_fix(kb, hd_dv_03, fix, reason):
    _, review = _review_with_fixes(kb, hd_dv_03, [fix])
    ch23 = next(f for f in review.findings if f.item == "CH-23")
    assert ch23.proposal is None and ch23.fix
    (rejected,) = [r for r in review.proposals_rejected if r.item == "CH-23"]
    assert reason in rejected.reason


def test_no_proposal_for_needs_review_and_party_names_stay_hidden(kb, hd_dv_03):
    contract, _, _ = hd_dv_03
    llm, review = _review_with_fixes(kb, hd_dv_03, [_thay(CH23_CLAUSE)], answer="can_xem_xet")
    assert next(f for f in review.findings if f.item == "CH-23").proposal is None
    proposal_calls = [b for b in llm.sent if "RỦI RO CẦN ĐỀ XUẤT SỬA" in b]
    assert not any("## CH-23 · " in b for b in proposal_calls)  # cần xem xét → không viết lại câu
    sent = "\n".join(llm.sent).lower()
    for party in contract.parties:
        assert party.name.lower() not in sent


def test_missing_clause_gets_an_insert_proposal_built_from_x_template(kb, hd_dv_03):
    clause = (
        "Điều 18. Tuân thủ và chống hối lộ\n18.1. Mỗi Bên cam kết không đưa, nhận, môi giới hối lộ "
        "dưới bất kỳ hình thức nào liên quan đến Hợp đồng."
    )
    insert = ProposedFix(item="NB-08", kind="chen", before="", after=clause, note="Theo mẫu của X.")
    llm, review = _review_with_fixes(kb, hd_dv_03, [insert])
    nb08 = next(f for f in review.findings if f.item == "NB-08")
    assert nb08.method == "missing"
    assert nb08.proposal is not None and nb08.proposal.kind == "chen"
    assert nb08.proposal.before is None and nb08.proposal.after == clause
    (body,) = [b for b in llm.sent if "ĐIỀU KHOẢN CÒN THIẾU" in b]
    assert "Điều khoản mẫu của X" in body and "chống hối lộ" in body.lower()


# --- Quy ước văn phong (việc 6.3) -----------------------------------------------------------


def test_proposal_questions_carry_the_conventions_read_from_the_contract(kb, hd_dv_03):
    llm, _ = _review_with_fixes(kb, hd_dv_03, [_thay(_AFTER_45)])
    bodies = [b for b in llm.sent if "RỦI RO CẦN ĐỀ XUẤT SỬA" in b or "ĐIỀU KHOẢN CÒN THIẾU" in b]
    assert bodies
    for body in bodies:
        assert body.startswith(CONVENTIONS_HEADING)
        assert 'X là "Bên A", bên kia là "Bên B"' in body
        assert '"9.1.", "9.2."' in body  # HD-DV-03 đánh số "17.3."
    # lời dặn: viết theo quy ước của hợp đồng, chèn thì mỗi khoản một dòng
    system = next(s for s in llm.sent if s.startswith(_PROPOSE_SYSTEM[:60]))
    assert "QUY ƯỚC CỦA HỢP ĐỒNG NÀY" in system and "mỗi khoản một dòng" in system


def test_x_template_is_renamed_to_the_parties_of_the_contract(kb, hd_dv_03):
    """Mẫu của X đặt X là Bên A; hợp đồng đặt X là Bên B → "Bên A" của mẫu thành "Bên B"."""
    contract, base, ch23 = hd_dv_03
    swapped = (contract.with_x_party("B"), base, ch23)
    clause = dataclasses.replace(
        _preferred(), body="Bên A có quyền chấm dứt Hợp đồng khi Bên B vi phạm, báo trước 45 ngày."
    )
    llm, _ = _review_with_fixes(kb, swapped, [_thay(_AFTER_45)], preferred=[clause])
    (body,) = [b for b in llm.sent if "## CH-23 · " in b and "RỦI RO CẦN ĐỀ XUẤT SỬA" in b]
    assert 'X là "Bên B", bên kia là "Bên A"' in body
    assert "Bên B có quyền chấm dứt Hợp đồng khi Bên A vi phạm, báo trước 45 ngày." in body
    assert "Bên A có quyền chấm dứt Hợp đồng khi Bên B vi phạm" not in body
    assert '(đã đổi cách gọi các bên theo hợp đồng này: X là "Bên B")' in body
    assert "trong mẫu, X là Bên A" not in body


def test_insert_written_on_one_line_is_laid_out_one_clause_per_line(kb, hd_dv_03):
    clause = (
        "Điều 18. Tuân thủ và chống hối lộ 18.1. Mỗi Bên cam kết không đưa, nhận hối lộ liên quan "
        "đến Hợp đồng. 18.2. Bên B thông báo ngay cho Bên A về xung đột lợi ích theo khoản 18.1."
    )
    insert = ProposedFix(item="NB-08", kind="chen", before="", after=clause, note="Theo mẫu của X.")
    _, review = _review_with_fixes(kb, hd_dv_03, [insert], x_style=kb.style)
    proposal = next(f for f in review.findings if f.item == "NB-08").proposal
    assert proposal is not None
    assert proposal.after.split("\n") == [
        "Điều 18. Tuân thủ và chống hối lộ",
        "18.1. Mỗi Bên cam kết không đưa, nhận hối lộ liên quan đến Hợp đồng.",
        "18.2. Bên B thông báo ngay cho Bên A về xung đột lợi ích theo khoản 18.1.",
    ]


def test_x_style_changes_the_fingerprint(kb):
    def fingerprint(x_style):
        agent = ContractAgent(
            FakeLlm({}), kb.taxonomy, kb.checklist.items, FakeLegal(), x_style=x_style
        )
        return agent.fingerprint

    other = kb.style.model_copy(update={"numbering": "khoan"})
    assert len({fingerprint(None), fingerprint(kb.style), fingerprint(other)}) == 3


@pytest.mark.parametrize(
    ("text", "numbers"),
    [
        # số thứ tự không phải dữ kiện
        ("Điều 20A. Tuân thủ 20A.1. Mỗi Bên cam kết. 20A.2. Bên B thông báo.", set()),
        ("theo khoản 17.2 và Điều 9A", set()),
        # dữ kiện vẫn bị bắt, kể cả cuối câu
        ("báo trước 60.", {"60"}),
        ("tối đa 738.000.000 VNĐ, phạt 0,5% mỗi ngày", {"738000000", "0.5"}),
        ("phạt 5%", {"5"}),  # khác 0,5%
        ("ngưỡng 8, lương 1,260,000,000 đồng", {"8", "1260000000"}),
        ("17.3. Bên B báo trước 15 ngày.", {"15"}),
    ],
)
def test_numbers_ignore_article_and_clause_numbering(text, numbers):
    from legal_agent.review.agent import _numbers

    assert _numbers(text) == numbers


def test_clause_number_is_not_doubled_when_before_lacks_it(kb, hd_dv_03):
    before = CH23_CLAUSE.removeprefix("17.3. ")
    after = "17.3. " + before.replace("Bên B có quyền", "mỗi Bên có quyền")
    _, review = _review_with_fixes(kb, hd_dv_03, [_thay(after, before=before)])
    proposal = next(f for f in review.findings if f.item == "CH-23").proposal
    assert proposal is not None and not proposal.after.startswith("17.3.")


# --- Điều khoản ưa dùng trưởng phòng đã duyệt (việc 6.1) -----------------------------------

PREFERRED_BODY = (
    "Mỗi Bên có quyền đơn phương chấm dứt Hợp đồng khi Bên kia vi phạm nghiêm trọng nghĩa vụ và "
    "không khắc phục trong 45 ngày kể từ ngày nhận thông báo bằng văn bản."
)


def _preferred(contract_type="dich_vu", clause_type="cham_dut"):
    return TemplateClause(
        template_id="KHO",
        contract_type=contract_type,
        x_party="A",
        article="",
        title="Chấm dứt khi vi phạm không khắc phục",
        clause_types=(clause_type,),
        body=PREFERRED_BODY,
        order=7,
        preferred=True,
    )


_AFTER_45 = CH23_CLAUSE.replace("15 ngày", "45 ngày")


def test_approved_clause_is_offered_first_and_its_numbers_count_as_a_source(kb, hd_dv_03):
    llm, review = _review_with_fixes(kb, hd_dv_03, [_thay(_AFTER_45)], preferred=[_preferred()])
    (body,) = [b for b in llm.sent if "## CH-23 · " in b and "RỦI RO CẦN ĐỀ XUẤT SỬA" in b]
    label = (
        "Điều khoản ưa dùng của X, trưởng phòng đã duyệt (đã đổi cách gọi các bên theo hợp đồng "
        'này: X là "Bên A"):'
    )
    assert f"{label}\nChấm dứt khi vi phạm không khắc phục\n{PREFERRED_BODY}" in body
    assert body.index(label) < body.index("Điều khoản mẫu của X")  # kho trước, mẫu sau
    proposal = next(f for f in review.findings if f.item == "CH-23").proposal
    assert proposal is not None and proposal.after == _AFTER_45  # 45 ngày lấy từ kho
    # lời dặn: viết theo câu chữ đã duyệt
    assert any(
        s.startswith(_PROPOSE_SYSTEM[:60]) and "5. Điều khoản ưa dùng" in s for s in llm.sent
    )


@pytest.mark.parametrize(
    "preferred",
    [
        [],  # chưa có gì trong kho
        [_preferred(contract_type="lao_dong")],  # điều khoản của loại hợp đồng khác
        [_preferred(clause_type="phat_vi_pham")],  # loại điều khoản khác
    ],
)
def test_clause_not_matching_the_contract_is_not_offered(kb, hd_dv_03, preferred):
    llm, review = _review_with_fixes(kb, hd_dv_03, [_thay(_AFTER_45)], preferred=preferred)
    assert not any(PREFERRED_BODY in b for b in llm.sent)
    assert next(f for f in review.findings if f.item == "CH-23").proposal is None
    (rejected,) = [r for r in review.proposals_rejected if r.item == "CH-23"]
    assert "con số không rõ nguồn: 45" in rejected.reason


# --- Ghi chú áp dụng của trưởng phòng (việc 6.2) -------------------------------------------

_NOTE = "X đã nhiều lần nhận thời hạn báo trước 45  ngày cho Bên B;\n chỉ đề xuất sửa khi ngắn hơn."


def test_item_note_goes_with_the_question_of_that_item_only(kb, hd_dv_03):
    llm, review = _review_with_fixes(kb, hd_dv_03, [_thay(_AFTER_45)], notes={"CH-23": _NOTE})
    line = f"{NOTE_LABEL}: {' '.join(_NOTE.split())}"
    (question,) = [b for b in llm.sent if "## CH-23 · ĐÁNH GIÁ" in b]
    item_part = question[question.index("## CH-23 · ĐÁNH GIÁ") :].split("\n## ")[0]
    assert line in item_part  # một dòng, ngay trong phần của CH-23
    assert sum(b.count(NOTE_LABEL) for b in llm.sent if "ĐÁNH GIÁ" in b or "TRÍCH" in b) == 1
    # bước đề xuất sửa cũng đọc ghi chú; 45 ngày trong ghi chú là con số có nguồn
    (body,) = [b for b in llm.sent if "## CH-23 · " in b and "RỦI RO CẦN ĐỀ XUẤT SỬA" in b]
    assert line in body and body.index("Hướng sửa của X") < body.index(NOTE_LABEL)
    proposal = next(f for f in review.findings if f.item == "CH-23").proposal
    assert proposal is not None and proposal.after == _AFTER_45
    # lời dặn: theo ghi chú, miễn vẫn đúng luật
    assert any(s.startswith(_PROPOSE_SYSTEM[:60]) and "6. Ghi chú áp dụng" in s for s in llm.sent)


def test_without_a_note_the_numbers_of_the_note_are_not_a_source(kb, hd_dv_03):
    llm, review = _review_with_fixes(kb, hd_dv_03, [_thay(_AFTER_45)])
    assert not any(NOTE_LABEL in b for b in llm.sent)
    assert next(f for f in review.findings if f.item == "CH-23").proposal is None


def test_item_notes_change_the_fingerprint(kb):
    def fingerprint(notes):
        agent = ContractAgent(
            FakeLlm({}), kb.taxonomy, kb.checklist.items, FakeLegal(), item_notes=notes
        )
        return agent.fingerprint

    none = fingerprint(None)
    assert fingerprint({}) == none
    first = fingerprint({"CH-23": "Ghi chú một."})
    assert first != none
    assert fingerprint({"CH-23": " Ghi chú   một. "}) == first  # khoảng trắng không tính
    assert fingerprint({"CH-23": "Ghi chú hai."}) != first
    assert fingerprint({"CH-13": "Ghi chú một."}) != first
