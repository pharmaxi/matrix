"""
CodeGraph 代码图分析工具 —— 主入口
====================================
使用 Python AST 解析后端 .py 文件、正则解析前端 .ts/.tsx 文件的 import 关系，
用 networkx 构建有向图，导出 JSON/GraphML，并生成 Markdown 分析报告。

用法：
    python scripts/codegraph/build_graph.py --lang all
    python scripts/codegraph/build_graph.py --lang python
    python scripts/codegraph/build_graph.py --lang frontend

CLI 参数：
    --lang        可选值 python / frontend / all（默认 all）
    --out-dir     输出目录（默认 scripts/codegraph/output）
    --project-root 项目根目录（默认自动推断为脚本上三级目录）
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import networkx as nx

# 确保能导入同包模块
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from analyzers.python_analyzer import analyze_python
from analyzers.frontend_analyzer import analyze_frontend
from report_generator import generate_report


def _infer_project_root() -> Path:
    """推断项目根目录（脚本上三级目录：build_graph.py → codegraph → scripts → 项目根）。"""
    return Path(__file__).resolve().parent.parent.parent


def _build_graph(
    nodes: list[dict], edges: list[dict]
) -> nx.DiGraph:
    """
    使用 networkx.DiGraph 聚合分析结果。

    节点属性：type（module/class/function/component）、lang（python/frontend）
    边属性：type（import/call/inherit）
    """
    graph = nx.DiGraph()

    # 添加节点
    for node in nodes:
        node_id = node["id"]
        graph.add_node(
            node_id,
            type=node.get("type", "module"),
            lang=node.get("lang", "unknown"),
        )

    # 添加边（DiGraph 不支持平行边，同源同目标的多条边保留首次类型）
    for edge in edges:
        source = edge["source"]
        target = edge["target"]
        edge_type = edge.get("type", "import")

        # 确保端点节点存在
        if not graph.has_node(source):
            graph.add_node(source, type="module", lang="unknown")
        if not graph.has_node(target):
            graph.add_node(target, type="module", lang="unknown")

        if graph.has_edge(source, target):
            # 已有边：合并类型（追加到 type 属性）
            existing_type = graph[source][target].get("type", "")
            if edge_type not in existing_type.split(","):
                graph[source][target]["type"] = (
                    f"{existing_type},{edge_type}" if existing_type else edge_type
                )
        else:
            graph.add_edge(source, target, type=edge_type)

    return graph


def _export_json(graph: nx.DiGraph, output_path: Path) -> None:
    """导出 graph.json。"""
    nodes_data = [
        {
            "id": node,
            "type": graph.nodes[node].get("type", "module"),
            "lang": graph.nodes[node].get("lang", "unknown"),
        }
        for node in graph.nodes()
    ]
    edges_data = [
        {
            "source": u,
            "target": v,
            "type": graph[u][v].get("type", "import"),
        }
        for u, v in graph.edges()
    ]
    data = {"nodes": nodes_data, "edges": edges_data}
    output_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _export_graphml(graph: nx.DiGraph, output_path: Path) -> None:
    """导出 graph.graphml。"""
    nx.write_graphml(graph, output_path)


def _export_png(graph: nx.DiGraph, output_path: Path) -> bool:
    """
    尝试导出 overview.png。
    若 pydot 未安装则打印警告并跳过，不阻断流程。
    """
    try:
        from networkx.drawing.nx_pydot import to_pydot

        pydot_graph = to_pydot(graph)
        pydot_graph.write_png(str(output_path))
        return True
    except ImportError:
        print("[警告] pydot 未安装，跳过 PNG 概览图导出。")
        print("       可通过 pip install pydot 安装（还需 Graphviz 系统依赖）。")
        return False
    except Exception as e:
        print(f"[警告] PNG 导出失败：{e}")
        return False


def _verify_graphml(output_path: Path) -> bool:
    """验证 graph.graphml 可被 networkx.read_graphml 重新加载。"""
    try:
        reloaded = nx.read_graphml(output_path)
        node_count = reloaded.number_of_nodes()
        edge_count = reloaded.number_of_edges()
        print(
            f"[验证] GraphML 重新加载成功：{node_count} 节点，{edge_count} 边。"
        )
        return True
    except Exception as e:
        print(f"[错误] GraphML 重新加载失败：{e}")
        return False


def main() -> int:
    """主入口函数。"""
    parser = argparse.ArgumentParser(
        description="PharmaIntel CodeGraph 代码图分析工具"
    )
    parser.add_argument(
        "--lang",
        choices=["python", "frontend", "all"],
        default="all",
        help="分析语言（默认 all）",
    )
    parser.add_argument(
        "--out-dir",
        default=None,
        help="输出目录（默认 scripts/codegraph/output）",
    )
    parser.add_argument(
        "--project-root",
        default=None,
        help="项目根目录（默认自动推断）",
    )
    args = parser.parse_args()

    # 确定项目根目录
    project_root = (
        Path(args.project_root).resolve()
        if args.project_root
        else _infer_project_root()
    )
    print(f"[信息] 项目根目录：{project_root}")

    # 确定输出目录
    out_dir = (
        Path(args.out_dir).resolve()
        if args.out_dir
        else _SCRIPT_DIR / "output"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"[信息] 输出目录：{out_dir}")

    # 收集所有节点和边
    all_nodes: list[dict] = []
    all_edges: list[dict] = []

    if args.lang in ("python", "all"):
        print("[信息] 正在分析 Python 模块...")
        py_nodes, py_edges = analyze_python(project_root)
        all_nodes.extend(py_nodes)
        all_edges.extend(py_edges)
        print(f"[信息] Python 分析完成：{len(py_nodes)} 节点，{len(py_edges)} 边")

    if args.lang in ("frontend", "all"):
        print("[信息] 正在分析前端组件...")
        fe_nodes, fe_edges = analyze_frontend(project_root)
        all_nodes.extend(fe_nodes)
        all_edges.extend(fe_edges)
        print(f"[信息] 前端分析完成：{len(fe_nodes)} 节点，{len(fe_edges)} 边")

    # 构建有向图
    print("[信息] 正在构建有向图...")
    graph = _build_graph(all_nodes, all_edges)
    print(
        f"[信息] 图构建完成：{graph.number_of_nodes()} 节点，"
        f"{graph.number_of_edges()} 边"
    )

    # 导出 JSON
    json_path = out_dir / "graph.json"
    _export_json(graph, json_path)
    print(f"[信息] 已导出 JSON：{json_path}")

    # 导出 GraphML
    graphml_path = out_dir / "graph.graphml"
    _export_graphml(graph, graphml_path)
    print(f"[信息] 已导出 GraphML：{graphml_path}")

    # 导出 PNG（可选）
    png_path = out_dir / "overview.png"
    if _export_png(graph, png_path):
        print(f"[信息] 已导出 PNG：{png_path}")

    # 验证 GraphML 可重新加载
    print("[信息] 验证 GraphML 可重新加载...")
    if not _verify_graphml(graphml_path):
        print("[警告] GraphML 验证失败，但流程继续。")

    # 生成分析报告
    print("[信息] 正在生成分析报告...")
    report_path = project_root / "docs" / "architecture" / "CODEGRAPH_REPORT.md"
    generate_report(graph, str(report_path), str(project_root))
    print(f"[信息] 分析报告已生成：{report_path}")

    print("[信息] 全流程完成！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
