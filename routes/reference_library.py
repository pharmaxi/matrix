"""Read-only clinical reference endpoints; no arbitrary filesystem paths."""
from fastapi import APIRouter, HTTPException, Query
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
        return search_pages(library(), index_path(), q, limit=limit, offset=offset)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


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
