"""WP2-C: isolated, version-bound handoff packages, never production release.

Reuse sealed WP2-A candidates, WP2-B opinions, existing navigation and index.
A completion marker is written last. Verify with an independently retained hash.
No approval provider, runtime switch, network, model, OCR or active-library write.
"""
from __future__ import annotations

import argparse
import html
import importlib.metadata
import importlib.util
import json
import os
import platform
import re
import sqlite3
import sys
from contextlib import closing
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from . import incremental as inc
from . import update_review as review
from . import fulltext
from .catalog import ReferenceLibrary

require = inc.require
ROOT = Path(__file__).resolve().parents[1]
KIND = "matrix-reference-handoff-v1"
STATE = "assembled_pending_authorized_review"
MARKERS = {"release.json", ".release-ready.json"}
INDEX = "derived/reference_index.sqlite"
NOTICE = "待授权复核包，不是正式发布库。技术一致性、文字覆盖、专业支持和批准状态分别判断。"
CODE_PATHS = ("reference_library/release_package.py", "reference_library/catalog.py",
              "reference_library/incremental.py", "reference_library/update_review.py",
              "reference_library/fulltext.py", "reference_library/pdf_worker.py",
              "reference_library/web/update_review.html", "scripts/build_reference_navigation.py")
STYLE = """body{margin:0;background:#f3f6f8;color:#213644;font:16px/1.75 system-ui,\"Microsoft YaHei\",sans-serif}main{max-width:1180px;margin:auto;padding:32px 24px}h1{font-size:28px}h2{font-size:21px}a{color:#145f86}p,li{overflow-wrap:anywhere}table{border-collapse:collapse;width:100%;background:white}th,td{border:1px solid #d6e0e7;padding:10px;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{background:#eaf0f5}.notice{background:#fff6e4;border-left:5px solid #a47a24;padding:16px}.panel{background:white;border:1px solid #d6e0e7;border-radius:8px;padding:22px;margin:20px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere}nav{display:flex;flex-wrap:wrap;gap:16px}details{margin:16px 0}summary{cursor:pointer;font-weight:600}.meta{color:#526978;font-size:14px}a:focus-visible{outline:3px solid #a47a24}code{word-break:break-all}"""


def _json_file(path: Path) -> dict:
    return inc._json(inc._file(path, inc.MAX_JSON))


def _code_hashes() -> dict:
    return {p: inc.digest(inc._file(ROOT / p)) for p in CODE_PATHS}


def _review_files(root: Path, package: dict) -> tuple[dict, dict]:
    """Require an exact, completed WP2-B export; arbitrary HTML is not accepted."""
    ledger = _json_file(root / "review-record.json")
    review.validate_ledger(ledger, package)
    raw_html = inc._file(root / "review.html").decode("utf-8")
    template = review._review_template()
    require(template.count("__REVIEW_DATA__") == 1, "review template marker mismatch")
    left, right = template.split("__REVIEW_DATA__")
    require(raw_html.startswith(left) and raw_html.endswith(right), "review HTML template mismatch")
    embedded = inc._json(raw_html[len(left):-len(right)].encode())
    require(embedded == {"package": package, "ledger": ledger, "summary": review.summarize(ledger,package),
                         "actions": review.ACTIONS, "labels": review.FIELDS}, "review HTML data mismatch")
    require(raw_html == review.render_html(embedded["package"],embedded["ledger"]), "unsafe or changed review HTML")
    expected = {"review.json": inc.encode(package), "review-record.json": inc.encode(ledger),
                "review.md": review.markdown(embedded["package"], embedded["ledger"]).encode(),
                "review.html": raw_html.encode()}
    manifest = {"kind": "reference_update_review_export", "package_sha256": package["package_sha256"],
                "ledger_sha256": ledger["ledger_sha256"],
                "files": {k: inc.digest(v) for k, v in expected.items()},
                "workflow_state": review.STATE, "clinical_approval": False,
                "identity_verified": False, "runtime_switched": False}
    expected["manifest.json"] = expected[".manifest-ready.json"] = inc.encode(manifest)
    hashes = inc.tree_hashes(root)
    require(hashes == {k: inc.digest(v) for k, v in sorted(expected.items())},
            "review export is incomplete, changed or from a different version")
    return ledger, hashes


def prepare(base: Path, bundle: Path, candidate: Path, review_dir: Path) -> dict:
    package = review.snapshot(base, bundle, candidate)
    ledger, review_tree = _review_files(review_dir, package)
    candidate_tree = inc.tree_hashes(candidate)
    result = {"kind": KIND, "state": "planned", "update_id": package["update_id"],
              "binding": package["binding"], "review_package_sha256": package["package_sha256"],
              "ledger_sha256": ledger["ledger_sha256"], "candidate_tree": candidate_tree,
              "review_tree": review_tree, "code_sha256": _code_hashes(),
              "navigation_renderer_version": importlib.metadata.version("markdown-it-py"),
              "review_summary": review.summarize(ledger, package),
              "index_policy": "rebuild_from_sealed_candidate_with_existing_fulltext_module",
              "clinical_approval": False, "identity_verified": False, "runtime_switched": False}
    return review.signed(result, "plan_sha256")


def inspect_index(library: ReferenceLibrary, path: Path) -> dict:
    """Independent structure/identity/count checks; partial extraction stays partial."""
    path = inc._no_links(path)
    require(path.is_file(), "index missing; not a zero-hit result")
    require(not any(Path(str(path)+s).exists() for s in ("-wal", "-shm", "-journal")),
            "unsealed SQLite sidecar")
    statuses = {"pdf_text_present_all_pages", "pdf_text_partial", "web_text_snapshot",
                "text_extracted_layout_unverified", "text_partial_image_formula_unextracted",
                "unsupported_format", "parse_failed"}
    counts = dict.fromkeys(("documents", "pdfs", "pdf_pages", "pdf_pages_with_text",
                           "web_snapshots", "text_units", "units_with_text", "unsupported_formats", "errors"), 0)
    documents, limited = [], []
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON"); db.execute("PRAGMA trusted_schema=OFF")
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "index integrity check failed")
        schema = db.execute("SELECT name,type FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
        require(set(schema) == {("meta", "table"), ("documents", "table"), ("pages", "table")}, "unexpected index schema")
        meta = dict(db.execute("SELECT key,value FROM meta"))
        require(meta.get("corpus_sha256") == library.text_fingerprint and
                meta.get("extraction_sha256") == fulltext.extraction_fingerprint(library), "stale or mismatched index")
        rows = db.execute("SELECT file_id,sha256,status,pages,text_pages,error FROM documents ORDER BY file_id").fetchall()
        require(len(rows) == len(library.files) and {r[0] for r in rows} == set(library.by_id), "index document coverage mismatch")
        require(db.execute("SELECT count(*) FROM pages WHERE file_id NOT IN (SELECT file_id FROM documents)").fetchone()[0] == 0,
                "orphan index pages")
        for fid, sha, status, n, nt, error in rows:
            record = library.by_id[fid]; fmt = record["format"]
            require(sha == record["sha256"] and status in statuses, "index document identity/status mismatch: "+fid)
            units = db.execute("SELECT page,text,normalized,location,method FROM pages WHERE file_id=? ORDER BY page", (fid,)).fetchall()
            require(type(n) is int and type(nt) is int and n == len(units) and nt == sum(bool(u[1].strip()) for u in units),
                    "index per-document counts mismatch: "+fid)
            for number, text, normalized, locator, method in units:
                require(type(number) is int and isinstance(text, str) and normalized == fulltext.fold(text)
                        and isinstance(locator, str) and bool(locator) and isinstance(method, str), "index unit mismatch: "+fid)
            if status in ("unsupported_format", "parse_failed"):
                require(not units, "failed/unsupported record contains index text: "+fid)
            elif fmt == "pdf":
                require(status in {"pdf_text_partial", "pdf_text_present_all_pages"}
                        and [u[0] for u in units] == list(range(1,n+1))
                        and all(u[3] == f"PDF第{u[0]}页" for u in units), "PDF physical locator mismatch: "+fid)
            elif fmt == "html-text":
                # Match Path.read_text universal-newline decoding in the existing indexer.
                # This comparison does not rewrite the sealed source bytes or its hash.
                source_text = inc._file(library.file_path(fid)).decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
                require(status == "web_text_snapshot" and len(units) == 1 and units[0][0] == 0
                        and units[0][1] == source_text, "web snapshot mismatch: "+fid)
            elif fmt in {"doc", "docx"}:
                side = fulltext.read_word_sidecar(library, record)
                require(side is not None and status == side["status"] and
                        [(u[0],u[1],u[3],u[4]) for u in units] ==
                        [(i,u["text"],u["location"],side["method"]) for i,u in enumerate(side["units"],1)],
                        "Word sidecar/locator/status mismatch: "+fid)
            else:
                raise inc.UpdateError("unsupported type promoted to indexed text: "+fid)
            require((status == "parse_failed") == bool(error), "parse failure visibility mismatch: "+fid)
            counts["documents"] += 1; counts["text_units"] += n; counts["units_with_text"] += nt
            counts["unsupported_formats"] += status == "unsupported_format"; counts["errors"] += status == "parse_failed"
            if fmt == "pdf":
                counts["pdfs"] += status != "parse_failed"; counts["pdf_pages"] += n; counts["pdf_pages_with_text"] += nt
            if fmt == "html-text" and n: counts["web_snapshots"] += 1
            reasons = []
            if status in {"parse_failed", "unsupported_format", "pdf_text_partial", "text_partial_image_formula_unextracted"}:
                reasons.append(status)
            if not nt: reasons.append("no_searchable_text")
            if fmt == "pdf" and record.get("pdf_pages") is not None and n != record["pdf_pages"]:
                reasons.append("registered_pdf_page_count_differs")
            if record.get("acquisition_state") == "仅摘要": reasons.append("abstract_only")
            d = {"file_id": fid, "status": status, "units": n, "units_with_text": nt,
                 "error_type": error, "limitations": reasons}
            documents.append(d)
            if reasons: limited.append(d)
        require(json.loads(meta.get("coverage", "null")) == counts, "index aggregate coverage mismatch")
    return {"integrity": "checked", "corpus_sha256": library.text_fingerprint,
            "extraction_sha256": fulltext.extraction_fingerprint(library), "coverage": counts,
            "documents": documents, "limited_documents": limited,
            "text_coverage_state": "indexed_with_limits" if limited else "indexed_text_only_not_semantically_reviewed",
            "ocr_performed": False, "scientific_fulltext_verified": False}


def _shell(title: str, body: str) -> str:
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
            '<title>'+html.escape(title)+'</title><style>'+STYLE+'</style></head><body><main>'+body+'</main></body></html>')


def _markdown_html(source: str) -> str:
    from markdown_it import MarkdownIt
    parser = MarkdownIt("js-default").disable("image")
    tokens = parser.parse(source)
    for token in tokens:
        for child in token.children or []:
            if child.type == "link_open":
                href = child.attrGet("href"); parts = urlsplit(href)
                if not parts.scheme and parts.path.endswith(".md"):
                    child.attrSet("href", parts.path[:-3]+".html"+("#"+parts.fragment if parts.fragment else ""))
    return parser.renderer.render(tokens, parser.options, {})


def navigation(library_root: Path) -> dict[str, bytes]:
    spec = importlib.util.spec_from_file_location("matrix_pack_navigation", ROOT/"scripts/build_reference_navigation.py")
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    original = module.render_navigation(library_root)
    result = {}
    for name, text in original.items():
        if not name.endswith(".md"): continue
        text = text.replace("](../files/", "](../library/files/")
        text = text.replace("](../../docs/EMPLOYEE_LIBRARY_GUIDE.md)", "](../USAGE.md)")
        text = text.replace("](../../docs/REFERENCE_LIBRARY_GAPS_20260930.md)", "](../LIMITS.md)")
        result[name] = text.encode()
        # Only IDs emitted by the existing generator are admitted as HTML.
        pieces = re.split(r'^<a id="(file-[A-Z0-9]+-F\d{3})"></a>\s*$', text, flags=re.M)
        body = ""
        for i, piece in enumerate(pieces):
            body += '<a id="'+piece+'"></a>' if i % 2 else _markdown_html(piece)
        result[name[:-3]+".html"] = _shell("文献导航 · 待授权复核包", '<nav><a href="../OPEN_FIRST.html">返回包状态</a></nav>'+body).encode()
    info = json.loads(original["manifest.json"])
    info["source_pages"] = info.pop("pages")
    info["pages"] = {k: inc.digest(v) for k,v in result.items()}
    info["relocation"] = "existing navigation; links adjusted to sibling sealed library and package help"
    result["manifest.json"] = inc.encode(info)
    return result


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []; self.ids = set()
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            require(attrs["id"] not in self.ids, "duplicate HTML anchor")
            self.ids.add(attrs["id"])
        if tag == "a" and attrs.get("href"): self.links.append(attrs["href"])
        require(tag not in {"iframe", "object", "embed"}, "active embedded content forbidden")


def check_links(root: Path) -> dict:
    """Check static package/navigation links, not external source availability."""
    parsed = {}
    for p in [root/"OPEN_FIRST.html",root/"USAGE.html",root/"LIMITS.html",*(root/"navigation").glob("*.html")]:
        parser = _Links(); parser.feed(inc._file(p).decode()); parsed[p.resolve()] = parser
    internal = external = 0
    for path, parser in parsed.items():
        for link in parser.links:
            parts = urlsplit(link)
            if parts.scheme in {"https", "http"}: external += 1; continue
            require(not parts.scheme and not parts.netloc and not parts.path.startswith("/"), "unsafe package link")
            target = (path.parent/unquote(parts.path)).resolve()
            require(target.is_relative_to(root.resolve()) and target.is_file(), "broken package link: "+link)
            if parts.fragment and target in parsed:
                require(unquote(parts.fragment) in parsed[target].ids, "broken package anchor: "+link)
            internal += 1
    return {"internal_checked": internal, "external_not_checked": external}


def _support_pages(plan: dict, package: dict, index: dict) -> dict[str, bytes]:
    summary = plan["review_summary"]; n = package["counts"]; counts = index["coverage"]
    usage = ("# 待发布包查阅说明\n\n"+NOTICE+"\n\n"
             "先打开 OPEN_FIRST.html，再按业务或原目录查原件；本包不启动共享服务。\n\n"
             "library/保留候选库原样，navigation/是同一候选生成的导航，derived/保存新建全文索引与覆盖记录。"
             "review/是本次封存的复核意见快照，不是中央最新意见库。外部意见变化后必须重建新包。\n\n"
             "阅读时可填表并导出意见，但不要保存进包内；任何新增/修改文件都会使原包校验失败。"
             "原目录、失败获取和提取审计仍在library/中。旧提取缺口不会因为本次建索引而自动关闭。\n\n"
             "维护人员必须用在包外交接的完整release.json SHA256核验。校验摘要不是电子签名，"
             "身份、专业复核、目标用途和正式发布权限尚未接入。不要修改环境变量或切换正式库。\n")
    lines = ["# 检索覆盖及继承限制", "", NOTICE, "",
             "PDF空文字页不一定缺少实质正文；这里只报告本次提取结果，不关闭历史缺口。", "",
             "## 本次索引", "", "| 指标 | 数量 |", "|---|---|"]
    labels = {"documents":"文档记录", "pdf_pages":"PDF物理页", "pdf_pages_with_text":"PDF有文字页",
              "text_units":"全部文字单元", "units_with_text":"非空文字单元", "web_snapshots":"网页快照",
              "unsupported_formats":"未支持格式", "errors":"解析失败", "pdfs":"已解析PDF文档"}
    lines += ["| "+labels[k]+" | "+str(v)+" |" for k,v in counts.items()]
    lines += ["", "## 需要留意的文件", "", "| 文件记录 | 提取状态 | 非空/总单元 | 限制（不得忽略） |", "|---|---|---|---|"]
    for i,d in enumerate(index["documents"]):
        if not d["limitations"]: continue
        target = "navigation/files-"+f"{i//50+1:02d}"+".md#file-"+d["file_id"]
        lines.append("| ["+d["file_id"]+"]("+target+") | "+review._md(d["status"])+" | "+
                     str(d["units_with_text"])+"/"+str(d["units"])+" | "+review._md(d["limitations"])+" |")
    if not index["limited_documents"]: lines += ["", "本次未检测到上述机器提取限制，但仍未完成科学全文完整性审签。"]
    lines += ["", "## 原有未关闭事项", "", "| 编号 | 问题 | 登记状态 | 下一步 |", "|---|---|---|---|"]
    for row in package["inherited_limits"]["unclosed_items"]:
        lines.append("| "+" | ".join(review._md(row.get(k)) for k in ("id","title","state","next_action"))+" |")
    inherited_reviews = package["inherited_limits"].get("prior_update_reviews", [])
    lines += ["", "## 既往更新批次的复核记录缺口", ""]
    if inherited_reviews:
        lines += ["旧复核记录未随本包取得，状态未知 / 待核；本批次零阻塞不表示整库未关闭意见为零。", "",
                  "| 更新批次 | 原目录登记状态 | 旧意见记录 | 下一步 |", "|---|---|---|---|"]
        for row in inherited_reviews:
            lines.append("| "+" | ".join(review._md(row.get(k)) for k in
                         ("update_id", "registered_review_state", "review_record_state", "next_action"))+" |")
    else:
        lines += ["基线目录未登记既往增量批次；不据此证明不存在其他外部复核记录。"]
    for key,title in (("retrieval_attempts","历史获取记录（未重新联网检查）"),("chinese_audit","中文核验登记（未重新确认）")):
        lines += ["", "## "+title, ""]
        for row in package["inherited_limits"][key]: lines += [review._md(row), ""]
    limitations = "\n".join(lines)+"\n"
    body = '<h1>Matrix · 文献库待发布包</h1><p class="meta">下列内容为生成时快照；打开此页不执行实时校验。使用前由维护人员核验整包摘要。</p><p class="notice"><strong>尚未授权发布 · 不切换现有库</strong><br>'+NOTICE+'</p>'
    body += '<section class="panel"><h2>本包对应哪一次更新</h2><p>批次：'+html.escape(plan["update_id"])+f'</p><p>文件记录：{n["before_files"]} → {n["after_files"]}；原记录修改 {n["old_records_changed"]} 条。</p>'
    body += '<p class="meta">候选目录 SHA256：'+plan["binding"]["candidate_catalog_sha256"]+'</p><p class="meta">复核意见 SHA256：'+plan["ledger_sha256"]+'</p></section>'
    body += '<section class="panel"><h2>现在从哪里看</h2><nav><a href="navigation/README.html">按分类查资料</a><a href="navigation/directories.html">按原文件夹查资料</a><a href="review/review.html">查看及填写复核意见</a><a href="LIMITS.html">查看覆盖与缺口</a><a href="USAGE.html">使用说明</a></nav></section>'
    body += '<section class="panel"><h2>本批次复核进度，不是整库批准率</h2><table><tr><th>本批未复核对象</th><th>本批含阻塞意见的对象</th><th>本批存在分歧的对象</th><th>本批历史意见</th></tr>'
    body += '<tr>'+''.join('<td>'+str(x)+'</td>' for x in (len(summary["unreviewed_subjects"]),len(summary["blocking_subjects"]),len(summary["conflicting_subjects"]),summary["total_history_events"]))+'</tr></table><p>即使全部建议纳入，也不等于授权、专业审签或指南现行性确认。</p></section>'
    if inherited_reviews:
        body += '<p class="notice"><strong>基线含 '+str(len(inherited_reviews))+' 个既往更新批次，旧复核记录未取得。</strong><br>批次：'+html.escape('、'.join(str(r["update_id"]) for r in inherited_reviews))+ '。旧意见及未关闭状态未知 / 待核；本批次零阻塞不能认定整库意见已关闭。请先取得并核对历史记录。</p>'
    originals = {}
    for subject in package["subjects"]:
        if subject["kind"] == "file":
            row = subject["data"]["record"]; originals[row["file_id"]] = row
        elif subject["kind"] == "relation":
            for key in ("old_record", "new_record"):
                row = subject["data"][key]; originals[row["file_id"]] = row
    body += '<section class="panel"><h2>本批次复核涉及的原件</h2><p>先打开对应原件，再到复核工作页填写依据；新旧关系涉及的文件均在下表，避免按哈希文件名查找。</p><table><tr><th>文件ID</th><th>题名 / 原文件名</th><th>本包原件</th></tr>'
    for fid, row in sorted(originals.items()):
        body += '<tr><td>'+html.escape(fid)+'</td><td>'+html.escape(row["title"])+'<br>'+html.escape(row["original_filename"])+'</td><td><a target="_blank" rel="noopener" href="library/'+quote(row["asset_path"],safe="/")+'">打开原件</a></td></tr>'
    body += '</table></section>'
    body += '<section class="panel"><h2>本次索引实际覆盖</h2><p>'+f'登记文档 {counts["documents"]}；文字单元 {counts["text_units"]}；PDF有文字页 {counts["pdf_pages_with_text"]}/{counts["pdf_pages"]}。'+ '</p><p>'+f'解析失败 {counts["errors"]}；未支持格式 {counts["unsupported_formats"]}；有限制文档 {len(index["limited_documents"])}。'+'</p><p>未进行OCR、图表公式校勘、医学翻译或专业完整性审签。只有摘要的资料仍是摘要。</p></section>'
    result = {"OPEN_FIRST.html": _shell("Matrix 文献库待发布包",body).encode(), "USAGE.md": usage.encode(), "LIMITS.md": limitations.encode()}
    for name in ("USAGE", "LIMITS"):
        result[name+".html"] = _shell(name, '<nav><a href="OPEN_FIRST.html">返回包状态</a></nav>'+_markdown_html(result[name+".md"].decode())).encode()
    handoff = {"kind": "authorization_handoff_request", "state": "awaiting_external_authorized_review",
               "binding": plan["binding"], "ledger_sha256": plan["ledger_sha256"],
               "review_summary": summary, "index_limitations": len(index["limited_documents"]),
               "inherited_review_records": inherited_reviews,
               "authorization_provider": "not_configured", "authorized": False,
               "clinical_approval": False, "runtime_switched": False,
               "required_external_checks": ["authenticated reviewer authority", "intended use and residual risks", "scientific/version applicability", "controlled deployment and rollback"]}
    if inherited_reviews:
        handoff["required_external_checks"].append("obtain and reconcile prior update review ledgers and unresolved opinions")
    result["authorization-request.json"] = inc.encode(handoff)
    return result


def _verify_payload(root: Path, manifest: dict) -> dict:
    require(manifest["kind"] == KIND and manifest["state"] == STATE, "invalid handoff state")
    for k in ("authorized", "clinical_approval", "identity_verified", "runtime_switched"):
        require(manifest[k] is False, "package cannot approve or switch: "+k)
    plan = manifest["plan"]
    require(review.signed({k:v for k,v in plan.items() if k != "plan_sha256"}, "plan_sha256") == plan, "plan digest mismatch")
    require(plan["code_sha256"] == _code_hashes() and plan["navigation_renderer_version"] == importlib.metadata.version("markdown-it-py"), "verification toolchain changed; use recorded version")
    tree = inc.tree_hashes(root)
    for name in MARKERS: tree.pop(name,None)
    require(tree == manifest["files"], "package file tree changed or incomplete")
    library_root = root/"library"
    require(inc.tree_hashes(library_root) == plan["candidate_tree"], "sealed candidate changed")
    receipt = _json_file(library_root/"update_receipts"/(plan["update_id"]+".json"))
    inc.verify_candidate(library_root,receipt["plan"])
    require(receipt["plan"]["plan_sha256"] == plan["binding"]["plan_sha256"], "candidate plan binding differs")
    require(inc.digest(inc._file(library_root/"catalog.json")) == plan["binding"]["candidate_catalog_sha256"], "catalog binding differs")
    package = _json_file(root/"review/review.json")
    require(review.signed({k:v for k,v in package.items() if k != "package_sha256"},"package_sha256") == package
            and package["package_sha256"] == plan["review_package_sha256"] and package["binding"] == plan["binding"], "review package binding differs")
    ledger, review_tree = _review_files(root/"review",package)
    require(review_tree == plan["review_tree"] and ledger["ledger_sha256"] == plan["ledger_sha256"]
            and review.summarize(ledger,package) == plan["review_summary"], "review ledger changed")
    library = ReferenceLibrary(library_root)
    index = inspect_index(library,root/INDEX)
    require(_json_file(root/"derived/coverage.json") == index and manifest["index"] == index, "coverage report differs")
    expected_nav = navigation(library_root)
    require(inc.tree_hashes(root/"navigation") == {k:inc.digest(v) for k,v in sorted(expected_nav.items())}, "navigation version/content mismatch")
    for name, data in _support_pages(plan,package,index).items():
        require(inc._file(root/name) == data, "support page/request differs: "+name)
    links = check_links(root)
    require(manifest["links"] == links, "link check differs")
    final_tree = inc.tree_hashes(root)
    for name in MARKERS: final_tree.pop(name, None)
    require(final_tree == manifest["files"], "package changed during verification")
    return {"state": "consistent_pending_authorized_review", "files": len(tree),
            "documents": len(library.files), "review_summary": plan["review_summary"],
            "index_coverage": index["coverage"], "limited_documents": len(index["limited_documents"]),
            "internal_links_checked": links["internal_checked"], "authorized": False, "runtime_switched": False}


def verify(root: Path, expected_manifest_sha256: str) -> dict:
    root = inc._no_links(root)
    expected = inc._hash(expected_manifest_sha256,"external release manifest")
    raw = inc._file(root/"release.json",inc.MAX_JSON)
    require(inc.digest(raw) == expected, "release manifest differs from externally retained SHA256")
    require(inc._file(root/".release-ready.json",inc.MAX_JSON) == raw, "completion marker mismatch")
    result = _verify_payload(root,inc._json(raw))
    require(inc._file(root/"release.json") == raw, "manifest changed during verification")
    return {**result,"manifest_sha256":expected}


def build(base: Path, bundle: Path, candidate: Path, review_dir: Path, output: Path, expected_plan_sha256: str) -> dict:
    plan = prepare(base,bundle,candidate,review_dir)
    require(plan["plan_sha256"] == inc._hash(expected_plan_sha256,"handoff plan"), "handoff plan changed; preview again")
    output = inc._no_links(output)
    for path in (base,bundle.parent,candidate,review_dir):
        path = inc._no_links(path)
        require(not output.is_relative_to(path) and not path.is_relative_to(output), "handoff output overlaps immutable input")
    require(output.parent.is_dir(), "handoff output parent missing")
    output.mkdir(mode=0o700,exist_ok=False)  # Reserve exclusively; do not auto-delete failures.
    for source, prefix, hashes in ((candidate,"library",plan["candidate_tree"]),(review_dir,"review",plan["review_tree"])):
        for relative, sha in hashes.items(): inc._copy_verified(source/relative, output/prefix/relative, sha)
    library = ReferenceLibrary(output/"library")
    for name, data in navigation(library.root).items(): inc._write_new(output/"navigation"/name,data)
    fulltext.build_index(library,output/INDEX)
    index = inspect_index(library,output/INDEX)
    inc._write_new(output/"derived/coverage.json",inc.encode(index))
    package = _json_file(output/"review/review.json")
    for name, data in _support_pages(plan,package,index).items(): inc._write_new(output/name,data)
    require(prepare(base,bundle,candidate,review_dir) == plan, "inputs changed during package build; do not release")
    manifest = {"kind": KIND, "state": STATE, "plan": plan, "files": inc.tree_hashes(output),
                "index": index, "links": check_links(output), "authorized": False, "clinical_approval": False,
                "identity_verified": False, "runtime_switched": False,
                "environment": {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
                    "pypdfium2": importlib.metadata.version("pypdfium2")}}
    _verify_payload(output,manifest)
    raw = inc.encode(manifest); require(len(raw) <= inc.MAX_JSON, "handoff manifest exceeds limit")
    inc._write_new(output/".release-ready.json",raw)
    os.link(output/".release-ready.json",output/"release.json")  # Last action, no overwrite/fallback.
    return {"state":STATE,"manifest_sha256":inc.digest(raw),"plan_sha256":plan["plan_sha256"],
            "documents":index["coverage"]["documents"],"limited_documents":len(index["limited_documents"]),
            "authorized":False,"runtime_switched":False}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__); p.add_argument("command",choices=("plan","build","verify"))
    for name in ("base","bundle","candidate","review","output"): p.add_argument("--"+name,type=Path)
    p.add_argument("--expected-plan-sha256");p.add_argument("--expected-manifest-sha256")
    a = p.parse_args(argv)
    try:
        if a.command == "verify":
            require(a.output is not None and a.expected_manifest_sha256 is not None and
                    not any((a.base,a.bundle,a.candidate,a.review,a.expected_plan_sha256)), "verify requires only output and external manifest SHA256")
            result = verify(a.output,a.expected_manifest_sha256)
        else:
            require(all((a.base,a.bundle,a.candidate,a.review)) and a.expected_manifest_sha256 is None, "explicit base/bundle/candidate/review required")
            if a.command == "plan":
                require(a.output is None and a.expected_plan_sha256 is None, "plan is read-only")
                result = prepare(a.base,a.bundle,a.candidate,a.review)
            else:
                require(a.output is not None and a.expected_plan_sha256 is not None, "build requires new output and plan SHA256")
                result = build(a.base,a.bundle,a.candidate,a.review,a.output,a.expected_plan_sha256)
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error) as exc:
        print(json.dumps({"state":"failed","error_type":type(exc).__name__,"error":str(exc),
                          "authorized":False,"runtime_switched":False},ensure_ascii=False),file=sys.stderr);return 2


if __name__ == "__main__":
    sys.exit(main())
