"""Health Canada DPD: official product metadata, never automatic BE evidence.

The DPD API guide documents no pagination parameters. Name discovery uses its
ingredient-name and brand-name contains queries and records the returned scope;
bounded product enrichment is separate from discovery and medical review.
Company IDs come from the product page, not from the drug product code.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

API_BASE = "https://health-products.canada.ca/api/drug/"
GUIDE_URL = "https://health-products.canada.ca/api/documentation/dpd-documentation-en.html"
TZ = timezone(timedelta(hours=8))


def _stamp() -> str:
    return datetime.now(TZ).isoformat()


def _records(payload) -> list[dict]:
    if isinstance(payload, dict):
        return [payload]
    if isinstance(payload, list) and all(isinstance(x, dict) for x in payload):
        return payload
    raise ValueError("DPD response must be an object or array of objects")


def _code(value) -> str | None:
    text = str(value) if value is not None else ""
    return text if re.fullmatch(r"[0-9]+", text) else None


def _product_page(html: str, expected_din: str, page_url: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    fields = {}
    for row in soup.select("div.row"):
        cells = row.find_all("p", recursive=False)
        if len(cells) >= 2:
            label = re.sub(r"\s*:\s*$", "", " ".join(cells[0].get_text(" ", strip=True).split()))
            fields[label] = cells[1]
    din_cell = fields.get("DIN")
    observed_dins = re.findall(r"\b[0-9]{8}\b", din_cell.get_text(" ", strip=True)) if din_cell else []
    observed_din = observed_dins[0] if len(observed_dins) == 1 else None
    if observed_din != expected_din:
        raise ValueError("Product page DIN does not match API product")
    pm_cell = fields.get("Product Monograph/Veterinary Labelling")
    monographs = []
    if pm_cell is not None:
        date_match = re.search(r"\b\d{4}-\d{2}-\d{2}\b", pm_cell.get_text(" ", strip=True))
        for anchor in pm_cell.find_all("a", href=True):
            target = urljoin(page_url, anchor["href"])
            parsed = urlparse(target)
            if parsed.scheme == "https" and parsed.hostname == "pdf.hres.ca" and re.fullmatch(r"/dpd_pm/[0-9]+\.pdf", parsed.path, re.I):
                monographs.append({"url": target, "date_on_product_page": date_match.group(0) if date_match else None,
                                   "acquisition_level": "link_only", "download_state": "not_requested",
                                   "visual_review": "not_performed", "professional_review": "not_performed"})
    company_cell = fields.get("Company")
    company_code = None
    company_name = None
    if company_cell is not None:
        anchor = company_cell.find("a", id="company", href=True)
        if anchor is not None:
            target = urlparse(urljoin(page_url, anchor["href"]))
            if target.scheme == "https" and target.hostname == "health-products.canada.ca" and target.path == "/dpd-bdpp/search-fast-recherche-rapide":
                codes = parse_qs(target.query).get("code", [])
                company_code = _code(codes[0]) if len(codes) == 1 else None
                company_name = anchor.get_text(" ", strip=True) or None
    return {"observed_din": observed_din, "company_code": company_code,
            "company_name": company_name, "product_monographs": monographs,
            "pm_link_state": "link_observed" if monographs else ("unavailable_on_product_page" if "Electronic product monograph is not available" in soup.get_text(" ", strip=True) else "no_link_observed"),
            "page_review": "parsed_not_visual_reviewed"}


class _Acquisition:
    def __init__(self, client: httpx.AsyncClient, output: Path | None, limit: int, interval: float):
        self.client, self.output, self.limit, self.interval = client, output, limit, interval
        self.log: list[dict] = []
        self.last_finished = None
        if output is not None:
            output.mkdir(parents=True, exist_ok=False)

    def record(self, record: dict) -> None:
        self.log.append(record)
        if self.output is not None:
            with (self.output / "request-log.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")

    async def get(self, url: str, params: dict | None = None, *, json_result: bool = True):
        rid = f"HC{len(self.log) + 1:04d}"
        requested = str(httpx.Request("GET", url, params=params).url)
        record = {"request_id": rid, "method": "GET", "requested_url": requested,
                  "started_at": _stamp(), "state": "error", "status_code": None,
                  "body_sha256": None, "raw_response_path": None}
        if len(self.log) >= self.limit:
            record.update(state="not_requested", error="request_budget_exhausted", ended_at=_stamp())
            self.record(record)
            return None, rid
        if self.last_finished is not None:
            await asyncio.sleep(max(0.0, self.interval - (time.monotonic() - self.last_finished)))
        try:
            response = await self.client.get(url, params=params)
            body = response.content
            record.update(status_code=response.status_code, final_url=str(response.url),
                          body_sha256=hashlib.sha256(body).hexdigest(), body_bytes=len(body),
                          content_type=response.headers.get("content-type"), response_date=response.headers.get("date"))
            if self.output is not None:
                path = self.output / f"{rid}.body"
                with path.open("xb") as handle:
                    handle.write(body)
                record["raw_response_path"] = str(path.resolve())
            if len(body) > 10_000_000:
                raise ValueError("response exceeds 10 MB processing limit")
            response.raise_for_status()
            payload = response.json() if json_result else response.text
            record["state"] = "success"
            return payload, rid
        except (httpx.HTTPError, ValueError, OSError) as error:
            record.update(error_type=type(error).__name__, error=str(error) or type(error).__name__)
            return None, rid
        finally:
            record["ended_at"] = _stamp()
            self.last_finished = time.monotonic()
            self.record(record)


class HealthCanadaSource:
    """Bounded all-status DPD lookup with separate product and ingredient identity."""

    def __init__(self, client: httpx.AsyncClient | None = None, *, interval: float = 0.5):
        self.client, self.interval = client, interval

    def get_source_name(self) -> str:
        return "Health Canada"

    async def query(self, drug_name: str, *, din: str | None = None, max_products: int = 5,
                    request_limit: int = 40, raw_output_dir: str | Path | None = None) -> dict:
        result = {"status": "error", "drug_name": drug_name, "source": self.get_source_name(),
                  "products": [], "query_time": _stamp(), "requestLog": [],
                  "identity": {"requested_name": drug_name, "requested_din": din,
                               "target_ingredient_confirmed": False, "state": "candidate"},
                  "acquisition": {"state": "error", "level": "official_product_metadata",
                                  "full_text_acquired": False, "professional_review": "not_performed",
                                  "api_guide": GUIDE_URL},
                  "coverage": {"state": "error", "all_statuses_requested": True,
                               "market_wide_complete": False, "medical_review_complete": False,
                               "search_complete": False, "truncated": False,
                               "requested_product_limit": max_products, "request_limit": request_limit,
                               "filters_applied": {"regulatory_status": None, "dosage_form": None, "strength": None},
                               "total_market_count": None, "pagination": "not_documented_in_DPD_API_guide",
                               "limitations": []}}
        owned_client = self.client is None
        client = self.client
        try:
            if not isinstance(drug_name, str) or not drug_name.strip():
                raise ValueError("non-empty drug_name is required")
            if din is not None and (not isinstance(din, str) or not re.fullmatch(r"[0-9]{8}", din)):
                raise ValueError("DIN must be exactly eight digits; leading zeros must be preserved")
            if type(max_products) is not int or not 1 <= max_products <= 100:
                raise ValueError("max_products must be 1..100")
            if type(request_limit) is not int or not 1 <= request_limit <= 1000:
                raise ValueError("request_limit must be 1..1000")
            client = client or httpx.AsyncClient(timeout=20.0, verify=True, trust_env=False, follow_redirects=False,
                                               headers={"User-Agent": "Matrix-HealthCanada/0.1", "Accept": "application/json, text/html"})
            run = _Acquisition(client, Path(raw_output_dir) if raw_output_dir else None, request_limit, self.interval)
            result["requestLog"] = run.log
            discovered, discovered_refs = {}, {}
            discovery_failed = False
            query_mode = "explicit_din" if din else "ingredient_and_brand_contains"
            result["coverage"]["query_mode"] = query_mode
            common = {"lang": "en", "type": "json"}
            if din:
                payload, rid = await run.get(API_BASE + "drugproduct/", {"din": din, **common})
                if payload is None:
                    discovery_failed = True
                else:
                    for row in _records(payload):
                        if str(row.get("drug_identification_number")) != din:
                            raise ValueError("DIN query returned an unmatched DIN")
                        code = _code(row.get("drug_code"))
                        if not code:
                            raise ValueError("product missing drug_code")
                        discovered[code] = row
                        discovered_refs[code] = [rid]
            else:
                # Two independent discovery routes; no status=Marketed narrowing.
                for endpoint, params in [("activeingredient/", {"ingredientname": drug_name, **common}),
                                         ("drugproduct/", {"brandname": drug_name, **common})]:
                    payload, rid = await run.get(API_BASE + endpoint, params)
                    if payload is None:
                        discovery_failed = True
                        continue
                    for row in _records(payload):
                        code = _code(row.get("drug_code"))
                        if not code:
                            raise ValueError("discovery row missing drug_code")
                        if endpoint == "drugproduct/":
                            discovered[code] = row
                        else:
                            discovered.setdefault(code, None)
                        discovered_refs.setdefault(code, []).append(rid)
            codes = list(discovered)
            result["coverage"].update(discovered_product_count=len(codes),
                                      total_candidates=len(codes),
                                      selected_product_count=min(len(codes), max_products),
                                      omitted_product_count=max(0, len(codes) - max_products),
                                      leftover_product_count=max(0, len(codes) - max_products),
                                      truncated=len(codes) > max_products,
                                      discovered_drug_codes=codes, name_search_semantics="explicit_DIN_product_lookup" if din else "contains; not confirmed target identity")
            if not codes:
                result["status"] = "error" if discovery_failed else "not_found"
                result["coverage"]["state"] = "error" if discovery_failed else "query_complete_no_results"
                result["acquisition"]["state"] = result["coverage"]["state"]
                result["note"] = "Only this executed DPD query is described; no inference of non-approval."
                return result
            partial = discovery_failed or len(codes) > max_products
            for code in codes[:max_products]:
                row = discovered[code]
                refs = {"discovery": discovered_refs[code]}
                product = {"drug_code": int(code), "din": None, "brand_name": None, "manufacturer": None,
                           "product_last_update_date": None, "active_ingredients": None, "dosage_forms": None,
                           "routes": None, "regulatory_status": None, "company": None, "company_code": None,
                           "product_monographs": None, "identity": {"state": "candidate", "ingredient_match": "not_reviewed"},
                           "acquisition": {"state": "partial", "level": "official_product_metadata",
                                           "professional_review": "not_performed", "human_approval": "not_performed"},
                           "source_refs": refs, "limitations": []}
                if row is None:
                    payload, rid = await run.get(API_BASE + "drugproduct/", {"id": code, **common})
                    refs["product"] = rid
                    if payload is not None:
                        try:
                            rows = _records(payload)
                        except ValueError:
                            rows = []
                            product["limitations"].append("product_metadata_malformed_response")
                        if len(rows) == 1 and _code(rows[0].get("drug_code")) == code:
                            row = rows[0]
                if row is None:
                    product["limitations"].append("product_metadata_not_acquired")
                    partial = True
                    result["products"].append(product)
                    continue
                product.update(din=row.get("drug_identification_number"), brand_name=row.get("brand_name"),
                               manufacturer=row.get("company_name"), product_last_update_date=row.get("last_update_date"),
                               raw_product_metadata=row)
                if not re.fullmatch(r"[0-9]{8}", str(product["din"])):
                    product["limitations"].append("invalid_or_missing_DIN")
                    partial = True
                    result["products"].append(product)
                    continue
                product["identity"]["product_identifier"] = "official_DPD_DIN_observed"
                for endpoint, field in [("activeingredient/", "active_ingredients"), ("form/", "dosage_forms"),
                                        ("route/", "routes"), ("status/", "regulatory_status")]:
                    payload, rid = await run.get(API_BASE + endpoint, {"id": code, **common})
                    refs[field] = rid
                    if payload is not None:
                        try:
                            rows = _records(payload)
                        except ValueError:
                            rows = []
                            product["limitations"].append(field + "_malformed_response")
                        if rows and all(_code(x.get("drug_code")) == code for x in rows):
                            product[field] = rows
                        else:
                            product["limitations"].append(field + "_missing_or_wrong_join")
                    else:
                        product["limitations"].append(field + "_not_acquired")
                page_url = f"https://health-products.canada.ca/dpd-bdpp/info?lang=eng&code={code}"
                product["source_url"] = page_url
                html, rid = await run.get(page_url, json_result=False)
                refs["product_page"] = rid
                page = None
                if html is not None:
                    try:
                        page = _product_page(html, str(product["din"]), page_url)
                        product["product_monographs"] = page["product_monographs"]
                        product["company_code"] = page["company_code"]
                        product["pm_link_state"] = page["pm_link_state"]
                        product["page_review"] = page["page_review"]
                    except ValueError as error:
                        product["limitations"].append(str(error))
                else:
                    product["limitations"].append("product_page_not_acquired")
                if page and page["company_code"]:
                    payload, rid = await run.get(API_BASE + "company/", {"id": page["company_code"], **common})
                    refs["company"] = rid
                    if payload is not None:
                        try:
                            companies = _records(payload)
                        except ValueError:
                            companies = []
                            product["limitations"].append("company_malformed_response")
                        if len(companies) == 1 and _code(companies[0].get("company_code")) == page["company_code"] and companies[0].get("company_name") == row.get("company_name") == page["company_name"]:
                            product["company"] = companies[0]
                        else:
                            product["limitations"].append("company_join_or_name_mismatch")
                    else:
                        product["limitations"].append("company_details_not_acquired")
                else:
                    product["limitations"].append("company_code_not_observed")
                if any(product[x] is None for x in ("active_ingredients", "dosage_forms", "routes", "regulatory_status", "company", "product_monographs")):
                    partial = True
                if product["limitations"]:
                    partial = True
                else:
                    product["acquisition"]["state"] = "metadata_acquired"
                result["products"].append(product)
            result["status"] = "success"
            result["coverage"]["state"] = "partial" if partial else "executed_query_metadata_acquired"
            result["coverage"]["truncated"] = result["coverage"]["truncated"] or any(x["state"] == "not_requested" for x in run.log)
            result["acquisition"]["state"] = result["coverage"]["state"]
            result["coverage"]["limitations"] = ["DPD name-contains queries do not establish exhaustive market coverage or target ingredient identity.",
                                                       "PM links are discovered only; no full-text extraction, translation, visual or professional review."]
            result["note"] = "Metadata candidates only. Product/status/PM dates remain separate; no BE or reference-product conclusion."
            return result
        except (ValueError, OSError, httpx.HTTPError) as error:
            result["error_detail"] = f"{type(error).__name__}: {error}"
            return result
        finally:
            result["acquisition"]["ended_at"] = _stamp()
            result["acquisition"]["actual_http_requests"] = sum(x["state"] != "not_requested" for x in result["requestLog"])
            result["acquisition"]["raw_responses_saved"] = bool(result["requestLog"]) and all(x.get("raw_response_path") for x in result["requestLog"] if x["state"] != "not_requested")
            if owned_client and client is not None:
                await client.aclose()


def get_source_name() -> str:
    return "Health Canada"


async def query(drug_name: str, **kwargs) -> dict:
    return await HealthCanadaSource().query(drug_name, **kwargs)
