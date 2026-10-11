"""Real dispatch with fake providers; no network or medical identity approval."""

import ast
import inspect
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

import drug_identity as identity
import inn_extended


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def prepare():
    tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
    node = next(row for row in tree.body if isinstance(row, ast.FunctionDef)
                and row.name == "prepare_source_query")
    ns = {"inspect": inspect, "DATASOURCES_CONFIG": {}}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "main.py", "exec"), ns)
    return ns["prepare_source_query"]


@pytest.mark.asyncio
@pytest.mark.parametrize("name,source,candidate", [
    ("二甲双胍", "fda", "metformin"),
    ("METFORMIN", "nmpa", "二甲双胍"),
    ("美洛加巴林", "pubmed", "mirogabalin"),
    ("mirogabalin", "cde_yzxpj", "美洛加巴林"),
])
async def test_exact_existing_tables_supplement_failed_literals(prepare, name, source, candidate):
    first = {"status": "not_found", "note": "original literal no hits",
             "query_context": {"native_query": name, "endpoint": "fake-native"}}
    second = {"status": "success", "drug_name": candidate, "records": [{"name": "synthetic candidate"}],
              "query_context": {"native_query": candidate, "endpoint": "fake-native"}}
    provider = AsyncMock(side_effect=[first, second])
    result = await prepare(provider, source_name=source)(name)
    assert [row.args[0] for row in provider.await_args_list] == [name, candidate]
    assert result["status"] == "partial"
    assert result["candidate_identity_status"] == "pending_verification"
    assert result["primary_query_result"] == first
    context = result["query_context"]
    assert context["requested_name"] == name and context["primary_routed_query"] == name
    assert context["routed_query"] == candidate and context["route_status"] == "unverified_name_candidate"
    assert context["selected_query_candidate"]["basis"]["type"] == "exact_dictionary"
    assert context["product_identity_verified"] is context["salt_match_verified"] is False
    assert context["name_relation_verified"] is context["formulation_match_verified"] is False
    assert result["source_query_context"] == second["query_context"]
    assert context["query_attempts"][0]["source_query_context"] == first["query_context"]
    assert context["query_attempts"][0]["source_result"] == first


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["success", "partial"])
async def test_literal_material_stops_candidate_expansion(prepare, status):
    provider = AsyncMock(return_value={"status": status, "records": [{"name": "literal result"}]})
    result = await prepare(provider, source_name="fda")("二甲双胍")
    provider.assert_awaited_once_with("二甲双胍")
    assert result["status"] == status
    assert result["query_context"]["route_status"] == "unresolved"
    assert len(result["query_context"]["query_attempts"]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["nmpa", "cde_trials", "cde_yzxpj", "cde_reflisted"])
async def test_caller_chinese_alias_works_for_every_chinese_source_without_signature_requirement(prepare, source):
    provider = AsyncMock(side_effect=[{"status": "not_found"}, {"status": "success", "count": 1}])
    result = await prepare(provider, source_name=source)("Unlisted Drug Name", drug_name_cn="未登记药甲")
    assert [row.args[0] for row in provider.await_args_list] == ["Unlisted Drug Name", "未登记药甲"]
    assert all(not row.kwargs for row in provider.await_args_list)
    assert result["status"] == "partial"
    assert result["query_context"]["caller_alias_status"] == "caller_supplied_unverified"
    assert result["query_context"]["selected_query_candidate"]["basis"]["type"] == "caller_supplied"
    assert result["query_context"]["requested_name_cn"] == "未登记药甲"


@pytest.mark.asyncio
async def test_supported_cn_alias_cannot_silently_replace_primary_literal(prepare):
    seen = []

    async def provider(name, drug_name_cn="", dosage_form=""):
        seen.append((name, drug_name_cn, dosage_form))
        return {"status": "not_found" if len(seen) == 1 else "success",
                "query_context": {"native_query": drug_name_cn}}

    result = await prepare(provider, "胶囊", source_name="cde_trials")(
        "Unknown English Name", drug_name_cn="未知中文名")
    assert seen == [("Unknown English Name", "Unknown English Name", "胶囊"),
                    ("未知中文名", "未知中文名", "胶囊")]
    assert result["query_context"]["caller_alias_forwarded"] is True
    assert result["query_context"]["query_attempts"][0]["source_query_context"]["native_query"] == "Unknown English Name"


@pytest.mark.asyncio
@pytest.mark.parametrize("name,source", [
    ("未知药甲片", "fda"), ("UnlistedDrug capsules", "nmpa"),
    ("未登记药乙注射液", "pubmed"), ("MysteryDrug XR tablets", "cde_trials"),
    ("UnknownEnglish 未知中文", "ema"),
])
async def test_unknown_full_input_remains_literal_and_does_not_block_task(prepare, name, source):
    provider = AsyncMock(return_value={"status": "not_found", "note": "literal response"})
    result = await prepare(provider, source_name=source)(name)
    provider.assert_awaited_once_with(name)
    assert result["status"] == "not_found"
    assert result["note"] == "literal response"
    assert result["query_context"]["alias_resolution_status"] == "unresolved"
    assert result["query_context"]["additional_query_candidates"] == []
    assert result["query_context"]["requested_name"] == name


@pytest.mark.parametrize("name", [
    "metformn", "盐酸二甲双胍片", "华法林钾胶囊",
    "metformin/sitagliptin tablets", "Janumet",
    "西格列汀二甲双胍片", "沙库巴曲缬沙坦片", "二甲双胍 500 mg",
])
def test_salts_combinations_brands_and_approximate_names_are_not_rewritten(name):
    context = identity.route_source_query(name, "fda")
    assert context["routed_query"] == name
    assert context["additional_query_candidates"] == []
    assert context["name_relation_verified"] is False


@pytest.mark.parametrize("name,remainder", [("metformin sulfate tablets", "metformin sulfate"),
                                           ("warfarin potassium tablets", "warfarin potassium")])
def test_literal_form_supplement_preserves_the_entire_unverified_salt(name, remainder):
    context = identity.route_source_query(name, "fda")
    assert context["routed_query"] == name
    assert [item["query"] for item in context["additional_query_candidates"]] == [remainder]
    item = context["additional_query_candidates"][0]
    assert item["basis"]["type"] == "caller_explicit_english_form_tail"
    assert item["name_relation_verified"] is False
    assert item["product_identity_verified"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("name,candidate,form", [
    ("二甲双胍片", "metformin", "Tablet"),
    ("非奈利酮片", "finerenone", "Tablet"),
    ("美洛加巴林胶囊", "mirogabalin", "Capsule"),
    ("地塞米松注射液", "dexamethasone", "Injection"),
    ("Finerenone Tablets", "非奈利酮", "Tablet"),
    ("metformin tablets", "二甲双胍", "Tablet"),
    ("mirogabalin capsules", "美洛加巴林", "Capsule"),
])
async def test_complete_exact_ingredient_with_explicit_form_supplements_product_name(prepare, name, candidate, form):
    source = "fda" if any("\u4e00" <= char <= "\u9fff" for char in name) else "nmpa"
    provider = AsyncMock(side_effect=[{"status": "not_found"}, {"status": "success", "count": 1}])
    result = await prepare(provider, source_name=source)(name)
    assert [row.args[0] for row in provider.await_args_list] == [name, candidate]
    context = result["query_context"]
    assert context["requested_name"] == name
    assert context["dosage_form_from_name"] == form
    assert context["ingredient_form_candidate_status"] == "exact_ingredient_and_explicit_form_candidate"
    assert context["unsupported_filters"] == ["dosage_form_from_name"]
    assert context["name_form_filter_status"] == "not_applied_by_name_routing"
    assert context["selected_query_candidate"]["basis"]["type"] == "exact_ingredient_and_explicit_form"
    assert result["status"] == "partial" and context["formulation_match_verified"] is False


@pytest.mark.parametrize("name,form", [
    ("二甲双胍缓释片", "Extended Release Tablet"),
    ("二甲双胍控释片", "Controlled Release Tablet"),
    ("metformin extended release tablets", "Extended Release Tablet"),
    ("metformin XR tablets", "Extended Release Tablet"),
    ("metformin CR capsules", "Controlled Release Capsule"),
])
def test_release_qualifiers_are_retained_as_unapplied_form_constraints(name, form):
    context = identity.route_source_query(name, "fda")
    assert context["routed_query"] == name and context["requested_name"] == name
    assert context["dosage_form_from_name"] == form
    assert context["original_dosage_form_from_name"] in name
    assert context["name_form_filter_status"] == "not_applied_by_name_routing"
    assert context["additional_query_candidates"]
    assert all(row["basis"]["dosage_form"] == form for row in context["additional_query_candidates"])


@pytest.mark.asyncio
async def test_release_candidate_material_is_partial_and_not_a_matching_form(prepare):
    provider = AsyncMock(side_effect=[{"status": "not_found"}, {"status": "success", "count": 1}])
    result = await prepare(provider, source_name="fda")("二甲双胍缓释片")
    assert [row.args[0] for row in provider.await_args_list] == ["二甲双胍缓释片", "metformin"]
    assert result["status"] == "partial"
    assert result["query_context"]["dosage_form_from_name"] == "Extended Release Tablet"
    assert result["query_context"]["unsupported_filters"] == ["dosage_form_from_name"]
    assert result["query_context"]["formulation_match_verified"] is False


@pytest.mark.asyncio
async def test_all_candidate_failures_retain_primary_serious_error_and_every_failure_note(prepare):
    primary = {"status": "error", "error_type": "source_access_denied", "error": "primary denied",
               "note": "原始严重错误", "query_context": {"native_query": "二甲双胍片", "http_status": 403}}
    candidate_failure = {"status": "not_found", "note": "candidate no hit", "count": 0,
                         "query_context": {"native_query": "metformin"}}
    final_failure = {"status": "error", "error": "second candidate failed", "note": "second exact failure"}
    provider = AsyncMock(side_effect=[primary, candidate_failure, final_failure])
    result = await prepare(provider, source_name="fda")("二甲双胍片")
    assert provider.await_count == 3
    assert result["status"] == "error" and result["error_type"] == "source_access_denied"
    assert result["error"] == "primary denied" and result["note"] == "原始严重错误"
    attempts = result["query_context"]["query_attempts"]
    assert [row["source_result"] for row in attempts] == [primary, candidate_failure, final_failure]
    assert [row["query"] for row in attempts] == ["二甲双胍片", "metformin", "二甲双胍"]
    assert result["query_context"]["routed_query"] == "二甲双胍片"


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [
    {"status": "error", "error_type": "timeout", "note": "candidate timed out", "error": "synthetic timeout"},
    {"status": "blocked", "note": "source blocked candidate retrieval"},
    {"unexpected": "source returned no recognized status", "note": "original unknown result"},
    "invalid source result object",
    TimeoutError("candidate synthetic timeout exception"),
])
async def test_primary_no_hit_cannot_mask_failed_or_unknown_candidate_query(prepare, failure):
    primary = {"status": "not_found", "note": "literal native no hits", "count": 0,
               "query_context": {"native_query": "二甲双胍", "native_count": 0}}
    provider = AsyncMock(side_effect=[primary, failure])
    result = await prepare(provider, source_name="fda")("二甲双胍")
    assert result["status"] == "error" and result["error_type"] == "supplemental_query_incomplete"
    assert "未完成" in result["note"] and "全部检索无结果" in result["note"]
    assert result["primary_query_result"] == primary
    assert result["query_context"]["retrieval_status"] == "incomplete_supplemental_queries"
    assert len(result["query_context"]["query_attempts"]) == 2
    assert provider.await_count == 2


@pytest.mark.asyncio
async def test_unknown_primary_status_cannot_expand_queries(prepare):
    primary = {"status": "blocked", "note": "original blocked response"}
    provider = AsyncMock(return_value=primary)
    result = await prepare(provider, source_name="fda")("二甲双胍")
    provider.assert_awaited_once_with("二甲双胍")
    assert result["status"] == "blocked" and result["note"] == primary["note"]


@pytest.mark.asyncio
async def test_only_all_explicit_no_hit_attempts_return_no_hit(prepare):
    failures = [{"status": "not_found", "note": f"native no hits {index}"} for index in range(3)]
    provider = AsyncMock(side_effect=failures)
    result = await prepare(provider, source_name="fda")("二甲双胍片")
    assert result["status"] == "not_found" and result["note"] == failures[0]["note"]
    assert [row["status"] for row in result["query_context"]["query_attempts"]] == ["not_found"] * 3
    assert provider.await_count == 3


@pytest.mark.asyncio
async def test_primary_exception_and_successful_candidate_keep_actual_attempts(prepare):
    provider = AsyncMock(side_effect=[ValueError("original synthetic exception"), {"status": "success", "count": 1}])
    result = await prepare(provider, source_name="fda")("二甲双胍")
    assert result["status"] == "partial"
    attempt = result["query_context"]["query_attempts"][0]
    assert attempt["status"] == "error" and attempt["error_type"] == "ValueError"
    assert attempt["error"] == "original synthetic exception"


@pytest.mark.asyncio
async def test_failed_candidates_cannot_replace_raised_primary_exception(prepare):
    provider = AsyncMock(side_effect=[ValueError("primary severe"), {"status": "not_found", "note": "second no hit"}])
    query = prepare(provider, source_name="fda")
    with pytest.raises(ValueError, match="primary severe"):
        await query("二甲双胍")
    assert query.last_context["query_attempts"][1]["source_result"]["note"] == "second no hit"


@pytest.mark.asyncio
async def test_known_conflicting_caller_alias_blocks_branch_before_queries(prepare):
    provider = AsyncMock()
    result = await prepare(provider, source_name="nmpa")("metformin", drug_name_cn="格列美脲")
    provider.assert_not_awaited()
    assert result["error_type"] == "identity_conflict"
    assert result["query_context"]["caller_alias_status"] == "conflicts_with_exact_dictionary_pair"
    assert result["query_context"]["query_attempts"] == []


def test_dictionary_conflict_is_visible_and_never_picks_one_mapping(monkeypatch):
    monkeypatch.setitem(inn_extended.EXTENDED_CN_TO_INN, "二甲双胍", "synthetic_conflicting_inn")
    context = identity.route_source_query("二甲双胍", "fda")
    assert context["alias_resolution_status"] == "dictionary_conflict"
    assert context["routed_query"] == "二甲双胍"
    assert context["additional_query_candidates"] == []
    assert len(context["dictionary_name_lookups"]) == 2


@pytest.mark.asyncio
async def test_source_backed_sodium_route_still_has_one_conservative_query(prepare):
    provider = AsyncMock(return_value={"status": "success"})
    result = await prepare(provider, source_name="fda")("华法林钠片")
    provider.assert_awaited_once_with("warfarin sodium")
    assert result["query_context"]["route_status"] == "source_backed_name_candidate"
    assert result["query_context"]["product_identity_verified"] is False

