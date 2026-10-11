"""Token-free links to registered originals at an operator-selected Git commit.

Link construction makes no network request and does not authenticate a user,
confirm a remote file, or promote guideline currency/applicability.
"""
from __future__ import annotations

import os
import re
from pathlib import PurePosixPath
from typing import Mapping
from urllib.parse import quote

ACCESS_NOTE = ("GitHub原件链接固定到指定提交；若仓库为私有，须在浏览器登录有读取权限的GitHub账号。"
               "链接生成不代表远端原体已核验、现行有效或适用于项目；登录或权限导致的404不能当作指南不存在。")


def github_context(environ: Mapping[str, str] | None = None) -> dict:
    env = os.environ if environ is None else environ
    repository = env.get("MATRIX_REFERENCE_GITHUB_REPOSITORY", "").strip()
    ref = env.get("MATRIX_REFERENCE_GITHUB_REF", "").strip()
    base = {"status": "not_configured", "remote_file_verification": "not_checked",
            "access_note": ACCESS_NOTE}
    if not repository and not ref:
        return base
    if (not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", repository)
            or not re.fullmatch(r"[0-9a-fA-F]{40}", ref)):
        return {**base, "status": "configuration_invalid",
                "note": "GitHub原件配置须为owner/repository及完整40位提交SHA；不能使用分支名或带凭据的URL。"}
    return {**base, "status": "configured_link_only", "repository": repository,
            "ref": ref.lower()}


def checked_asset_path(value: str) -> str:
    """Accept only the exact registered files-relative path, never a URL/path hint."""
    if not isinstance(value, str) or not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("Invalid registered asset path")
    if any(c in value for c in "\\:?#%"):
        raise ValueError("Invalid registered asset path")
    path = PurePosixPath(value)
    if (path.is_absolute() or str(path) != value or len(path.parts) < 2
            or path.parts[0] != "files" or any(p in (".", "..") for p in path.parts)):
        raise ValueError("Asset must be an exact registered files-relative path")
    return value


def github_fields(row: dict, context: dict | None = None) -> dict:
    context = github_context() if context is None else context
    fields = {"github_original_href": None, "github_link_status": context["status"],
              "github_file_verification": "not_checked"}
    if context["status"] != "configured_link_only":
        return fields
    try:
        asset = checked_asset_path(row.get("asset_path"))
    except ValueError:
        return {**fields, "github_link_status": "registered_path_invalid"}
    # No filename inference and no token-bearing raw/download URL. GitHub's blob
    # view opens PDF/Office files and offers the original download to authorized users.
    return {**fields, "github_original_href": "https://github.com/" + context["repository"]
            + "/blob/" + context["ref"] + "/reference_data/" + quote(asset, safe="/")}
