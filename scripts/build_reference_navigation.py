"""Build deterministic employee navigation; never modify catalog or originals.

Run from a checked-out candidate: python scripts/build_reference_navigation.py
Only reference_data/browse is generated. No network, OCR or medical inference.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import sys
import tempfile
from collections import defaultdict
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from reference_library.catalog import ReferenceLibrary, original_library_path

NOTICE = "本页仅转录目录登记信息，不代表现行法规核验、完整提取、专业审签或项目适用性确认。"
MARKER = "matrix-employee-navigation-v1"


def text(value) -> str:
    value = " ".join(str(value if value not in (None, "") else "未登记").split())
    value = html.escape(value, quote=False)
    return re.sub(r"([\\`*_{}\[\]()#+.!|])", r"\\\1", value)


def source_link(value) -> str:
    value = str(value or "")
    try:
        parsed = urlsplit(value)
    except ValueError:
        return "来源链接未登记或格式待核"
    if (parsed.scheme not in {"http", "https"} or not parsed.netloc
            or parsed.username or parsed.password
            or any(ord(c) < 32 for c in value)):
        return "来源链接未登记或格式待核"
    return "[原始发布来源](" + quote(value, safe=":/?=&%#@+-_.~") + ")"


def render_navigation(root: Path, *, verify_assets: bool = True) -> dict[str, str]:
    library = ReferenceLibrary(root)
    rows = sorted(library.files, key=lambda r: r["file_id"])
    topics = library.data["topics"]
    topic_ids = [str(t["key"]) for t in topics]
    if (len(set(topic_ids)) != len(topic_ids)
            or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", k) for k in topic_ids)):
        raise ValueError("Invalid or duplicate topic IDs")
    pages: dict[str, str] = {}
    targets = []
    cards = {}
    for i, row in enumerate(rows):
        fid = row["file_id"]
        if not re.fullmatch(r"[A-Z0-9]+-F\d{3}", fid):
            raise ValueError("Invalid file ID: " + str(fid))
        if row["source_id"] not in library.sources:
            raise ValueError("Unknown source: " + fid)
        if any(t not in topic_ids for t in row["topic_ids"]):
            raise ValueError("Unknown topic: " + fid)
        library.file_path(fid, verify=verify_assets)
        if not re.fullmatch(r"files/[a-f0-9]{64}\.[a-z0-9]+", row["asset_path"]):
            raise ValueError("Invalid content-addressed asset path: " + fid)
        if Path(row["asset_path"]).stem != row["sha256"]:
            raise ValueError("Asset name and SHA256 differ: " + fid)
        cards[fid] = f"files-{i // 50 + 1:02d}.md#file-{fid}"
        targets.append({"file_id": fid, "asset_path": row["asset_path"], "sha256": row["sha256"]})

    def head(title):
        return ["# " + title, "", "[资料库首页](README.md) · [员工操作说明](../../docs/EMPLOYEE_LIBRARY_GUIDE.md)",
                "", "> " + NOTICE, "", "目录版本：" + text(library.data["catalog_version"]) +
                "；目录SHA256：`" + library.fingerprint + "`。", ""]

    def index_entry(row):
        return ("- [" + text(row["file_id"] + " · " + row["title"]) + "](" + cards[row["file_id"]] +
                ") — 原名：" + text(row.get("original_filename")) +
                "；版次：" + text(row.get("file_version")))

    for start in range(0, len(rows), 50):
        lines = head(f"全文件记录 {start + 1}—{min(start + 50, len(rows))} / {len(rows)}")
        for row in rows[start:start + 50]:
            fid = row["file_id"]
            lines += [f'<a id="file-{fid}"></a>', "", "## " + text(fid + " · " + row["title"]), "",
                      "**[打开原件](../" + quote(row["asset_path"], safe="/") + ")** · " + source_link(row.get("source_url")), "",
                      "| 字段 | 目录登记内容 |", "|---|---|"]
            fields = [("原始文件名", row.get("original_filename")),
                      ("原分类路径", original_library_path(row.get("original_relative_path"))),
                      ("业务主题", "、".join(row.get("topics", []))),
                      ("发布机构 / 地区", str(row.get("publisher", "")) + " / " + str(row.get("publishing_jurisdiction", ""))),
                      ("语言 / 文件角色", str(row.get("language", "")) + " / " + str(row.get("role", ""))),
                      ("文件版次", row.get("file_version")), ("目录登记状态（不是本次确认）", row.get("file_status")),
                      ("获取状态", row.get("acquisition_state")), ("中文身份", row.get("chinese_status")),
                      ("来源核查日期 / 范围", str(row.get("source_check_recorded_on", "")) + " / " + str(row.get("source_check_scope", ""))),
                      ("原件SHA256", row["sha256"])]
            lines += ["| " + label + " | " + text(value) + " |" for label, value in fields]
            lines += ["", "提取范围请结合[缺口台账](../../docs/REFERENCE_LIBRARY_GAPS_20260930.md)与实际正文检索状态核查。", ""]
        pages[f"files-{start // 50 + 1:02d}.md"] = "\n".join(lines) + "\n"

    for topic in topics:
        subset = [r for r in rows if topic["key"] in r["topic_ids"]]
        pages["topic-" + topic["key"] + ".md"] = "\n".join(
            head("按业务查阅：" + text(topic["name"])) +
            [f"本主题 {len(subset)} 条文件记录；一份文件可以属于多个主题。", ""] +
            [index_entry(r) for r in subset]) + "\n"

    for filename, label, key in [("directories.md", "按原目录查阅", "original_relative_path"),
                                  ("regions.md", "按发布地区查阅", "publishing_jurisdiction")]:
        groups = defaultdict(list)
        for row in rows:
            value = (str(PurePosixPath(original_library_path(row.get(key)) or ".").parent)
                     if key == "original_relative_path" else row.get(key, "未登记"))
            groups[value].append(row)
        lines = head(label)
        for name, subset in sorted(groups.items()):
            lines += ["## " + text(name) + f"（{len(subset)}条）", ""]
            lines += [index_entry(r) for r in subset] + [""]
        pages[filename] = "\n".join(lines) + "\n"

    lines = head("获取、版本与提取待核事项")
    for gap in library.data.get("unclosed_items", []):
        lines += ["## " + text(gap.get("id", "")) + " · " + text(gap.get("title")),
                  "", "登记状态：" + text(gap.get("state")), "",
                  "下一步：" + text(gap.get("next_action")), ""]
    lines += ["[Word/公式及PDF提取缺口](../../docs/REFERENCE_LIBRARY_GAPS_20260930.md)",
              "", "仅展示既有台账，不自动关闭任何事项。", ""]
    pages["gaps.md"] = "\n".join(lines)
    lines = head("Matrix 文献与指导原则库 · 员工入口")
    lines += [f"收录 {len(library.sources)} 个资料条目、{len(rows)} 条文件记录、"
              f"{len({r['sha256'] for r in rows})} 份去重原件。不是现行指南全集。", "",
              "**先选业务分类，或按原来的文件夹找资料。点击文件题名后，再点击“打开原件”。**", "",
              "[按原目录查阅](directories.md) · [按发布地区查阅](regions.md) · [待核事项](gaps.md)", "",
              "## 按业务分类", ""]
    for topic in topics:
        lines.append("- [" + text(topic["key"] + " " + topic["name"]) + "](topic-" + topic["key"] + ".md)")
    lines += ["", "## 全文件记录（每页最多50条）", ""]
    lines += [f"- [第 {i // 50 + 1} 页：{i+1}—{min(i+50,len(rows))}](files-{i // 50 + 1:02d}.md)"
              for i in range(0, len(rows), 50)]
    lines += ["", "GitHub页面内可用 Ctrl+F 查当前页；代码搜索不等于本库全文搜索。",
              "登记名、原文件名或原目录检索请使用已配置的本机 /library 页面；PDF/Word正文需另建索引。",
              "没有服务地址时，不要把GitHub地址加上 /library；先看员工操作说明。", ""]
    pages["README.md"] = "\n".join(lines)
    if any(len(v.encode()) >= 330 * 1024 for v in pages.values()):
        raise ValueError("Navigation page exceeds safe size; split before publication")
    manifest = {"generator": MARKER, "catalog_sha256": library.fingerprint,
                "catalog_version": library.data["catalog_version"], "file_records": len(rows),
                "unique_assets": len({r["sha256"] for r in rows}), "assets_verified": verify_assets,
                "clinical_approval": False, "targets": targets,
                "pages": {k: hashlib.sha256(v.encode()).hexdigest() for k, v in sorted(pages.items())}}
    pages["manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    return pages


def build(root: Path, *, check: bool = False) -> dict:
    root = root.resolve()
    destination = root / "browse"
    pages = render_navigation(root)
    if destination.is_symlink():
        raise ValueError("Navigation destination must not be a symlink")
    if check:
        if not destination.is_dir():
            raise ValueError("Navigation has not been generated")
        actual = {p.name: p.read_text(encoding="utf-8") for p in destination.iterdir() if p.is_file() and not p.is_symlink()}
        if actual != pages or any(p.is_symlink() or p.is_dir() for p in destination.iterdir()):
            raise ValueError("Navigation is stale or contains unexpected files")
    else:
        if destination.exists():
            old = json.loads((destination / "manifest.json").read_text(encoding="utf-8"))
            allowed = set(old.get("pages", {})) | {"manifest.json"}
            if (old.get("generator") != MARKER or {p.name for p in destination.iterdir()} != allowed
                    or any(p.is_symlink() or not p.is_file() for p in destination.iterdir())):
                raise ValueError("Refuse to replace an unmanaged navigation directory")
        temporary = Path(tempfile.mkdtemp(prefix=".browse-building-", dir=root))
        backup = root / ".browse-previous"
        if backup.exists() or backup.is_symlink():
            shutil.rmtree(temporary)
            raise ValueError("Previous navigation backup exists; inspect before retry")
        try:
            for name, value in pages.items():
                (temporary / name).write_text(value, encoding="utf-8", newline="\n")
            if destination.exists():
                destination.rename(backup)
            try:
                temporary.rename(destination)
            except BaseException:
                if backup.exists():
                    backup.rename(destination)
                raise
            if backup.exists():
                shutil.rmtree(backup)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
    manifest = json.loads(pages["manifest.json"])
    return {k: manifest[k] for k in ("file_records", "unique_assets", "catalog_sha256", "assets_verified", "clinical_approval")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=REPO / "reference_data")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build(args.root, check=args.check), ensure_ascii=False, indent=2))
