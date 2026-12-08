"""Report-only closeout counterexamples; all inputs are synthetic and offline."""
from copy import deepcopy

from docx import Document
import pytest

import llm_integration as llm
import report_generator as report
from reference_library.catalog import format_report_references, safe_reference_link
from sources.fda_drugs import parse_fda_api_response


@pytest.mark.parametrize("value", ["ng.h/mL", "ng·h·mL-1", "ng·h·mL⁻¹", "mL<sup>-1</sup>",
                                   "Patients receiving 100 mg have a concentration of 200 ng/mL.",
                                   "100 ng/mL was observed after 10 mg and patients had severe impairment."])
def test_unit_exponents_and_medical_sentences_are_not_scalar_values(value):
    assert llm._usable_pk_value(value) == ""
    assert "未可靠提取参数值" in llm._pk_cell(value)
    pk={"AUC":value}
    product={"title":"SYNTHETIC","pk_parsed":pk,"pdf_parsed":True}
    for text in (llm._build_pk_table(pk,[product]),
                 llm._build_ema_section({"status":"success","products":[product]}),
                 llm._build_ema_single_source_report("SYNTHETIC",{"status":"success","products":[product]}),
                 llm._build_ema_pk_comparison_table([{"title":"SYNTHETIC","pk":pk}]),
                 llm._format_ema_analysis({"products":[product]},{}),
                 llm._format_fda_analysis({"pk_parsed":pk},{})):
        assert f"**{value}**" not in text and f"AUC: {value}" not in text


@pytest.mark.parametrize("value", ["0", "0 ng/mL", "<0.5 ng/mL", "2–4 hours", "2 (0.5–6) h",
                                   "approximately 12 hours", "1.0 × 10^2 ng/mL", "100 ng·h·mL⁻¹",
                                   "30%", "2.4 ± 0.5 ng/mL", "100 ng/mL (CV 20%)"])
def test_short_numeric_values_zero_ranges_and_original_spelling_are_preserved(value):
    assert llm._usable_pk_value(value) == value
    assert llm._pk_cell(value) == f"**{value}**"


@pytest.mark.parametrize("builder",[llm._build_template_report,llm._build_combination_template_report])
@pytest.mark.parametrize("state,expected",[(None,"未检索或未提供执行记录"),("error","检索失败"),
                                           ("partial","部分取得"),("not_found","指定检索明确未检出")])
def test_CDE_empty_lists_preserve_actual_retrieval_state(builder,state,expected):
    record={} if state is None else {"status":state}
    text=builder("SYNTHETIC",{"cde_reflisted":record,"cde_pub":record},{})
    assert expected in text
    assert "CDE目录中未找到" not in text and "公式平台未找到" not in text


def source_with_binding():
    native={"requested_name":"SYNTHETIC","search_field":"generic_name",
            "final_url":"https://api.fda.gov/drug/label.json?search=openfda.generic_name%3A%22SYNTHETIC%22&limit=5"}
    body={"meta":{"results":{"total":1}},"results":[{
        "openfda":{"generic_name":["SYNTHETIC HYDROCHLORIDE AND SECOND"],"brand_name":["ORIGINAL COMBO"],
                   "application_number":["NDA000001"]},"pharmacokinetics":["Cmax: 12 ng/mL"],
        "adverse_reactions":["Do not ignore ORIGINAL serious adverse observations."]}]}
    source=parse_fda_api_response(body,"SYNTHETIC")
    source["status"]="success"
    source["selected_label_identity"]["raw_api_response_index"]=0
    source["query_context"]["selected_label_identity"]=deepcopy(source["selected_label_identity"])
    source["native_queries"]=[native]
    source["raw_api_responses"]=[{"requested_name":"SYNTHETIC","search_field":"generic_name","response":body}]
    return source


@pytest.mark.parametrize("builder",[llm._build_template_report,llm._build_combination_template_report])
def test_other_parsed_product_cannot_replace_selected_raw_PK_or_safety(builder):
    source=source_with_binding(); before=deepcopy(source)
    parsed=deepcopy(source)
    parsed["selected_label_identity"]["api_identity"]["generic_name"]=["OTHER PRODUCT"]
    parsed["query_context"]["selected_label_identity"]=deepcopy(parsed["selected_label_identity"])
    parsed["pk_parsed"]={"Cmax":"99 ng/mL"}
    parsed["adverse_reactions"]="OTHER product has no severe adverse reactions."
    text=builder("SYNTHETIC",{"fda":source},{"fda_label":parsed})
    assert "12 ng/mL" in text and "99 ng/mL" not in text
    assert "ORIGINAL serious adverse observations" in text and "OTHER product has no" not in text
    assert "未将其参数或安全性文字嫁接" in text and source==before


def test_same_binding_supplements_only_empty_fields_and_keeps_raw_nonempty_values():
    source=source_with_binding(); parsed=deepcopy(source)
    parsed["pk_parsed"]={"Cmax":"99 ng/mL","AUC":"123 ng·h/mL"}
    parsed["adverse_reactions"]="Conflicting parsed adverse observation."
    source["pregnancy"]="";parsed["pregnancy"]="Pregnancy was not studied."
    merged=llm._merge_fda_report_fields(source,parsed)
    assert merged["pk_parsed"]["Cmax"]=="12 ng/mL" and merged["pk_parsed"]["AUC"]=="123 ng·h/mL"
    assert merged["adverse_reactions"]==source["adverse_reactions"]
    assert merged["pregnancy"]=="Pregnancy was not studied."
    assert "原有非空字段优先" in merged["_parsed_binding_notice"]


def test_FDA_link_is_actual_recorded_native_query_and_unbound_does_not_guess_PDF():
    source=source_with_binding()
    notice=llm._fda_pk_product_notice("SYNTHETIC tablets",source)
    assert "本源实际查询名：SYNTHETIC" in notice
    assert source["native_queries"][0]["final_url"] in notice
    assert "SYNTHETIC HYDROCHLORIDE AND SECOND" in notice and "/results/0" in notice
    assert "drugsatfda_docs/label" not in notice
    assert report._extract_first_url(source)==source["native_queries"][0]["final_url"]
    source.pop("native_queries")
    assert "实际查询链接未记录" in llm._fda_pk_product_notice("SYNTHETIC",source)


def test_full_adverse_paragraph_and_three_digit_count_are_not_truncated():
    paragraph=("X"*793+"874 patients; " +"severe adverse observations were not absent. "*100).rstrip()
    body={"results":[{"openfda":{"generic_name":["SYNTHETIC"]},"adverse_reactions":[paragraph]}]}
    parsed=parse_fda_api_response(body,"SYNTHETIC")
    assert parsed["adverse_reactions"]==paragraph
    assert parsed["products"][0]["adverse_reactions"]==paragraph
    for builder in (llm._build_template_report,llm._build_combination_template_report):
        text=builder("SYNTHETIC",{"fda":{**parsed,"status":"success"}}, {})
        assert paragraph in text and "874 patients" in text


def test_relative_guideline_display_path_does_not_override_registered_PDF_availability():
    value={"file_id":"SYNTHETIC001","format":"pdf","local_file_available":True,
           "library_relative_path":"98_原文库/SYNTHETIC.pdf","original_relative_path":"original/SYNTHETIC.pdf"}
    assert "登记PDF可用 1/1" in report._get_pdf_status({"general_references":[value]})
    assert "本地文件 0/" not in report._get_pdf_status({"general_references":[value]})


def test_registered_official_and_pinned_GitHub_urls_become_actual_Word_hyperlinks():
    official="https://example.test/guideline(2026).pdf"
    github="https://github.com/pharmaxi/matrix/blob/"+"a"*40+"/reference_data/files/test.pdf"
    row={"file_id":"SYNTHETIC001","title":"SYNTHETIC guideline","file_version":"candidate",
         "file_status":"pending","source_url":official,"github_original_href":github}
    context={"status":"success","coverage":{"total_hits":0,"retrieved":0},"keyword_matches":[],
             "general_references":[row],"unclosed_items":[]}
    text=format_report_references(context);doc=Document();report._markdown_to_doc(doc,text)
    targets={rel.target_ref for rel in doc.part.rels.values() if rel.reltype.endswith("/hyperlink")}
    assert official.replace("(","%28").replace(")","%29") in targets and github in targets
    assert len(doc._element.xpath(".//w:hyperlink"))==2


@pytest.mark.parametrize("url",["https://u:secret@example.test/file.pdf","https://example.test/file.pdf?token=secret",
                                "https://example.test/file.pdf?api_key=secret","javascript:alert(1)"])
def test_unsafe_URLs_are_not_exposed_as_links_or_credential_text(url):
    text=safe_reference_link("原文",url)
    assert "](https" not in text and "secret" not in text and url not in text
