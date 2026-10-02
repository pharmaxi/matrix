"""Source-backed query names, separate from product identity or approval.

``inn_rules`` remains the existing general name-candidate provider. Its legacy
translations/brand rules are not proof and are never used to rewrite a query.
This module stores only the small set of public, source-located relationships
actually checked for routing; it is not a second general drug-name dictionary.
"""

from copy import deepcopy

from inn_rules import cn_to_inn


QUERY_ROUTING_VERSION = "source-names-20261001-v1"

# Ingredient language routing uses canonical IDs from DATASOURCES_CONFIG. No
# adapters, query URLs, storage aliases or approval statuses are registered here.
_ENGLISH_SOURCES = frozenset({
    "fda", "fda_guid", "fda_review", "ema", "pubmed", "dailymed", "health_canada",
})
_CHINESE_SOURCES = frozenset({"nmpa", "cde_trials", "cde_yzxpj", "cde_reflisted"})

# Only this explicitly paired product name and the FDA ingredient/form fields
# support the ingredient query candidate. This is not a general suffix-stripping
# rule, a current Chinese approval/reference check, or a pharmaceutical standard.
_SODIUM_NAME_SOURCE = {
    "url": "https://pharm.ncmi.cn/zysjk/ypjkyp/202312/t20231205_400409.html",
    "publisher": "药学数据中心 / NMPAIC",
    "title": "华法林钠片",
    "locator": "产品名称（中文）/产品名称（英文）；原网页全文118行，43/45行",
    "record_date": "2023-12-05",
    "checked_on": "2026-10-01",
    "retrieval_level": "original_webpage_read_by_assistant",
    "original_sha256": None,
    "native_acquisition_state": "access_failed",
    "supports": "华法林钠片 / Warfarin Sodium Tablets 显式双语产品名；结合FDA组件字段形成成分检索候选",
    "limitation": "Web原网页已读与本机获取失败分开；此历史记录不证明当前中国批准/参比或产品同一。",
}
_FDA_COMPONENT_SOURCE = {
    "url": "https://www.accessdata.fda.gov/drugsatfda_docs/psg/PSG_009218.pdf",
    "publisher": "FDA",
    "title": "Draft Guidance on Warfarin Sodium",
    "locator": "物理第1页 Active Ingredient / Dosage Form",
    "version": "May 2026 draft - not for implementation",
    "checked_on": "2026-10-01",
    "retrieval_level": "official_pdf_selected_fields",
    "original_sha256": "716b173598151cdb687d5564aecf14bc2dbc074ab1caf9555aee4b1f4eed046a",
    "supports": "Warfarin sodium / Tablet 组件字段用于公开名称查询候选",
    "limitation": "此处只消费名称字段，不把草案转为正式建议、产品同一或中国要求。",
}
_PMDA_MOIETY_SOURCE = {
    "url": "https://www.pmda.go.jp/PmdaSearch/iyakuDetail/300119_3332001D1023_2_01",
    "publisher": "PMDA",
    "title": "ワーファリン錠／顆粒 電子添文",
    "locator": "2026年4月第4版；§6/§8 ワルファリン；§3.1/§19 ワルファリンカリウム / Warfarin Potassium",
    "checked_on": "2026-10-01",
    "retrieval_level": "official_html_selected_sections",
    "original_sha256": "9bd0e025388a1dcb8b0ed0ff222d59290ba2aa54dc267ea2a047649da87a5e91",
    "native_acquisition_state": "acquired",
    "supports": "ワルファリン 是官方正文使用的活性部分检索候选词",
    "limitation": "该页面产品为钾盐；活性部分补检不确认钠盐产品或换算规格。",
}


def _sodium_name_backed() -> bool:
    """An index hit is deliberately insufficient to enable name rewriting."""
    return (_SODIUM_NAME_SOURCE["retrieval_level"] == "original_webpage_read_by_assistant"
            and _FDA_COMPONENT_SOURCE["retrieval_level"] == "official_pdf_selected_fields")


def route_source_query(requested_name: str, source_id: str = "", requested_name_cn: str = "") -> dict:
    """Return a traceable search candidate, using exact names only.

    No substring match, salt stripping, formulation stripping, combination
    splitting or machine translation is performed. Unsupported names retain the
    exact user input, even when the old INN table suggests a different term.
    """
    key = requested_name.strip().casefold()
    supplied_cn_key = requested_name_cn.strip().casefold()
    sodium_names = {"华法林钠", "warfarin sodium", "华法林钠片", "warfarin sodium tablets"}
    product_names = {"华法林钠片", "warfarin sodium tablets"}
    source_language = ("en" if source_id in _ENGLISH_SOURCES else
                       "zh" if source_id in _CHINESE_SOURCES else
                       "ja" if source_id == "pmda" else "und")
    context = {
        "routing_version": QUERY_ROUTING_VERSION,
        "source_id": source_id,
        "requested_name": requested_name,
        "requested_name_cn": requested_name_cn,
        "routed_query": requested_name,
        "routed_query_stage": "adapter_input",
        "native_query_status": "not_attested_by_routing_layer",
        "source_language": source_language,
        "query_language": "und",
        "route_status": "unresolved",
        "query_scope": "original_input",
        "name_sources": [],
        "name_relation_verified": False,
        "product_identity_verified": False,
        "salt_match_verified": False,
        "formulation_match_verified": False,
        "human_review": "not_performed",
        "unresolved": ["source_backed_name", "product_identity", "salt_and_formulation_match"],
        "note": "未取得适用于该输入的官方名称依据；查询保留原样，未解析不代表没有产品。",
    }
    legacy_candidate = cn_to_inn(requested_name.strip())
    if legacy_candidate != requested_name.strip():
        context["legacy_name_candidate"] = legacy_candidate
        context["legacy_name_candidate_status"] = "unverified_not_routed"
    if requested_name_cn:
        context["caller_alias_status"] = "caller_supplied_unverified"

    if key not in sodium_names:
        return context
    context["query_language"] = "zh" if key in {"华法林钠", "华法林钠片"} else "en"
    context["name_sources"] = [deepcopy(_SODIUM_NAME_SOURCE), deepcopy(_FDA_COMPONENT_SOURCE)]
    if key in product_names:
        context["dosage_form_from_name"] = "tablet"
        context["name_form_filter_status"] = "not_applied_by_name_routing"
    if not _sodium_name_backed():
        context["note"] = "名称来源尚未取得可读原件/原网页字段；索引候选不启用路由，查询保留原样。"
        return context
    if supplied_cn_key and supplied_cn_key not in sodium_names:
        context.update(route_status="identity_conflict", caller_alias_status="conflicts_with_source_backed_name",
                       note="调用者中文别名与已核名称关系不一致；本分支需澄清身份，未执行查询。")
        return context

    context.update(name_relation_verified=True, route_status="source_backed_name_candidate",
                   query_scope="source_backed_ingredient_query_candidate", unresolved=["product_identity", "salt_and_formulation_match"],
                   note="仅核实检索名称关系；routed_query是适配器输入，原生查询式另核。实际产品、盐型、剂型、规格及地区批准仍须逐项核对。")
    if requested_name_cn:
        context["caller_alias_status"] = "matches_source_backed_name"
    if source_language == "en":
        context["routed_query"] = "warfarin sodium"
        context["query_language"] = "en"
    elif source_language == "zh":
        context["routed_query"] = "华法林钠"
        context["query_language"] = "zh"
    elif source_language == "ja":
        context["name_sources"].append(deepcopy(_PMDA_MOIETY_SOURCE))
        if _PMDA_MOIETY_SOURCE["retrieval_level"] != "official_html_selected_sections":
            context.update(route_status="unresolved", query_scope="original_input", name_relation_verified=False,
                           unresolved=["source_specific_name", "product_identity", "salt_and_formulation_match"],
                           note="PMDA日文原文关键词未取得可读依据；查询保留原样，不猜译或换盐。")
            return context
        context.update(routed_query="ワルファリン", route_status="active_moiety_candidate",
                       query_scope="active_moiety", query_language="ja", name_relation_verified=False,
                       unresolved=["sodium_product_in_japan", "product_identity", "salt_and_formulation_match"],
                       note="日文活性部分补检候选；已读PMDA标签为钾盐，不将钠盐替换为钾盐或合并产品。")
    else:
        context.update(route_status="source_not_routed", query_scope="original_input",
                       note="来源未配置名称语言路由；保留原输入，名称关系不证明产品匹配。")
    return context
