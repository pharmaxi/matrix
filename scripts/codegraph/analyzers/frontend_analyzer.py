"""
前端组件分析器
===============
使用正则表达式解析 .ts / .tsx 文件的 import 语句，提取组件间依赖关系。

支持的 import 模式：
  - import X from 'path'
  - import { X, Y } from 'path'
  - import 'path'
  - import X, { Y } from 'path'
  - export ... from 'path'
  - import type { X } from 'path'

路径解析：
  - 相对路径（./ ../）→ 解析为实际文件路径
  - 别名路径（@/）→ 解析为 pharmaintel-ui/src/ 下的路径
  - 第三方包 → 不建边
"""

from __future__ import annotations

import re
from pathlib import Path


# 匹配所有 import / export ... from '...' 语句
# 捕获组 1: 引号内的路径
_IMPORT_FROM_RE = re.compile(
    r"""(?:import|export)\s+[^;]*?\s+from\s+['"`]([^'"`]+)['"`]""",
    re.MULTILINE | re.DOTALL,
)

# 匹配 import 'path'（无绑定名称的副作用导入）
_IMPORT_SIDE_EFFECT_RE = re.compile(
    r"""import\s+['"`]([^'"`]+)['"`]""",
    re.MULTILINE,
)

# 匹配 vite.config.ts 中的别名配置
# 例如: "@": path.resolve(__dirname, "./src")
_VITE_ALIAS_RE = re.compile(
    r"""['"]([@\w$]+)['"]\s*:\s*path\.resolve\s*\(\s*__dirname\s*,\s*['"`]([^'"`]+)['"`]\s*\)""",
)

# 匹配 tsconfig.json 中的 paths 配置
# 例如: "@/*": ["src/*"]
_TSCONFIG_PATHS_RE = re.compile(
    r"""['"]([@\w$]+)\*['"]\s*:\s*\[\s*['"`]([^'"`]*)\*?['"`]\s*\]""",
)

# 前端文件扩展名（按优先级尝试）
FRONTEND_EXTENSIONS = [".tsx", ".ts", ".jsx", ".js"]

# 前端扫描根目录
FRONTEND_SRC_DIR = "pharmaintel-ui/src"

# 前端根目录（用于节点命名）
FRONTEND_ROOT = "pharmaintel-ui"


def _to_frontend_rel(file_path: Path, project_root: Path) -> str:
    """
    将绝对路径转换为相对于 pharmaintel-ui/ 的路径（正斜杠）。
    例如：src/App.tsx
    """
    frontend_root = project_root / FRONTEND_ROOT
    return file_path.relative_to(frontend_root).as_posix()


def _detect_aliases(project_root: Path) -> dict[str, str]:
    """
    从 vite.config.ts / tsconfig.json 检测别名配置。
    返回 {别名前缀: 对应的 src 下路径}，默认 {"@": "src"}。
    """
    aliases: dict[str, str] = {}
    frontend_root = project_root / FRONTEND_ROOT

    # 尝试从 vite.config.ts 检测
    vite_config = frontend_root / "vite.config.ts"
    if vite_config.is_file():
        try:
            content = vite_config.read_text(encoding="utf-8")
            for match in _VITE_ALIAS_RE.finditer(content):
                alias_key = match.group(1)
                alias_path = match.group(2).strip("./").rstrip("/")
                aliases[alias_key] = alias_path
        except (OSError, UnicodeDecodeError):
            pass

    # 尝试从 tsconfig.json 检测
    tsconfig = frontend_root / "tsconfig.json"
    if not aliases and tsconfig.is_file():
        try:
            content = tsconfig.read_text(encoding="utf-8")
            for match in _TSCONFIG_PATHS_RE.finditer(content):
                alias_key = match.group(1)
                alias_path = match.group(2).strip("./").rstrip("/")
                aliases[alias_key] = alias_path
        except (OSError, UnicodeDecodeError):
            pass

    # 默认别名
    if "@" not in aliases:
        aliases["@"] = "src"

    return aliases


def _collect_frontend_files(project_root: Path) -> tuple[list[Path], set[str]]:
    """
    收集 pharmaintel-ui/src/ 下所有 .ts / .tsx 文件。
    返回 (文件路径列表, 相对路径集合)。
    """
    src_dir = project_root / FRONTEND_SRC_DIR
    if not src_dir.is_dir():
        return [], set()

    files: list[Path] = []
    rel_set: set[str] = set()

    for ext in ("*.ts", "*.tsx"):
        for f in src_dir.rglob(ext):
            # 跳过 node_modules
            if "node_modules" in f.parts:
                continue
            files.append(f)
            rel = _to_frontend_rel(f, project_root)
            rel_set.add(rel)

    return files, rel_set


def _resolve_import_path(
    import_path: str,
    current_file_rel: str,
    project_root: Path,
    frontend_files_rel: set[str],
    aliases: dict[str, str] | None = None,
) -> str | None:
    """
    解析 import 路径为实际文件路径（相对于 pharmaintel-ui/）。

    Args:
        import_path: import 语句中的路径字符串
        current_file_rel: 当前文件的相对路径（如 src/App.tsx）
        project_root: 项目根目录
        frontend_files_rel: 所有前端文件的相对路径集合
        aliases: 别名映射（如 {"@": "src"}），为 None 时使用默认值

    Returns:
        解析后的文件路径（如 src/components/DrugChip.tsx），无法解析返回 None
    """
    if aliases is None:
        aliases = {"@": "src"}

    # 第三方包：不以 ./ ../ @/ 或其他别名开头
    is_relative = import_path.startswith(".")
    is_alias = any(
        import_path.startswith(alias + "/") or import_path == alias
        for alias in aliases
    )

    if not is_relative and not is_alias:
        return None

    # 别名路径（如 @/components/X）→ 替换为实际路径
    if is_alias:
        for alias, alias_target in aliases.items():
            if import_path == alias:
                target_rel = alias_target
                break
            elif import_path.startswith(alias + "/"):
                target_rel = alias_target + "/" + import_path[len(alias) + 1:]
                break
        else:
            return None
    else:
        # 相对路径：基于当前文件目录解析
        current_dir = "/".join(current_file_rel.split("/")[:-1])
        target_rel = _resolve_relative_path(import_path, current_dir)

    # 尝试补全扩展名
    # 1. 直接匹配（可能已有扩展名）
    if target_rel in frontend_files_rel:
        return target_rel

    # 2. 尝试各种扩展名
    for ext in FRONTEND_EXTENSIONS:
        candidate = target_rel + ext
        if candidate in frontend_files_rel:
            return candidate

    # 3. 尝试 /index.tsx, /index.ts 等
    for ext in FRONTEND_EXTENSIONS:
        candidate = target_rel + "/index" + ext
        if candidate in frontend_files_rel:
            return candidate

    return None


def _resolve_relative_path(import_path: str, current_dir: str) -> str:
    """
    解析相对路径（./ 或 ../），返回标准化路径。
    """
    parts = current_dir.split("/") if current_dir else []
    path_parts = import_path.split("/")

    for part in path_parts:
        if part == "." or part == "":
            continue
        elif part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)

    return "/".join(parts)


def _extract_imports(source_code: str) -> list[str]:
    """
    从源代码中提取所有 import 路径。
    """
    paths: list[str] = []

    # 匹配 import/export ... from '...'
    for match in _IMPORT_FROM_RE.finditer(source_code):
        paths.append(match.group(1))

    # 匹配 import '...'（副作用导入，排除已由 from 匹配的）
    for match in _IMPORT_SIDE_EFFECT_RE.finditer(source_code):
        path = match.group(1)
        # 排除已被 _IMPORT_FROM_RE 匹配的（简单去重）
        if path not in paths:
            paths.append(path)

    return paths


def analyze_frontend(project_root: Path) -> tuple[list[dict], list[dict]]:
    """
    分析所有前端 .ts / .tsx 文件，返回 (nodes, edges)。

    Args:
        project_root: 项目根目录

    Returns:
        nodes: 节点列表 [{"id": ..., "type": ..., "lang": "frontend"}]
        edges: 边列表 [{"source": ..., "target": ..., "type": "import"}]
    """
    project_root = Path(project_root)
    frontend_files, frontend_files_rel = _collect_frontend_files(project_root)
    aliases = _detect_aliases(project_root)

    nodes: list[dict] = []
    edges: list[dict] = []
    seen_edges: set[tuple[str, str]] = set()

    for file_path in sorted(frontend_files):
        file_rel = _to_frontend_rel(file_path, project_root)

        # 确定节点类型：.tsx 文件默认为 component，.ts 文件为 module
        if file_path.suffix == ".tsx":
            # 测试文件标记为 module
            if ".test." in file_path.name or ".extended." in file_path.name:
                node_type = "module"
            else:
                node_type = "component"
        else:
            node_type = "module"

        nodes.append({"id": file_rel, "type": node_type, "lang": "frontend"})

        # 读取文件内容
        try:
            source_code = file_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        # 提取 import 路径
        import_paths = _extract_imports(source_code)

        # 解析每个 import 路径
        for imp_path in import_paths:
            target = _resolve_import_path(
                imp_path, file_rel, project_root, frontend_files_rel, aliases
            )
            if target and target != file_rel:
                edge_key = (file_rel, target)
                if edge_key not in seen_edges:
                    seen_edges.add(edge_key)
                    edges.append(
                        {"source": file_rel, "target": target, "type": "import"}
                    )

    return nodes, edges
