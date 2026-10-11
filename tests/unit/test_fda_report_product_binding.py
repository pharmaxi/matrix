"""Displayed FDA PK always carries the selected product and pending scope."""
import copy
from unittest.mock import AsyncMock

import httpx
import pytest

from sources import fda_drugs as fda
import llm_integration as llm
import translation_quality as tq


def label(generic,brand,application,pk):
    return {"openfda":{"generic_name":[generic],"brand_name":[brand],"application_number":[application]},
            "pharmacokinetics":[pk]}


def parsed_source(labels,requested="SYNTHETIC"):
    raw={"meta":{"results":{"total":len(labels)}},"results":labels,
         "_matrix_native_query_context":{"search_field":"generic_name"}}
    before=copy.deepcopy(raw)
    parsed=fda.parse_fda_api_response(raw,requested)
    assert raw==before
    return {**parsed,"status":"success","source":"FDA","identity_status":"candidate_only"},parsed


def pk_sections(markdown,builder):
    title="### 1.4 关键 PK" if builder is llm._build_template_report else "### 1.5 关键 PK"
    start=markdown.index(title)
    chapter="## 2. PK 参数对比表" if builder is llm._build_template_report else "## 第2章 PK 参数对比表"
    middle=markdown.index(chapter,start)
    end=markdown.index("## 3. 全球上市" if builder is llm._build_template_report else "## 第3章 全球上市",middle)
    return markdown[start:middle],markdown[middle:end]


@pytest.mark.parametrize("builder",[llm._build_template_report,llm._build_combination_template_report])
def test_containing_combination_locally_bound_at_every_fda_pk_table(builder):
    source,parsed=parsed_source([label("SYNTHETIC AND SECOND","SYNTHETIC COMBO BRAND","NDA000011","Cmax: 12 ng/mL")])
    report=builder("SYNTHETIC",{"fda":source},{"fda_label":parsed})
    for section in pk_sections(report,builder):
        assert "检索原名：SYNTHETIC" in section
        assert "SYNTHETIC AND SECOND" in section and "SYNTHETIC COMBO BRAND" in section
        assert "NDA000011" in section and "/results/0" in section
        assert "仅名称字段包含输入" in section and "candidate" in section and "pending" in section
        assert "不能把其数值直接作为所输单药" in section and "12 ng/mL" in section


@pytest.mark.parametrize("builder",[llm._build_template_report,llm._build_combination_template_report])
def test_exact_selected_label_is_not_guessed_from_first_combination_row(builder):
    combo=label("SYNTHETIC AND SECOND","FIRST COMBO BRAND","NDA000011","Cmax: 99 ng/mL")
    exact=label("SYNTHETIC","EXACT BRAND","ANDA000022","Cmax: 12 ng/mL")
    source,parsed=parsed_source([combo,exact])
    selected=source["selected_label_identity"]
    assert selected["response_result_index"]==1 and selected["source_pointer"]=="/results/1"
    assert source["products"][0]["api_identity"]["generic_name"]==["SYNTHETIC AND SECOND"]
    report=builder("SYNTHETIC",{"fda":source},{"fda_label":parsed})
    for section in pk_sections(report,builder):
        assert "EXACT BRAND" in section and "ANDA000022" in section and "/results/1" in section
        assert "仅名称字段完全匹配" in section and "pending" in section
        assert "FIRST COMBO BRAND" not in section and "99 ng/mL" not in section
        assert "12 ng/mL" in section


@pytest.mark.parametrize("builder",[llm._build_template_report,llm._build_combination_template_report])
def test_old_result_without_selected_identity_does_not_guess_first_product(builder):
    source={"status":"success","pk_parsed":{"Cmax":"12 ng/mL"},"generic_name":"OLD UNBOUND NAME",
            "products":[{"api_identity":{"generic_name":["FIRST ROW IS NOT SELECTED"]}}]}
    report=builder("SYNTHETIC",{"fda":source},{})
    for section in pk_sections(report,builder):
        assert "未保存被选具体标签身份" in section and "不从第一条产品" in section
        assert "candidate" in section and "pending" in section and "12 ng/mL" in section
        assert "FIRST ROW IS NOT SELECTED" not in section


@pytest.mark.asyncio
async def test_query_result_preserves_exact_selected_identity_in_original_metadata(monkeypatch):
    monkeypatch.setattr(fda,"_FDA_CACHE",{})
    monkeypatch.setattr(fda.drug_map,"get_inn_for_brand",lambda _:None)
    monkeypatch.setattr(fda.drug_map,"get_brands_for_inn",lambda _:[])
    monkeypatch.setattr("sources.force_persist.force_persist",lambda *args:args[-1])
    monkeypatch.setattr("sources.data_persistence.save_json_data",lambda *args:None)
    combo=label("SYNTHETIC AND SECOND","FIRST BRAND","NDA000011","Cmax: 99 ng/mL")
    exact=label("SYNTHETIC","EXACT BRAND","ANDA000022","Cmax: 12 ng/mL")
    raw={"meta":{"results":{"total":2}},"results":[combo,exact]}
    response=httpx.Response(200,json=raw,request=httpx.Request("GET","https://api.fda.gov/drug/label.json"))
    monkeypatch.setattr(fda,"_fetch_with_retry_async",AsyncMock(return_value=response))
    result=await fda.FDADrugsSource()._do_query("SYNTHETIC")
    selected=result["selected_label_identity"]
    assert result["query_context"]["selected_label_identity"]==selected
    assert selected["raw_api_response_index"]==0 and selected["response_result_index"]==1
    assert selected["api_identity"]["application_number"]==["ANDA000022"]
    assert selected["identity_status"]=="candidate_only" and selected["professional_review_state"]=="pending"
    assert selected["product_identity_verified"] is False
    assert result["raw_api_responses"][0]["response"]==raw


def test_binding_names_use_original_query_metadata_over_translated_overlay():
    source,parsed=parsed_source([label("SYNTHETIC HYDROCHLORIDE AND SECOND","ORIGINAL BRAND","NDA000011","Cmax: 12 ng/mL")])
    source["selected_label_identity"]=copy.deepcopy(source["selected_label_identity"])
    source["selected_label_identity"]["api_identity"]["generic_name"]=["MODIFIED TRANSLATED NAME"]
    notice=llm._fda_pk_product_notice("SYNTHETIC",source)
    assert "SYNTHETIC HYDROCHLORIDE AND SECOND" in notice
    assert "MODIFIED TRANSLATED NAME" not in notice


@pytest.mark.parametrize("builder",[llm._build_template_report,llm._build_combination_template_report])
def test_parsed_other_product_identity_cannot_replace_selected_raw_source(builder):
    source,parsed=parsed_source([label("SYNTHETIC HYDROCHLORIDE AND SECOND","RAW SOURCE BRAND","NDA000011","Cmax: 12 ng/mL")])
    # Main's route context may replace the source query_context, while keeping
    # the exact selected identity in its top-level source metadata.
    source["query_context"]={"route_status":"unresolved"}
    changed=copy.deepcopy(parsed)
    changed["selected_label_identity"]["api_identity"]["generic_name"]=["OTHER PARSED PRODUCT"]
    changed["selected_label_identity"]["api_identity"]["brand_name"]=["OTHER PARSED BRAND"]
    report=builder("SYNTHETIC",{"fda":source},{"fda_label":changed})
    for section in pk_sections(report,builder):
        assert "SYNTHETIC HYDROCHLORIDE AND SECOND" in section and "RAW SOURCE BRAND" in section
        assert "OTHER PARSED PRODUCT" not in section and "OTHER PARSED BRAND" not in section


@pytest.mark.asyncio
async def test_selected_api_identity_metadata_is_preserved_while_medical_prose_is_translated():
    source,parsed=parsed_source([label("SYNTHETIC HYDROCHLORIDE AND SECOND","ORIGINAL BRAND","NDA000011","Cmax: 12 ng/mL")])
    identity=copy.deepcopy(source["selected_label_identity"])
    raw={"fda":{"selected_label_identity":identity,
                "source_query_context":{"selected_label_identity":copy.deepcopy(identity)},
                "clinical_sentence":"Patients were not studied."}}
    requests=[]
    async def translate(request):
        requests.append(request)
        assert all(segment["text"]=="Patients were not studied." for segment in request["segments"])
        return {"segments":[{"id":segment["id"],"translation":"未研究患者。"} for segment in request["segments"]]}
    converted,_,audit=await tq.translate_payloads(raw,{},translate)
    assert requests and converted["fda"]["clinical_sentence"]=="未研究患者。"
    assert converted["fda"]["selected_label_identity"]==identity
    assert converted["fda"]["source_query_context"]["selected_label_identity"]==identity
    assert raw["fda"]["clinical_sentence"]=="Patients were not studied."
    assert all("selected_label_identity" not in field["path"] for field in audit["fields"])
    assert audit["professional_review_status"]=="pending"
