"""
分析报告生成器
===============
基于 networkx 有向图生成 Markdown 格式的代码图分析报告。

报告章节：
  1. 标题与概述
  2. 图统计概览
  3. 入度 Top 10 模块
  4. 出度 Top 10 模块
  5. 疑似循环依赖
  6. 孤立节点
  7. 数据源模块耦合度对比
  8. 分析结论与建议
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import networkx as nx


# sources/ 目录下需要排除的基础设施文件（仅保留数据源模块）
SOURCES_INFRA_FILES = {
    "__init__.py",
    "base.py",
    "config.py",
    "http_retry.py",
    "workflow_engine.py",
    "workflow_scheduler.py",
    "data_persistence.py",
    "force_persist.py",
    "llm_report_builder.py",
    "llm_strict_report.py",
    "pdf_parser.py",
    "cde_excel_exporter.py",
}


def _get_node_lang(graph: nx.DiGraph, node: str) -> str:
    """获取节点语言属性。"""
    return graph.nodes[node].get("lang", "unknown")


def _get_node_type(graph: nx.DiGraph, node: str) -> str:
    """获取节点类型属性。"""
    return graph.nodes[node].get("type", "unknown")


def _format_cycle(cycle: list[str]) -> str:
    """将循环路径格式化为可读字符串。"""
    if not cycle:
        return ""
    # 截断过长的循环
    if len(cycle) > 8:
        display = " → ".join(cycle[:4]) + " → ... → " + " → ".join(cycle[-2:])
    else:
        display = " → ".join(cycle)
    return display + f" → {cycle[0]}"  # 闭合


def generate_report(
    graph: nx.DiGraph, output_path: str, project_root: str
) -> None:
    """
    生成 Markdown 格式的代码图分析报告。

    Args:
        graph: networkx 有向图
        output_path: 报告输出路径
        project_root: 项目根目录
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    nodes = list(graph.nodes())
    edges = list(graph.edges())

    # ── 统计数据 ──────────────────────────────────
    total_nodes = len(nodes)
    total_edges = len(edges)

    python_nodes = [
        n for n in nodes if _get_node_lang(graph, n) == "python"
    ]
    frontend_nodes = [
        n for n in nodes if _get_node_lang(graph, n) == "frontend"
    ]

    # 仅计算 module/component 类型节点的入度出度（排除 class/function 子节点）
    module_nodes = [
        n
        for n in nodes
        if _get_node_type(graph, n) in ("module", "component")
    ]

    avg_in_degree = (
        sum(graph.in_degree(n) for n in module_nodes) / len(module_nodes)
        if module_nodes
        else 0
    )
    avg_out_degree = (
        sum(graph.out_degree(n) for n in module_nodes) / len(module_nodes)
        if module_nodes
        else 0
    )

    # ── 入度 Top 10 ──────────────────────────────
    in_degrees = [
        (n, graph.in_degree(n))
        for n in module_nodes
        if graph.in_degree(n) > 0
    ]
    in_degrees.sort(key=lambda x: x[1], reverse=True)
    top_in = in_degrees[:10]

    # ── 出度 Top 10 ──────────────────────────────
    out_degrees = [
        (n, graph.out_degree(n))
        for n in module_nodes
        if graph.out_degree(n) > 0
    ]
    out_degrees.sort(key=lambda x: x[1], reverse=True)
    top_out = out_degrees[:10]

    # ── 循环依赖检测 ──────────────────────────────
    # 限制检测数量，避免图过大时耗时过长
    cycles = []
    try:
        for i, cycle in enumerate(nx.simple_cycles(graph)):
            if i >= 50:
                break
            cycles.append(cycle)
    except Exception:
        cycles = []

    # ── 孤立节点 ──────────────────────────────────
    isolated = [
        n
        for n in module_nodes
        if graph.in_degree(n) == 0 and graph.out_degree(n) == 0
    ]

    # ── 数据源模块耦合度 ──────────────────────────
    source_modules = []
    for n in module_nodes:
        if not n.startswith("sources/"):
            continue
        if not n.endswith(".py"):
            continue
        # 排除子目录下的文件（仅保留 sources/ 顶层）
        if "/" in n[len("sources/"):]:
            continue
        # 排除基础设施文件
        filename = n.split("/")[-1]
        if filename in SOURCES_INFRA_FILES:
            continue
        in_deg = graph.in_degree(n)
        out_deg = graph.out_degree(n)
        source_modules.append((n, in_deg, out_deg, in_deg + out_deg))

    source_modules.sort(key=lambda x: x[3], reverse=True)

    # ── 生成报告 ──────────────────────────────────
    lines: list[str] = []
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 1. 标题与概述
    lines.append("# PharmaIntel CodeGraph 分析报告")
    lines.append("")
    lines.append(f"> 生成时间：{now}")
    lines.append(f"> 项目根目录：`{project_root}`")
    lines.append(f"> 分析工具：CodeGraph（Python AST + 前端正则解析）")
    lines.append("")

    # 2. 图统计概览
    lines.append("## 图统计概览")
    lines.append("")
    lines.append("| 指标 | 数值 |")
    lines.append("|------|------|")
    lines.append(f"| 节点总数 | {total_nodes} |")
    lines.append(f"| 边总数 | {total_edges} |")
    lines.append(f"| Python 节点数 | {len(python_nodes)} |")
    lines.append(f"| 前端节点数 | {len(frontend_nodes)} |")
    lines.append(f"| 模块/组件节点数 | {len(module_nodes)} |")
    lines.append(f"| 平均入度 | {avg_in_degree:.2f} |")
    lines.append(f"| 平均出度 | {avg_out_degree:.2f} |")
    lines.append("")

    # 3. 入度 Top 10
    lines.append("## 入度 Top 10 模块")
    lines.append("")
    lines.append("| 排名 | 模块 | 入度 | 语言 |")
    lines.append("|------|------|------|------|")
    if top_in:
        for rank, (node, deg) in enumerate(top_in, 1):
            lang = _get_node_lang(graph, node)
            lines.append(f"| {rank} | `{node}` | {deg} | {lang} |")
    else:
        lines.append("| - | 无 | - | - |")
    lines.append("")

    # 4. 出度 Top 10
    lines.append("## 出度 Top 10 模块")
    lines.append("")
    lines.append("| 排名 | 模块 | 出度 | 语言 |")
    lines.append("|------|------|------|------|")
    if top_out:
        for rank, (node, deg) in enumerate(top_out, 1):
            lang = _get_node_lang(graph, node)
            lines.append(f"| {rank} | `{node}` | {deg} | {lang} |")
    else:
        lines.append("| - | 无 | - | - |")
    lines.append("")

    # 5. 循环依赖
    lines.append("## 疑似循环依赖")
    lines.append("")
    if cycles:
        lines.append(f"检测到 **{len(cycles)}** 个循环依赖（最多展示 50 个）：")
        lines.append("")
        for i, cycle in enumerate(cycles, 1):
            lines.append(f"{i}. `{_format_cycle(cycle)}`")
    else:
        lines.append("未检测到循环依赖。")
    lines.append("")

    # 6. 孤立节点
    lines.append("## 孤立节点")
    lines.append("")
    lines.append("入度与出度均为 0 的模块/组件节点：")
    lines.append("")
    if isolated:
        for node in isolated:
            lang = _get_node_lang(graph, node)
            lines.append(f"- `{node}` ({lang})")
    else:
        lines.append("无孤立节点。")
    lines.append("")

    # 7. 数据源模块耦合度
    lines.append("## 数据源模块耦合度对比")
    lines.append("")
    lines.append(
        "针对 `sources/` 目录下的数据源 `.py` 文件（排除基础设施文件）："
    )
    lines.append("")
    lines.append("| 模块名 | 入度 | 出度 | 总度数 |")
    lines.append("|--------|------|------|--------|")
    if source_modules:
        for name, in_deg, out_deg, total in source_modules:
            lines.append(f"| `{name}` | {in_deg} | {out_deg} | {total} |")
    else:
        lines.append("| 无 | - | - | - |")
    lines.append("")

    # 8. 分析结论与建议
    lines.append("## 分析结论与建议")
    lines.append("")
    conclusions = _generate_conclusions(
        top_in, top_out, cycles, source_modules, isolated, module_nodes
    )
    for i, conclusion in enumerate(conclusions, 1):
        lines.append(f"{i}. {conclusion}")
    lines.append("")

    # 写入文件
    output_path.write_text("\n".join(lines), encoding="utf-8")


def _generate_conclusions(
    top_in: list[tuple[str, int]],
    top_out: list[tuple[str, int]],
    cycles: list[list[str]],
    source_modules: list[tuple[str, int, int, int]],
    isolated: list[str],
    module_nodes: list[str],
) -> list[str]:
    """基于统计数据生成分析结论。"""
    conclusions: list[str] = []

    # 结论 1：高耦合模块
    if top_in:
        top_in_modules = [f"`{n}`（入度 {d}）" for n, d in top_in[:3]]
        conclusions.append(
            f"高入度模块（被大量模块依赖）：{', '.join(top_in_modules)}。"
            "这些模块是系统的核心枢纽，修改时需评估对依赖方的影响，"
            "建议为其编写充分的单元测试以防止回归。"
        )

    # 结论 2：高扇出模块
    if top_out:
        top_out_modules = [f"`{n}`（出度 {d}）" for n, d in top_out[:3]]
        conclusions.append(
            f"高出度模块（依赖大量其他模块）：{', '.join(top_out_modules)}。"
            "这些模块耦合面较广，建议关注其稳定性与可维护性，"
            "必要时可拆分为更小的职责单元。"
        )

    # 结论 3：循环依赖
    if cycles:
        conclusions.append(
            f"检测到 {len(cycles)} 个循环依赖，循环依赖会增加模块间的耦合度，"
            "建议通过依赖倒置、接口抽象或模块重构来打破循环。"
        )
    else:
        conclusions.append("未检测到循环依赖，模块间依赖关系清晰。")

    # 结论 4：数据源耦合度
    if source_modules:
        top_source = source_modules[:3]
        top_source_names = [
            f"`{n}`（总度数 {t}）" for n, _, _, t in top_source
        ]
        conclusions.append(
            f"数据源模块中耦合度最高的是：{', '.join(top_source_names)}，"
            "这些数据源模块承担了较多的依赖关系，是数据采集层的核心。"
        )

    # 结论 5：孤立节点
    if isolated:
        conclusions.append(
            f"存在 {len(isolated)} 个孤立节点（入度和出度均为 0），"
            "可能是入口文件或尚未被集成的模块，建议确认其用途。"
        )

    return conclusions[:5]  # 最多 5 条结论
