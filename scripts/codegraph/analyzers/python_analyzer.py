"""
Python 模块分析器
=================
使用 Python 标准库 ast 解析 .py 文件，提取模块间依赖关系。

提取的关系类型：
  - import 边：import X / from X import Y
  - inherit 边：class Foo(Base) 中的基类依赖
  - call 边：函数体内调用了来自其他模块的函数

节点类型：module / class / function
所有边均为模块级（文件 → 文件）。
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any


# ── 扫描范围配置 ──────────────────────────────────────────

# 需要扫描的子目录（相对于项目根）
SCAN_DIRS = [
    "sources",
    "routes",
    "parser",
    "quality_pipeline",
    "reports",
    "sources_data",
    "models",
    "prompts",
]

# sources/ 下需要跳过的数据目录
SOURCES_SKIP_DIRS = {
    "sources/metadata",
    "sources/reports",
    "sources/pmda_drugfuture",
}

# 根目录需要扫描的核心 .py 文件
ROOT_CORE_FILES = [
    "main.py",
    "config.py",
    "server.py",
    "query.py",
    "cache_manager.py",
    "http_client_pool.py",
    "exceptions.py",
    "browser_pool.py",
    "circuit_breaker.py",
    "db.py",
    "auth.py",
    "metrics.py",
    "logging_config.py",
    "report_generator.py",
    "report_structure.py",
    "report_renderer_html.py",
    "llm_integration.py",
    "mineru_client.py",
    "rate_limiter.py",
    "health_check.py",
    "data_persistence.py",
    "data_integrity.py",
    "data_quality_validator.py",
    "quality_scorer.py",
    "source_health_monitor.py",
    "task_queue_persistent.py",
    "network_security.py",
    "alerting.py",
    "drug_map.py",
    "drug_form_spec.py",
    "inn_rules.py",
    "inn_extended.py",
    "pk_terminology.py",
    "pdf_parser_router.py",
]


def _to_rel_path(file_path: Path, project_root: Path) -> str:
    """将绝对路径转换为相对于项目根的路径（使用正斜杠）。"""
    return file_path.relative_to(project_root).as_posix()


def _collect_project_files(project_root: Path) -> set[str]:
    """
    收集所有扫描范围内的 .py 文件，返回相对路径集合（正斜杠分隔）。
    """
    project_files: set[str] = set()

    # 扫描子目录
    for dir_name in SCAN_DIRS:
        dir_path = project_root / dir_name
        if not dir_path.is_dir():
            continue
        for py_file in dir_path.rglob("*.py"):
            rel = _to_rel_path(py_file, project_root)
            # 跳过 sources/ 下的数据目录
            if any(rel.startswith(skip + "/") for skip in SOURCES_SKIP_DIRS):
                continue
            project_files.add(rel)

    # 扫描根目录核心文件
    for fname in ROOT_CORE_FILES:
        fpath = project_root / fname
        if fpath.is_file():
            project_files.add(fname)

    return project_files


def _resolve_module_to_file(
    module_parts: list[str], project_files: set[str]
) -> str | None:
    """
    尝试将模块路径（已拆分为列表）解析为项目文件路径。
    依次尝试：X/Y/Z.py → X/Y/__init__.py
    """
    if not module_parts:
        return None

    # 尝试作为文件
    file_path = "/".join(module_parts) + ".py"
    if file_path in project_files:
        return file_path

    # 尝试作为包 __init__.py
    init_path = "/".join(module_parts) + "/__init__.py"
    if init_path in project_files:
        return init_path

    return None


def _resolve_absolute_import(
    module_str: str | None, names: list[str], project_files: set[str]
) -> list[str]:
    """
    解析绝对导入（level == 0），返回目标文件路径列表。

    对于 from X import Y：
      1. 先尝试 X/Y.py（Y 是子模块）
      2. 再尝试 X.py（Y 是 X 中的名称）
      3. 再尝试 X/__init__.py
    对于 import X：
      直接解析 X 为文件
    """
    results: list[str] = []

    if module_str:
        # from X import Y 的情况
        module_parts = module_str.split(".")

        # 先尝试将每个 name 作为子模块
        for alias in names:
            sub_parts = module_parts + [alias]
            resolved = _resolve_module_to_file(sub_parts, project_files)
            if resolved:
                results.append(resolved)

        # 如果没有找到子模块，尝试模块本身
        if not results:
            resolved = _resolve_module_to_file(module_parts, project_files)
            if resolved:
                results.append(resolved)
    else:
        # import X 的情况（names 中是模块名）
        for alias in names:
            module_parts = alias.split(".")
            resolved = _resolve_module_to_file(module_parts, project_files)
            if resolved:
                results.append(resolved)

    return results


def _resolve_relative_import(
    module_str: str | None,
    names: list[str],
    level: int,
    current_file_rel: str,
    project_files: set[str],
) -> list[str]:
    """
    解析相对导入（level > 0），返回目标文件路径列表。

    level=1 表示当前包（.），level=2 表示父包（..），依此类推。
    """
    results: list[str] = []

    # 确定当前文件所在的包
    current_parts = current_file_rel.split("/")
    # 去掉文件名，得到当前包路径
    current_pkg_parts = current_parts[:-1]

    # 向上回溯 level 层
    if level > len(current_pkg_parts):
        # 超出项目根，无法解析
        return results
    base_parts = current_pkg_parts[: len(current_pkg_parts) - level + 1] if level > 0 else current_pkg_parts

    if module_str:
        # from .X import Y 或 from ..X import Y
        module_parts = base_parts + module_str.split(".")

        # 先尝试将 name 作为子模块
        for alias in names:
            sub_parts = module_parts + [alias]
            resolved = _resolve_module_to_file(sub_parts, project_files)
            if resolved:
                results.append(resolved)

        # 如果没有找到子模块，尝试模块本身
        if not results:
            resolved = _resolve_module_to_file(module_parts, project_files)
            if resolved:
                results.append(resolved)
    else:
        # from . import Y —— name 是当前包下的子模块
        for alias in names:
            sub_parts = base_parts + [alias]
            resolved = _resolve_module_to_file(sub_parts, project_files)
            if resolved:
                results.append(resolved)

        # 如果没有找到子模块，尝试当前包的 __init__.py
        if not results:
            resolved = _resolve_module_to_file(base_parts, project_files)
            if resolved:
                results.append(resolved)

    return results


class _ImportBindingCollector(ast.NodeVisitor):
    """
    第一遍遍历：收集所有 import 语句，建立名称绑定映射。
    同时记录 import 边。

    binding_map: dict[str, str]
      key = 导入的名称（如 'BaseDataSource' 或 'drug_map'）
      value = 来源文件路径（如 'sources/base.py'）
    """

    def __init__(
        self,
        current_file_rel: str,
        project_files: set[str],
    ):
        self.current_file_rel = current_file_rel
        self.project_files = project_files
        self.binding_map: dict[str, str] = {}
        self.import_edges: list[tuple[str, str]] = []  # (source, target)

    def _process_import(self, names: list[str], targets: list[str]) -> None:
        """处理解析后的导入，记录边和绑定。"""
        for target_file in targets:
            # 记录 import 边
            edge = (self.current_file_rel, target_file)
            if edge not in self.import_edges:
                self.import_edges.append(edge)

        # 建立绑定映射（name → target_file）
        for alias_name in names:
            for target_file in targets:
                if alias_name not in self.binding_map:
                    self.binding_map[alias_name] = target_file

    def visit_Import(self, node: ast.Import) -> None:
        names = [alias.name for alias in node.names]
        # import X —— asname 优先，否则用模块名最后一段
        display_names = []
        for alias in node.names:
            if alias.asname:
                display_names.append(alias.asname)
            else:
                # import a.b.c → 绑定名是 a
                display_names.append(alias.name.split(".")[0])

        targets = _resolve_absolute_import(None, names, self.project_files)
        self._process_import(display_names, targets)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        names = [alias.name for alias in node.names]
        display_names = [alias.asname or alias.name for alias in node.names]

        if node.level > 0:
            targets = _resolve_relative_import(
                node.module,
                names,
                node.level,
                self.current_file_rel,
                self.project_files,
            )
        else:
            targets = _resolve_absolute_import(
                node.module, names, self.project_files
            )

        self._process_import(display_names, targets)
        self.generic_visit(node)


class _SymbolCollector(ast.NodeVisitor):
    """
    第二遍遍历：收集类定义、函数定义、继承关系和调用关系。
    """

    def __init__(
        self,
        current_file_rel: str,
        binding_map: dict[str, str],
    ):
        self.current_file_rel = current_file_rel
        self.binding_map = binding_map
        self.classes: list[str] = []  # 类名列表
        self.functions: list[str] = []  # 函数名列表
        self.inherit_edges: list[tuple[str, str]] = []  # (source, target)
        self.call_edges: list[tuple[str, str]] = []  # (source, target)
        self._seen_edges: set[tuple[str, str, str]] = set()  # 去重

    def _add_edge(
        self,
        edge_list: list[tuple[str, str]],
        edge_type: str,
        target: str,
    ) -> None:
        """添加一条边，去重。"""
        key = (self.current_file_rel, target, edge_type)
        if key not in self._seen_edges:
            self._seen_edges.add(key)
            edge_list.append((self.current_file_rel, target))

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """处理类定义：记录类名，分析基类。"""
        self.classes.append(node.name)

        # 分析基类
        for base in node.bases:
            target_file = self._resolve_base_class(base)
            if target_file:
                self._add_edge(self.inherit_edges, "inherit", target_file)

        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """处理函数定义：记录函数名，分析函数体内的调用。"""
        self.functions.append(node.name)
        self._collect_calls(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """处理异步函数定义。"""
        self.functions.append(node.name)
        self._collect_calls(node)
        self.generic_visit(node)

    def _resolve_base_class(self, base: ast.expr) -> str | None:
        """
        尝试将基类表达式解析为来源文件。
        - Name(id='X') → 查找 binding_map['X']
        - Attribute(value=Name(id='X'), attr='Y') → 查找 binding_map['X']
        """
        if isinstance(base, ast.Name):
            return self.binding_map.get(base.id)
        if isinstance(base, ast.Attribute):
            if isinstance(base.value, ast.Name):
                return self.binding_map.get(base.value.id)
        return None

    def _collect_calls(self, func_node: ast.AST) -> None:
        """
        收集函数体内的函数调用，解析为模块级调用边。
        - Call(func=Name(id='X')) → 查找 binding_map['X']
        - Call(func=Attribute(value=Name(id='X'), attr='Y')) → 查找 binding_map['X']
        """
        for child in ast.walk(func_node):
            if isinstance(child, ast.Call):
                target_file = self._resolve_call_target(child)
                if target_file:
                    self._add_edge(self.call_edges, "call", target_file)

    def _resolve_call_target(self, call_node: ast.Call) -> str | None:
        """尝试将调用表达式解析为来源文件。"""
        func = call_node.func
        if isinstance(func, ast.Name):
            return self.binding_map.get(func.id)
        if isinstance(func, ast.Attribute):
            if isinstance(func.value, ast.Name):
                return self.binding_map.get(func.value.id)
        return None


def analyze_python(project_root: Path) -> tuple[list[dict], list[dict]]:
    """
    分析所有 Python 文件，返回 (nodes, edges)。

    Args:
        project_root: 项目根目录

    Returns:
        nodes: 节点列表 [{"id": ..., "type": ..., "lang": "python"}]
        edges: 边列表 [{"source": ..., "target": ..., "type": ...}]
    """
    project_root = Path(project_root)
    project_files = _collect_project_files(project_root)

    nodes: list[dict] = []
    edges: list[dict] = []
    seen_edges: set[tuple[str, str, str]] = set()

    def _add_edge(source: str, target: str, edge_type: str) -> None:
        key = (source, target, edge_type)
        if key not in seen_edges:
            seen_edges.add(key)
            edges.append({"source": source, "target": target, "type": edge_type})

    for file_rel in sorted(project_files):
        file_path = project_root / file_rel

        # 添加模块节点
        nodes.append({"id": file_rel, "type": "module", "lang": "python"})

        # 读取并解析文件
        try:
            source_code = file_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        try:
            tree = ast.parse(source_code, filename=str(file_path))
        except SyntaxError:
            continue

        # 第一遍：收集 import 和绑定映射
        import_collector = _ImportBindingCollector(file_rel, project_files)
        import_collector.visit(tree)

        # 记录 import 边
        for source, target in import_collector.import_edges:
            _add_edge(source, target, "import")

        # 第二遍：收集类、函数、继承和调用
        symbol_collector = _SymbolCollector(file_rel, import_collector.binding_map)
        symbol_collector.visit(tree)

        # 添加类和函数节点
        for cls_name in symbol_collector.classes:
            nodes.append(
                {
                    "id": f"{file_rel}::{cls_name}",
                    "type": "class",
                    "lang": "python",
                }
            )

        for func_name in symbol_collector.functions:
            nodes.append(
                {
                    "id": f"{file_rel}::{func_name}",
                    "type": "function",
                    "lang": "python",
                }
            )

        # 记录继承边
        for source, target in symbol_collector.inherit_edges:
            _add_edge(source, target, "inherit")

        # 记录调用边
        for source, target in symbol_collector.call_edges:
            _add_edge(source, target, "call")

    return nodes, edges
