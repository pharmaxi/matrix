"""Read-only clinical reference endpoints; no arbitrary filesystem paths."""
import os

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pathlib import Path

from reference_library import get_library
from reference_library.__main__ import index_path
from reference_library.fulltext import search_pages

router = APIRouter(tags=["reference-library"])


def library():
    try:
        return get_library()
    except (OSError, ValueError, KeyError, TypeError):
        raise HTTPException(503, "资料库不可用；请核对目录配置与清单")


def _original_links(catalog, result):
    """Enrich existing engine results; never substitute a GitHub search engine."""
    for item in result.get("items", []):
        row = catalog.by_id.get(item.get("file_id"))
        if row is None:
            continue
        record = catalog.public_record(row)
        for key in ("github_original_href", "github_link_status", "github_file_verification",
                    "local_file_available", "local_file_integrity"):
            item[key] = record[key]
    return result


@router.get("/library", include_in_schema=False)
def library_page():
    return FileResponse(Path(__file__).resolve().parents[1] / "reference_library/web/index.html")


@router.get("/api/library")
def library_stats():
    return library().stats()


@router.get("/api/library/search")
def library_search(q: str = Query("", max_length=200), topic: str = "", language: str = "",
                   jurisdiction: str = "", kind: str = "", limit: int = Query(20, ge=1, le=100),
                   offset: int = Query(0, ge=0)):
    return library().search(q, topic=topic, language=language, jurisdiction=jurisdiction,
                            kind=kind, limit=limit, offset=offset)


@router.get("/api/library/fulltext")
def library_fulltext(q: str = Query(..., min_length=1, max_length=200),
                     limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    try:
        catalog = library()
        return _original_links(catalog, search_pages(catalog, index_path(), q, limit=limit, offset=offset))
    except ValueError as exc:
        raise HTTPException(422, str(exc))


def _candidate_settings():
    """Operator configuration only; never accept a path from an HTTP caller."""
    bundle = os.environ.get("MATRIX_REFERENCE_CANDIDATE_BUNDLE", "").strip()
    index = os.environ.get("MATRIX_REFERENCE_CANDIDATE_INDEX", "").strip()
    if not bundle and not index:
        return None
    if not bundle or not index or Path(index).resolve() == index_path():
        raise HTTPException(503, "候选视图配置不完整或使用了默认索引；请由维护人员核对。")
    return Path(bundle), Path(index)


def _candidate_query(q, limit, offset):
    settings = _candidate_settings()
    if settings is None:
        return {"status": "not_configured", "scope": "explicit_candidate_extracted_text", "items": [],
                "note": "本服务未配置独立候选包和索引；默认目录与已提取正文仍可分别查阅。"}
    bundle, index = settings
    try:
        catalog = library()
        result = search_pages(catalog, index, q, limit=limit, offset=offset, extraction_bundle=bundle)
        if result['status'] == 'not_indexed':
            # The generic fulltext early exit describes the default index.
            # Preserve this explicitly selected view and its repair boundary.
            return {"status": "not_indexed", "scope": "explicit_candidate_extracted_text", "items": [],
                    "note": "候选包对应的独立索引尚未取得；请由维护人员核对或生成该包的独立候选索引。默认正文索引不能代替候选索引。"}
        return _original_links(catalog, result)
    except (OSError, ValueError, KeyError, TypeError):
        raise HTTPException(503, "候选视图不可用；请核对包、索引与登记原件，不能按无命中处理。")


@router.get("/api/library/candidates/status")
def library_candidate_status(request: Request):
    if request.query_params:
        raise HTTPException(422, "候选状态不接受文件路径或其他查询参数。")
    # Reuse the original package/index checks; a successful empty search is not
    # a substitute for source, manifest or SQLite validation.
    result = _candidate_query("__matrix_candidate_state_probe__", 1, 0)
    ready = result["status"] in ("success", "not_found")
    return {"status": "ready" if ready else result["status"], "ready": ready,
            "scope": "explicit_candidate_extracted_text", "coverage": result.get("coverage"),
            "manifest_sha256": result.get("manifest_sha256"),
            "candidate_fingerprint": result.get("candidate_fingerprint"),
            "human_approved": False, "note": result["note"]}


@router.get("/api/library/candidates/search")
def library_candidate_search(request: Request, q: str = Query(..., min_length=1, max_length=200),
                             limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    if set(request.query_params) - {"q", "limit", "offset"}:
        raise HTTPException(422, "候选检索仅接受关键词和分页；文件路径及目录筛选不得从请求指定。")
    if not q.strip():
        raise HTTPException(422, "请输入候选文字检索关键词。")
    return _candidate_query(q, limit, offset)


@router.get("/api/library/files/{file_id}")
def library_file(file_id: str):
    catalog = library()
    try:
        path = catalog.file_path(file_id, verify=True)
    except (KeyError, FileNotFoundError):
        raise HTTPException(404, "文件未登记或当前不可用")
    except ValueError:
        raise HTTPException(409, "文件路径或校验值与登记不符")
    return FileResponse(path, filename=catalog.by_id[file_id]["original_filename"], content_disposition_type="inline")
