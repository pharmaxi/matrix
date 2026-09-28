import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from .catalog import get_library
from .fulltext import build_index, search_pages


def index_path():
    return Path(os.environ.get("MATRIX_REFERENCE_INDEX", str(Path(__file__).resolve().parents[1] / "data/reference_index.sqlite"))).resolve()


def main():
    parser = argparse.ArgumentParser(description="临床参考资料：登记检索、原文件校验和可选正文索引")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("stats", "verify", "index"):
        sub.add_parser(name)
    serve = sub.add_parser("serve")
    serve.add_argument("--port", type=int, default=18766)
    search = sub.add_parser("search")
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--topic", default="")
    search.add_argument("--language", default="")
    search.add_argument("--jurisdiction", default="")
    search.add_argument("--fulltext", action="store_true")
    search.add_argument("--limit", type=int, default=20)
    search.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()
    library = get_library()
    if args.command == "serve":
        import uvicorn
        from fastapi import FastAPI
        from routes.reference_library import router
        app = FastAPI(title="PharmaIntel 临床参考资料库")
        app.include_router(router)
        uvicorn.run(app, host="127.0.0.1", port=args.port)
        return
    if args.command == "stats":
        result = library.stats()
    elif args.command == "index":
        result = build_index(library, index_path(), progress=lambda fid: print(fid, file=sys.stderr, flush=True))
    elif args.command == "verify":
        failures = []
        for row in library.files:
            try:
                library.file_path(row["file_id"], verify=True)
            except (ValueError, OSError) as exc:
                failures.append({"file_id": row["file_id"], "error": str(exc)})
        result = {"checked": len(library.files), "passed": not failures, "failures": failures}
    elif args.fulltext:
        if args.topic or args.language or args.jurisdiction:
            parser.error("正文检索当前不支持这些过滤条件；请使用登记检索或仅输入正文查询词")
        result = search_pages(library, index_path(), args.query, limit=args.limit, offset=args.offset)
    else:
        result = library.search(args.query, topic=args.topic, language=args.language,
                                jurisdiction=args.jurisdiction, limit=args.limit, offset=args.offset)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.command == "verify" and not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
