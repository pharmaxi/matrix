# -*- coding: utf-8 -*-
"""
环境预检模块 - 在执行真实端到端测试前检查环境就绪状态
"""
import asyncio
import sys
import os
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))
import config


class PrecheckResult:
    def __init__(self):
        self.network_checks: List[Dict] = []
        self.api_key_checks: Dict[str, bool] = {}
        self.llm_check: Dict = {}
        self.disk_check: Dict = {}
        self.overall_status = "unknown"
        self.recommendations: List[str] = []

    def to_markdown(self) -> str:
        lines = [
            "# 真实测试环境预检报告",
            f"\n> **检查时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "\n## 1. 网络连通性",
            "\n| 数据源 | 地址 | 状态 | 耗时 |",
            "|--------|------|:----:|:----:|",
        ]
        for check in self.network_checks:
            icon = "✅" if check["ok"] else ("⚠️" if check.get("slow") else "❌")
            ms = f"{check['latency_ms']}ms" if check.get("latency_ms") is not None else "超时"
            lines.append(f"| {check['name']} | {check['url'][:50]} | {icon} {check['status']} | {ms} |")

        lines.extend([
            "\n## 2. API 配置",
            "\n| 配置项 | 状态 | 详情 |",
            "|--------|:----:|------|",
        ])
        for key, ok in self.api_key_checks.items():
            icon = "✅ 已配置" if ok else "❌ 未配置"
            val = os.environ.get(key, "(空)") if not ok else f"长度={len(os.environ.get(key, ''))}"
            lines.append(f"| {key} | {icon} | {val} |")

        llm_ok = self.llm_check.get("ok", False)
        lines.extend([
            f"\n## 3. LLM 服务",
            f"\n- **Provider**: {config.LLM_PROVIDER}",
            f"- **Base URL**: {config.OPENAI_BASE_URL}",
            f"- **状态**: {'✅ 可达' if llm_ok else '❌ 不可达: ' + str(self.llm_check.get('error', ''))}",
            f"- **响应耗时**: {self.llm_check.get('latency_ms', 'N/A')}ms",
            "\n## 4. 结论与建议",
            f"\n**整体状态**: {self.overall_status.upper()}",
            f"\n**可用数据源**: {sum(1 for c in self.network_checks if c['ok'])}/{len(self.network_checks)}",
            "\n### 建议:",
        ])
        for i, rec in enumerate(self.recommendations, 1):
            lines.append(f"{i}. {rec}")
        return "\n".join(lines)


async def run_precheck() -> PrecheckResult:
    result = PrecheckResult()
    import aiohttp

    endpoints = [
        ("FDA openFDA", "https://api.fda.gov", "/drug/label.json?limit=1"),
        ("EMA", "https://www.ema.europa.eu", "/"),
        ("PMDA", "https://www.pmda.go.jp", "/"),
        ("CDE临床试验", "https://www.chinadrugtrials.org.cn", "/"),
        ("PubMed (NCBI)", "https://eutils.ncbi.nlm.nih.gov", "/entrez/eutils/einfo.fcgi"),
        ("DailyMed", "https://dailymed.nlm.nih.gov", "/"),
    ]
    base_url_llm = (config.OPENAI_BASE_URL or "").rstrip("/")
    if base_url_llm:
        endpoints.append(("LLM API", base_url_llm, "/models"))

    timeout = aiohttp.ClientTimeout(total=8)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        for name, base_url, path in endpoints:
            if not base_url:
                continue
            try:
                url = base_url.rstrip("/") + path
                start = time.time()
                async with session.head(url, allow_redirects=True) as resp:
                    latency_ms = int((time.time() - start) * 1000)
                    ok = 200 <= resp.status < 500
                    slow = latency_ms > 3000
                result.network_checks.append({
                    "name": name, "url": url[:60], "ok": ok,
                    "status": "OK" if ok else f"HTTP {resp.status}",
                    "latency_ms": latency_ms, "slow": slow,
                })
            except asyncio.TimeoutError:
                result.network_checks.append({
                    "name": name, "url": (base_url or "")[:60], "ok": False,
                    "status": "超时(>8s)", "latency_ms": None, "slow": True,
                })
            except Exception as e:
                result.network_checks.append({
                    "name": name, "url": (base_url or "")[:60], "ok": False,
                    "status": str(e)[:50], "latency_ms": None, "slow": False,
                })

    api_keys = {
        "OPENFDA_API_KEY": bool(config.OPENFDA_API_KEY),
        "OPENAI_API_KEY": bool(config.OPENAI_API_KEY),
        "PUBMED_API_KEY": bool(config.PUBMED_API_KEY),
    }
    result.api_key_checks = {k: v for k, v in api_keys.items() if hasattr(config, k)}

    if config.OPENAI_API_KEY:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=config.OPENAI_API_KEY, base_url=config.OPENAI_BASE_URL)
            start = time.time()
            list(client.models.list())
            result.llm_check = {"ok": True, "latency_ms": int((time.time() - start) * 1000)}
        except Exception as e:
            result.llm_check = {"ok": False, "error": str(e)[:80]}
    else:
        result.llm_check = {"ok": False, "error": "未配置 OPENAI_API_KEY"}

    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True, parents=True)
    import shutil
    usage = shutil.disk_usage(str(output_dir))
    free_gb = usage.free / (1024**3)
    result.disk_check = {"free_gb": round(free_gb, 2), "ok": free_gb > 0.5}

    available_sources = sum(1 for c in result.network_checks if c["ok"])
    total_sources = len(result.network_checks)
    if available_sources >= total_sources * 0.6 and result.llm_check.get("ok"):
        result.overall_status = "ready"
    elif available_sources >= 3:
        result.overall_status = "partial"
    else:
        result.overall_status = "not_ready"

    if not result.api_key_checks.get("OPENFDA_API_KEY", True):
        result.recommendations.append("设置 OPENFDA_API_KEY（免费申请: https://api.fda.gov/signup）")
    if not result.llm_check.get("ok"):
        result.recommendations.append(f"LLM 服务不可用: {result.llm_check.get('error', '')}")
    for check in result.network_checks:
        if not check["ok"]:
            result.recommendations.append(
                f"[{check['name']}] 不可访问({check['status']})，测试中将跳过"
            )
    return result


if __name__ == "__main__":
    print("=" * 50 + "\n环境预检\n" + "=" * 50)
    result = asyncio.run(run_precheck())
    md = result.to_markdown()
    print(md)

    out_path = Path("output/env_precheck.md")
    out_path.write_text(md, encoding="utf-8")
    print(f"\n\n报告已保存至: {out_path}")
