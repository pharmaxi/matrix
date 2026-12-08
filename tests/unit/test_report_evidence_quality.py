"""Synthetic report quality regressions; no provider or source requests."""
import pytest

import llm_integration as llm


@pytest.mark.parametrize("fda,ema", [
    ({"Cmax": "12 ng/mL"}, [{"pk_parsed": {"Cmax": "12 ng/mL"}, "pdf_parsed": True}]),
    ({"Cmax": "12 ng/mL"}, [{"pk_parsed": {"Cmax": "18 ng/mL"}, "pdf_parsed": True}]),
    ({"Cmax": "12 ng/mL"}, []),
    ({}, [{"pk_parsed": {"Cmax": "12 ng/mL"}, "pdf_parsed": True}]),
    ({}, [{"pk_parsed": {"Cmax": "12 ng/mL"}, "pdf_parsed": False}]),
])
def test_pk_extraction_does_not_assign_scientific_confidence(fda, ema):
    table = llm._build_pk_table(fda, ema)
    assert "12 ng/mL" in table
    assert "证据复核状态" in table
    assert "待核对原文" in table
    assert "专业支持性复核未记录" in table
    assert "高（一致）" not in table
    assert "高（官方说明书）" not in table
    assert "高（PDF解析）" not in table
    assert "中（" not in table


@pytest.mark.parametrize("raw,expected", [
    ({}, "not_searched"),
    ({"fda": {"status": "partial"}}, "partial"),
    ({"fda": {"status": "unknown"}}, "unknown"),
    ({"fda": {"status": "success", "coverage": {"truncated": True}}}, "partial"),
    ({"fda": {"status": "success", "coverage": {"search_complete": False}}}, "partial"),
    ({"fda": {"status": "success", "coverage": {"retrieved": 1, "total_hits": 20}}}, "partial"),
])
def test_missing_unknown_and_partial_sources_cannot_claim_all_success(raw, expected):
    report = llm._build_template_report("SYNTHETIC", raw, {})
    assert "所有数据源查询成功" not in report
    assert "上述已列来源均返回 success" not in report
    assert f"| FDA openFDA | {expected} |" in report
    assert "| PMDA | not_searched |" in report


def test_all_explicit_success_still_preserves_review_boundary():
    keys = ("fda_drugs", "fda_guidance", "fda_review", "ema", "cde_reflisted",
            "cde_pub", "pmda", "pubmed", "ich_m13a")
    report = llm._build_template_report("SYNTHETIC", {key: {"status": "success"} for key in keys}, {})
    assert "上述已列来源均返回 success" in report
    assert "检索完整性、内容支持及现行适用性仍须核对" in report
    assert "所有数据源查询成功" not in report


def test_ema_partial_coverage_is_visible_in_regulatory_table():
    raw = {"ema": {"status": "success", "coverage": {"truncated": True},
                   "products": [{"title": "Synthetic", "pdf_parsed": False}]}}
    report = llm._build_template_report("SYNTHETIC", raw, {})
    assert "部分获取（产品/分页覆盖未完成）" in report
    assert "| EMA | partial |" in report
    coverage = llm._search_coverage_markdown(raw)
    assert "| ema | 部分获取 |" in coverage
    restricted = llm._build_template_report(
        "SYNTHETIC",
        {"ema": {"status": "success", "coverage": {"truncated": True}, "products": [{"title": "Synthetic", "pdf_parsed": True}]}},
        {},
    )
    assert "PDF资料原件与候选清单（受限模式）" in restricted


@pytest.mark.parametrize("drug", [
    "SYNTHETIC unidentified formulation", "SYNTHETIC modified release capsule",
    "SYNTHETIC highly variable drug", "SYNTHETIC narrow therapeutic index drug",
])
@pytest.mark.parametrize("builder", [llm._build_template_report, llm._build_combination_template_report])
def test_unknown_or_special_product_is_not_given_automatic_BE_limits(drug, builder):
    report = builder(drug, {}, {})
    assert "80.00%-125.00%仅列作常规平均BE的候选参考范围" in report
    assert "品种/地区适用性核实" in report
    assert "不由本模板自动判定" in report
    assert "90% 置信区间应在" not in report


@pytest.mark.parametrize("value", [True, False])
@pytest.mark.parametrize("builder", [llm._build_template_report, llm._build_combination_template_report])
def test_legacy_ICH_eligibility_flag_does_not_become_product_decision(value, builder):
    raw = {"ich_m13a": {"status": "success", "is_low_risk": value,
                         "bcs_class": "synthetic class", "confidence": "synthetic high"}}
    report = builder("SYNTHETIC", raw, {})
    assert f"保留来源is_low_risk字段：{value}" in report
    assert "品种适用性与豁免资格待核实" in report
    assert "可能适用BCS I类豁免" not in report
    assert "需完整BE研究" not in report


@pytest.mark.parametrize("drug,is_er", [
    ("SYNTHETIC unidentified formulation", False),
    ("SYNTHETIC extended release capsule", False),
    ("SYNTHETIC缓释胶囊", True),
])
def test_combination_name_hint_cannot_invent_release_PK_profile(drug, is_er):
    prompt = llm._build_combination_prompt(drug, {}, {})
    report = llm._build_combination_template_report(drug, {}, {})
    for text in (prompt, report):
        assert "延长2-4倍" not in text
        assert "本品为常规释放剂型" not in text
        assert "Cmax降低" not in text
    if is_er:
        assert "释放特征仍须核对产品原文" in prompt
        assert "释放特征、tmax/Cmax变化与采血设计须按本品原文" in report
    else:
        assert "释放特征待核实" in prompt
        assert "释放特征待核实" in report


@pytest.mark.parametrize("builder", [llm._build_prompt, llm._build_combination_prompt])
def test_model_prompt_requires_BE_applicability_and_sample_size_inputs(builder):
    prompt = builder("SYNTHETIC", {}, {})
    assert "候选参考范围，不能默认用于本品" in prompt
    assert "CVw来源/类型" in prompt
    assert "关键输入缺失时列待补证据或明确假设的情景" in prompt


@pytest.mark.parametrize("raw,label", [
    ({"status": "error", "products": []}, "查询失败"),
    ({"status": "partial", "products": []}, "部分获取"),
    ({"status": "unknown", "products": []}, "状态未确认（unknown）"),
    ({}, "未提供执行记录"),
    ({"status": "success", "coverage": {"truncated": True}, "products": []}, "部分获取"),
])
def test_ema_specialist_and_inline_sections_preserve_retrieval_failure(raw, label):
    report = llm._build_ema_single_source_report("SYNTHETIC", raw)
    section = llm._build_ema_section(raw)
    for text in (report, section):
        assert label in text
        assert "✅ 成功获取" not in text
        assert "✅ 找到" not in text
    assert "未提供PDF取得/解析记录" in report
    assert "所有PDF已成功解析" not in report


@pytest.mark.parametrize("products", [
    [],
    [{"title": "Synthetic", "pdf_parsed": True, "pk_parsed": {}}],
    [{"title": "Synthetic", "pdf_parsed": True, "pk_parsed": {"Cmax": "12 ng/mL"}}],
])
def test_ema_pdf_parsing_or_PK_extraction_cannot_approve_evidence(products):
    report = llm._build_ema_single_source_report("SYNTHETIC", {"status": "success", "products": products})
    assert "✅ 高" not in report
    assert "⚠️ 中" not in report
    assert "所有PDF已成功解析，PK参数已提取" not in report
    if products:
        assert "PDF资料原件与候选清单（受限模式）" in report
    else:
        assert "待核对逐参数定位、研究条件与适用性" in report


def test_prompt_does_not_force_source_type_grading_or_extended_release_PK_direction():
    for builder in (llm._build_prompt, llm._build_combination_prompt):
        prompt = builder("SYNTHETIC缓释胶囊", {}, {})
        assert "高（官方说明书）" not in prompt
        assert "总体置信度评级（A/B/C/D四级）" not in prompt
        assert "不从官方来源" in prompt or "不按官方说明书" in prompt
    prompt = llm._build_combination_prompt("SYNTHETIC缓释胶囊", {}, {})
    assert "必须在tmax处突出显示延迟吸收特性" not in prompt
    assert "不能由缓释名称推定延迟吸收或峰浓度降低" in prompt


@pytest.mark.parametrize("raw_source,expected", [
    ({"status": "error"}, "error"),
    ({"status": "partial"}, "partial"),
    ({"status": "success", "coverage": {"retrieved": 1, "total_hits": 20}}, "partial"),
])
@pytest.mark.parametrize("builder", [llm._build_template_report, llm._build_combination_template_report])
def test_parsed_content_cannot_overwrite_actual_retrieval_or_coverage(raw_source, expected, builder):
    raw = {"fda": raw_source}
    parsed = {"fda_label": {"status": "success", "coverage": {"truncated": False},
                            "generic_name": "SYNTHETIC parsed content", "pk_parsed": {"Cmax": "12 ng/mL"}}}
    report = builder("SYNTHETIC", raw, parsed)
    assert "SYNTHETIC parsed content" in report
    assert "12 ng/mL" in report
    assert "所有数据源查询成功" not in report
    if builder is llm._build_template_report:
        assert f"| FDA openFDA | {expected} |" in report
    else:
        assert f"| fda | 未记录 | {expected} |" in report
    assert raw["fda"] is raw_source
    assert parsed["fda_label"]["status"] == "success"
