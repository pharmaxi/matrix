"""
EMA MCP集成模块

集成 openpharma-org/ema-mcp 工具，增强欧洲药品管理局(EMA)数据检索能力。
提供EPAR（欧洲公共评估报告）和SmPC（产品特性摘要）的MCP查询接口。

使用方式：
    from sources.ema_mcp import EMAMCPClient
    
    client = EMAMCPClient()
    epar_data = await client.query_epar("omeprazole")
    smpc_data = await client.query_smpc("metformin")
"""

import logging
import json
import asyncio
from typing import Optional, Dict, Any, List
from pathlib import Path
from datetime import datetime

from .workflow_engine import BaseWorkflowEngine, WorkflowStep, track_workflow_step, WorkflowMetrics
from sources_data.storage_manager import IndexManager

logger = logging.getLogger(__name__)


class EMAQueryError(Exception):
    """EMA查询错误分类"""

    NETWORK_TIMEOUT = "网络超时"
    MCP_UNAVAILABLE = "MCP服务不可用"
    API_ERROR = "API返回错误"
    PARSE_ERROR = "数据解析失败"
    AUTH_FAILED = "认证失败"

    def __init__(self, error_type: str, message: str, original_error: Exception = None):
        self.error_type = error_type
        self.message = message
        self.original_error = original_error
        super().__init__(f"[{error_type}] {message}")


class EMAMCPClient(BaseWorkflowEngine):
    """
    EMA MCP客户端 - 通过MCP协议查询EMA数据库

    功能：
    1. EPAR数据查询（药品评估报告）
    2. SmPC PDF下载（产品特性摘要）
    3. 活性物质信息提取
    4. 治疗领域分类获取
    """

    def __init__(self):
        super().__init__("05_EMA")
        self.mcp_available = False
        self.mcp_tools = {}
        self._last_query_url: Optional[str] = None
        self._last_status_code: Optional[int] = None
        self._initialize_mcp()

    def _initialize_mcp(self):
        """初始化MCP连接（尝试加载MCP工具）"""
        try:
            # 尝试从OpenClaw Agent环境加载MCP工具
            # 在Agent运行时，MCP工具通过消息传递可用
            import importlib
            
            # 尝试导入MCP相关模块
            try:
                mcp_module = importlib.import_module('mcp_tools')
                if hasattr(mcp_module, 'get_ema_tools'):
                    self.mcp_tools = mcp_module.get_ema_tools()
                    self.mcp_available = True
                    logger.info("[EMA-MCP] ✅ 成功加载EMA MCP工具")
            except ImportError:
                logger.warning("[EMA-MCP] ⚠️ MCP工具模块未找到，将使用降级模式")
                self.mcp_available = False
                
        except Exception as e:
            logger.warning(f"[EMA-MCP] ⚠️ MCP初始化失败: {e}，使用降级API模式")
            self.mcp_available = False

    @track_workflow_step(WorkflowStep.KEYWORD)
    async def step_keyword(self, drug_name: str) -> str:
        """Step1: 关键词准备 - 标准化药品名称"""
        logger.info("[EMA-MCP] [KEYWORD] 处理药品名: %s", drug_name)
        return drug_name.strip()

    @track_workflow_step(WorkflowStep.QUERY)
    async def step_query(self, drug_name: str) -> Dict[str, Any]:
        """Step2: 查询数据源 - 发送EMA查询请求"""
        logger.info("[EMA-MCP] [QUERY] 查询EPAR: %s", drug_name)
        return await self.query_epar(drug_name)

    @track_workflow_step(WorkflowStep.FETCH)
    async def step_fetch(self, query_result: Dict[str, Any]) -> Dict[str, Any]:
        """Step3: 获取原始数据 - 合并EPAR和SmPC数据"""
        from .base import DataSourceResult
        drug_name = query_result.get("drug_name", "unknown")
        logger.info("[EMA-MCP] [FETCH] 获取完整数据: %s", drug_name)

        smpc_task = self.query_smpc(drug_name)
        substances_task = self.get_active_substances(drug_name)
        areas_task = self.get_therapeutic_areas(drug_name)

        smpc_result, substances, areas = await asyncio.gather(
            smpc_task, substances_task, areas_task, return_exceptions=True
        )
        if isinstance(smpc_result, Exception):
            smpc_result = {"status": "error", "error_detail": str(smpc_result)}
        if isinstance(substances, Exception):
            substances = []
        if isinstance(areas, Exception):
            areas = []

        combined = {
            **query_result,
            "smpc_data": smpc_result,
            "active_substances": substances,
            "therapeutic_areas": areas,
            "fetched_at": datetime.now().isoformat(),
        }
        return combined

    @track_workflow_step(WorkflowStep.STORE)
    async def step_store(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        """Step4: 持久化存储 - 保存原始数据到sources目录"""
        import config
        drug_name = raw_data.get("drug_name", "unknown")
        task_id = f"ema_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        manager = IndexManager(config.BASE_DIR / "sources")
        task_dir = manager.create_task_directory("05_EMA", task_id)

        raw_file = task_dir / "raw_data.json"
        json_content = json.dumps(raw_data, ensure_ascii=False, indent=2)
        with open(raw_file, 'w', encoding='utf-8') as f:
            f.write(json_content); f.flush()
        manager.verify_disk_write(raw_file, json_content)

        manager.generate_metadata(
            source_id="05_EMA", task_id=task_id,
            metadata_info={
                "url": self._last_query_url,
                "status_code": self._last_status_code,
                "response_size": len(json_content),
                "drug_name": drug_name,
                "workflow_status": "completed",
            }
        )

        parsed_file = task_dir / "parsed_data.json"
        parsed_content = json.dumps({
            "drug_name": drug_name,
            "product_name": raw_data.get("product_name", ""),
            "active_substance": raw_data.get("active_substance", ""),
            "authorization_date": raw_data.get("authorization_date", ""),
            "source": raw_data.get("source", ""),
            "status": raw_data.get("status", ""),
        }, ensure_ascii=False, indent=2)
        with open(parsed_file, 'w', encoding='utf-8') as f:
            f.write(parsed_content); f.flush()

        logger.info("[EMA-MCP] [STORE] 数据已持久化: %s (%dB)", task_dir, raw_file.stat().st_size)
        return {**raw_data, "_task_dir": str(task_dir), "_task_id": task_id}

    @track_workflow_step(WorkflowStep.PARSE)
    async def step_parse(self, stored_data: Dict[str, Any]) -> Dict[str, Any]:
        """Step5: 解析数据 - 提取结构化字段"""
        epar_content = stored_data.get("epar_content", {})
        product_info = epar_content.get("product_info", {}) if isinstance(epar_content, dict) else {}

        parsed = {
            "drug_name": stored_data.get("drug_name", ""),
            "product_name": stored_data.get("product_name") or product_info.get("product_name", ""),
            "active_substance": stored_data.get("active_substance") or product_info.get("active_substance", ""),
            "authorization_date": stored_data.get("authorization_date") or product_info.get("authorization_date", ""),
            "source": stored_data.get("source", "ema"),
            "status": stored_data.get("status", ""),
            "smpc_count": stored_data.get("smpc_data", {}).get("smpc_count", 0),
            "therapeutic_areas": stored_data.get("therapeutic_areas", []),
            "task_dir": stored_data.get("_task_dir", ""),
            "task_id": stored_data.get("_task_id", ""),
        }
        logger.info("[EMA-MCP] [PARSE] 解析完成: %s → %d fields", parsed["drug_name"], len([v for v in parsed.values() if v]))
        return parsed

    @track_workflow_step(WorkflowStep.MAPPING_REPORT)
    async def step_mapping_report(self, parsed_data: Dict[str, Any]) -> Dict[str, Any]:
        """Step6: 生成映射报告(JSON) - 字段级别映射，非LLM生成"""
        import config
        task_id = parsed_data.get("task_id", "unknown")
        output_dir = config.BASE_DIR / "outputs" / "05_EMA" / task_id
        output_dir.mkdir(parents=True, exist_ok=True)

        mapping_report = {
            "report_type": "field_mapping",
            "source_id": "05_EMA",
            "drug_name": parsed_data.get("drug_name", ""),
            "generated_at": datetime.now().isoformat(),
            "field_mappings": {
                "drug_name": {"source_field": "drug_name", "target_field": "药品通用名", "value": parsed_data.get("drug_name", ""), "mapped": True},
                "product_name": {"source_field": "product_name", "target_field": "商品名", "value": parsed_data.get("product_name", ""), "mapped": bool(parsed_data.get("product_name"))},
                "active_substance": {"source_field": "active_substance", "target_field": "活性成分", "value": parsed_data.get("active_substance", ""), "mapped": bool(parsed_data.get("active_substance"))},
                "authorization_date": {"source_field": "authorization_date", "target_field": "批准日期", "value": parsed_data.get("authorization_date", ""), "mapped": bool(parsed_data.get("authorization_date"))},
                "therapeutic_areas": {"source_field": "therapeutic_areas", "target_field": "治疗领域", "value": parsed_data.get("therapeutic_areas", []), "mapped": bool(parsed_data.get("therapeutic_areas"))},
                "source": {"source_field": "source", "target_field": "数据来源", "value": parsed_data.get("source", ""), "mapped": True},
                "status": {"source_field": "status", "target_field": "查询状态", "value": parsed_data.get("status", ""), "mapped": True},
            },
            "coverage_summary": {
                "total_fields": 7,
                "mapped_fields": sum(1 for v in [
                    bool(parsed_data.get("product_name")),
                    bool(parsed_data.get("active_substance")),
                    bool(parsed_data.get("authorization_date")),
                    bool(parsed_data.get("therapeutic_areas")),
                ]) + 3,
                "coverage_rate": round(
                    (sum(1 for v in [
                        bool(parsed_data.get("product_name")),
                        bool(parsed_data.get("active_substance")),
                        bool(parsed_data.get("authorization_date")),
                        bool(parsed_data.get("therapeutic_areas")),
                    ]) + 3) / 7 * 100, 1
                ),
            },
        }

        report_path = output_dir / "mapping_report.json"
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(mapping_report, f, ensure_ascii=False, indent=2)

        logger.info("[EMA-MCP] [MAPPING_REPORT] 映射报告已生成: %s (%.1f%%覆盖)", report_path, mapping_report["coverage_summary"]["coverage_rate"])
        return {**parsed_data, "_mapping_report_path": str(report_path)}

    @track_workflow_step(WorkflowStep.LLM_REPORT)
    async def step_llm_report(self, mapping_result: Dict[str, Any]) -> Dict[str, Any]:
        """Step7: 生成LLM分析报告(Markdown) - 独立于映射报告"""
        import config
        from llm_integration import generate_llm_report as gen_llm

        task_dir = mapping_result.get("task_dir", "")
        task_id = mapping_result.get("task_id", "unknown")

        if not task_dir:
            logger.warning("[EMA-MCP] [LLM_REPORT] 无task_dir，跳过LLM报告生成")
            return mapping_result

        sources_dir = Path(task_dir)
        output_dir = config.BASE_DIR / "outputs" / "05_EMA" / task_id
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            llm_result = await gen_llm(
                sources_dir=sources_dir,
                output_path=output_dir / "llm_report.md",
                source_type="ema"
            )

            logger.info("[EMA-MCP] [LLM_REPORT] LLM报告已生成: %s (完整度=%.0f%%)",
                       llm_result.get("report_path", "?"),
                       llm_result.get("completeness_score", 0) * 100)
            return {**mapping_result, "_llm_report_path": llm_result.get("report_path", "")}
        except Exception as e:
            logger.warning("[EMA-MCP] [LLM_REPORT] LLM报告生成失败，使用降级模板: %s", e)
            fallback_md = self._build_fallback_llm_report(mapping_result)
            llm_path = output_dir / "llm_report.md"
            with open(llm_path, 'w', encoding='utf-8') as f:
                f.write(fallback_md)
            return {**mapping_result, "_llm_report_path": str(llm_path)}

    def _build_fallback_llm_report(self, data: dict) -> str:
        """LLM不可用时生成的降级Markdown报告"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            f"# EMA 数据分析报告 - {data.get('drug_name', 'Unknown')}",
            "",
            f"> **生成时间**: {now}  |  **数据源**: European Medicines Agency (EMA)  |  **模式**: 降级（无LLM）",
            "",
            "---",
            "",
            "## 1. 执行摘要",
            "",
            f"本报告基于 EMA 数据库中关于 **{data.get('drug_name', '')}** 的公开评估数据进行整理。",
            f"- **商品名**: {data.get('product_name', 'N/A')}",
            f"- **活性成分**: {data.get('active_substance', 'N/A')}",
            f"- **批准日期**: {data.get('authorization_date', 'N/A')}",
            f"- **数据来源**: {data.get('source', 'N/A')}",
            f"- **查询状态**: {data.get('status', 'N/A')}",
            "",
            "## 2. 关键信息",
            "",
            "| 字段 | 值 | 来源 |",
            "|------|-----|------|",
            f"| 药品通用名 | {data.get('drug_name', 'N/A')} | EPAR |",
            f"| 商品名 | {data.get('product_name', 'N/A')} | EPAR |",
            f"| 活性成分 | {data.get('active_substance', 'N/A')} | EPAR |",
            f"| 批准日期 | {data.get('authorization_date', 'N/A')} | EPAR |",
            f"| 治疗领域 | {', '.join(data.get('therapeutic_areas', []) or ['N/A'])} | EMA ATC |",
            "",
            "## 3. 详细分析",
            "",
            "### 3.1 EPAR（欧洲公共评估报告）",
            "",
            f"药品 **{data.get('drug_name', '')}** 的 EPAR 报告已从 EMA 数据库获取。",
            "- EPAR 包含药品的全面科学评估信息",
            "- 包括质量、安全性和有效性数据",
            "",
            "### 3.2 SmPC（产品特性摘要）",
            "",
            f"- 可用 SmPC 文档数量: **{data.get('smpc_count', 0)}**",
            "- SmPC 提供医疗专业人员使用的详细处方信息",
            "",
            "## 4. 注意事项",
            "",
            "- ⚠️ 本报告为自动生成，未经人工审核",
            "- ⚠️ LLM 分析服务暂不可用，报告内容基于原始数据字段映射",
            "- 📅 数据获取时间请参考元数据文件",
            "",
            "---",
            f"*报告由 PharmaIntel EMA 工作流自动生成于 {now}*",
        ]
        return "\n".join(lines)

    @track_workflow_step(WorkflowStep.QUERY)
    async def query_epar(self, drug_name: str) -> Dict[str, Any]:
        """
        查询药品的EPAR（欧洲公共评估报告）

        Args:
            drug_name: 药品名称（英文或INN名称）

        Returns:
            包含EPAR数据的字典：
            {
                "status": "success",
                "drug_name": str,
                "product_name": str,
                "active_substance": str,
                "authorization_date": str,
                "epar_content": dict,
                "source": "mcp" or "api_fallback"
            }
        """
        logger.info(f"[EMA-MCP] [QUERY] 查询EPAR: {drug_name}, mcp_available={self.mcp_available}")

        if self.mcp_available and "query_epar" in self.mcp_tools:
            try:
                result = await self._query_with_retry(
                    lambda: self._call_mcp_tool("query_epar", {"drug_name": drug_name})
                )
                logger.debug(f"[EMA-MCP] EPAR MCP查询成功: {drug_name}, keys={list(result.keys()) if isinstance(result, dict) else type(result)}")
                return {
                    "status": "success",
                    "drug_name": drug_name,
                    **result,
                    "source": "mcp"
                }
            except EMAQueryError as mcp_err:
                logger.warning(f"[EMA-MCP] ⚠️ EPAR MCP查询失败[{mcp_err.error_type}]，降级到API: {mcp_err.message}")
            except Exception as mcp_err:
                logger.warning(f"[EMA-MCP] ⚠️ EPAR MCP查询异常，降级到API: {mcp_err}")

        logger.info(f"[EMA-MCP] 使用降级模式(API)查询EPAR: {drug_name}")
        return await self._fallback_epar_query(drug_name)

    @track_workflow_step(WorkflowStep.QUERY)
    async def query_smpc(self, drug_name: str) -> Dict[str, Any]:
        """
        查询药品的SmPC（产品特性摘要）PDF

        Args:
            drug_name: 药品名称

        Returns:
            包含SmPC数据和PDF路径的字典
        """
        logger.info(f"[EMA-MCP] [QUERY] 查询SmPC: {drug_name}, mcp_available={self.mcp_available}")

        if self.mcp_available and "download_smpc" in self.mcp_tools:
            try:
                result = await self._query_with_retry(
                    lambda: self._call_mcp_tool("download_smpc", {"drug_name": drug_name})
                )
                logger.debug(f"[EMA-MCP] SmPC MCP查询成功: {drug_name}, keys={list(result.keys()) if isinstance(result, dict) else type(result)}")
                return {
                    "status": "success",
                    "drug_name": drug_name,
                    **result,
                    "source": "mcp"
                }
            except EMAQueryError as mcp_err:
                logger.warning(f"[EMA-MCP] ⚠️ SmPC MCP查询失败[{mcp_err.error_type}]，降级到API: {mcp_err.message}")
            except Exception as mcp_err:
                logger.warning(f"[EMA-MCP] ⚠️ SmPC MCP查询异常，降级到API: {mcp_err}")

        logger.info(f"[EMA-MCP] 使用降级模式(API)查询SmPC: {drug_name}")
        return await self._fallback_smpc_query(drug_name)

    async def get_active_substances(self, drug_name: str) -> List[Dict[str, str]]:
        """获取活性物质信息列表"""
        if self.mcp_available and "get_active_substances" in self.mcp_tools:
            try:
                result = await self._call_mcp_tool("get_active_substances", {"drug_name": drug_name})
                return result.get("substances", [])
            except Exception as e:
                logger.warning(f"[EMA-MCP] 活性物质查询失败: {e}")
        
        return []

    async def get_therapeutic_areas(self, drug_name: str) -> List[str]:
        """获取治疗领域分类"""
        if self.mcp_available and "get_therapeutic_areas" in self.mcp_tools:
            try:
                result = await self._call_mcp_tool("get_therapeutic_areas", {"drug_name": drug_name})
                return result.get("areas", [])
            except Exception as e:
                logger.warning(f"[EMA-MCP] 治疗领域查询失败: {e}")
        
        return []

    async def _call_mcp_tool(self, tool_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """调用MCP工具（内部方法）"""
        tool_func = self.mcp_tools.get(tool_name)
        if tool_func and callable(tool_func):
            if asyncio.iscoroutinefunction(tool_func):
                return await tool_func(**params)
            else:
                return tool_func(**params)
        raise EMAQueryError(EMAQueryError.MCP_UNAVAILABLE, f"MCP工具 {tool_name} 不可用")

    async def _query_with_retry(self, query_fn, max_retries: int = 3, base_delay: float = 1.0):
        from .http_retry import retry_http_request

        retry_delays = tuple(base_delay * (2 ** i) for i in range(max_retries))
        try:
            return await retry_http_request(
                query_fn,
                max_retries=max_retries,
                retry_delays=retry_delays,
                retryable_exceptions=(EMAQueryError, Exception),
            )
        except EMAQueryError:
            raise
        except Exception as e:
            raise EMAQueryError(EMAQueryError.API_ERROR, f"未知查询错误: {e}", e)

    async def _persist_ema_data(self, drug_name: str, data: dict, task_id: str) -> Path:
        """
        使用增强版的 IndexManager 持久化 EMA 数据

        创建任务目录结构并保存原始JSON数据与元信息，
        通过磁盘写入验证确保数据完整持久化。

        Args:
            drug_name: 药品名称
            data: 待持久化的数据字典
            task_id: 任务唯一标识（如 "task_20260404_143000"）

        Returns:
            任务根目录路径 (Path对象)

        Raises:
            IOError: 磁盘写入或验证失败时抛出
        """
        import config

        manager = IndexManager(config.BASE_DIR / "sources")

        task_dir = manager.create_task_directory("ema", task_id)

        raw_file = task_dir / "raw_data.json"
        json_content = json.dumps(data, ensure_ascii=False, indent=2)
        with open(raw_file, 'w', encoding='utf-8') as f:
            f.write(json_content)
            f.flush()

        manager.verify_disk_write(raw_file, json_content)

        manager.generate_metadata(
            source_id="ema",
            task_id=task_id,
            metadata_info={
                "url": getattr(self, '_last_query_url', None),
                "status_code": getattr(self, '_last_status_code', None),
                "response_size": len(json_content),
                "drug_name": drug_name,
                "workflow_status": "completed",
            }
        )

        file_size = raw_file.stat().st_size
        logger.info(
            f"[EMA-MCP] ✓ EMA数据已持久化: dir={task_dir}, "
            f"file=raw_data.json, size={file_size}bytes"
        )
        return task_dir

    async def _fallback_epar_query(self, drug_name: str) -> Dict[str, Any]:
        """降级方案：通过现有EMA API查询EPAR（直接调用底层函数，避免递归）"""
        try:
            from . import ema as ema_module
            db = await ema_module._get_ema_db()
            records = db.get("data", [])
            if not records:
                return {"status": "not_found", "drug_name": drug_name, "source": "api_fallback", "note": "EMA数据库为空"}
            matched = ema_module._match_records(records, drug_name)
            if not matched:
                return {"status": "not_found", "drug_name": drug_name, "source": "api_fallback", "note": f"未找到 {drug_name} 的EPAR数据"}
            products, candidates = ema_module._partition_products(matched)
            if not products:
                return {
                    "status": "success", "drug_name": drug_name, "source": "api_fallback",
                    "identity_status": "candidate_only", "products": [], "total_count": 0,
                    "candidate_products": candidates, "candidate_count": len(candidates),
                    "note": "仅找到待核验候选，未确认目标成分身份；不选取首条作为目标产品。",
                }
            product = products[0]
            return {
                "status": "success",
                "identity_status": "identity_confirmed",
                "products": products,
                "total_count": len(products),
                "candidate_products": candidates,
                "candidate_count": len(candidates),
                "drug_name": drug_name,
                "product_name": product.get("product_name", drug_name),
                "active_substance": product.get("active_substance", ""),
                "authorization_date": product.get("authorization_date", ""),
                "epar_content": {
                    "product_info": product,
                    "all_products": products,
                    "db_total_records": len(records),
                },
                "source": "api_fallback",
                "note": f"使用EMA API降级查询（MCP不可用时），匹配 {len(products)} 条记录"
            }
        except Exception as e:
            return {
                "status": "error",
                "drug_name": drug_name,
                "error_detail": str(e),
                "source": "api_fallback",
                "note": f"EPAR查询异常: {e}"
            }

    async def _fallback_smpc_query(self, drug_name: str) -> Dict[str, Any]:
        """降级方案：通过现有EMA API下载SmPC（直接调用底层函数，避免递归）"""
        try:
            from . import ema as ema_module
            db = await ema_module._get_ema_db()
            records = db.get("data", [])
            if not records:
                return {"status": "not_found", "drug_name": drug_name, "source": "api_fallback", "note": "EMA数据库为空"}
            matched = ema_module._match_records(records, drug_name)
            if not matched:
                return {"status": "not_found", "drug_name": drug_name, "source": "api_fallback", "note": f"未找到 {drug_name} 的SmPC数据"}
            products, _ = ema_module._partition_products(matched)
            smpc_paths = []
            for product in products:
                smpc_path = product.get("smpc_pdf_path")
                if smpc_path:
                    from pathlib import Path
                    if Path(smpc_path).exists():
                        smpc_paths.append(smpc_path)
            if smpc_paths:
                return {
                    "status": "success",
                    "drug_name": drug_name,
                    "smpc_pdf_paths": smpc_paths,
                    "smpc_count": len(smpc_paths),
                    "source": "api_fallback",
                    "note": f"找到 {len(smpc_paths)} 个SmPC PDF文件"
                }
            return {
                "status": "not_found",
                "drug_name": drug_name,
                "source": "api_fallback",
                "note": f"未找到 {drug_name} 的SmPC PDF（匹配 {len(products)} 条产品记录但无PDF）"
            }
        except Exception as e:
            return {
                "status": "error",
                "drug_name": drug_name,
                "error_detail": str(e),
                "source": "api_fallback",
                "note": f"SmPC查询异常: {e}"
            }

    def is_available(self) -> bool:
        """检查MCP是否可用"""
        return self.mcp_available

    def get_status(self) -> Dict[str, Any]:
        """获取MCP客户端状态"""
        return {
            "mcp_available": self.mcp_available,
            "available_tools": list(self.mcp_tools.keys()) if self.mcp_available else [],
            "fallback_mode": not self.mcp_available,
            "initialized_at": datetime.now().isoformat()
        }


# 全局单例实例
_ema_mcp_client: Optional[EMAMCPClient] = None


def get_ema_mcp_client() -> EMAMCPClient:
    """获取EMA MCP客户端单例"""
    global _ema_mcp_client
    if _ema_mcp_client is None:
        _ema_mcp_client = EMAMCPClient()
    return _ema_mcp_client


async def query_ema_with_mcp(drug_name: str) -> Dict[str, Any]:
    """
    使用MCP集成的EMA查询函数（统一入口）

    同时查询EPAR和SmPC，返回合并结果。
    集成工作流追踪(WorkflowStep.FETCH)与强制持久化存储。

    Args:
        drug_name: 药品名称

    Returns:
        合并后的完整结果字典
    """
    import time

    client = get_ema_mcp_client()
    t0 = time.perf_counter()
    client._current_step = WorkflowStep.FETCH

    logger.info(f"[EMA-MCP] [FETCH] 统一查询入口: {drug_name}")

    try:
        epar_task = client.query_epar(drug_name)
        smpc_task = client.query_smpc(drug_name)

        epar_result, smpc_result = await asyncio.gather(epar_task, smpc_task, return_exceptions=True)

        if isinstance(epar_result, Exception):
            logger.warning(f"[EMA-MCP] EPAR查询异常: {epar_result}")
            epar_result = {"status": "error", "error_detail": str(epar_result)}
        if isinstance(smpc_result, Exception):
            logger.warning(f"[EMA-MCP] SmPC查询异常: {smpc_result}")
            smpc_result = {"status": "error", "error_detail": str(smpc_result)}

        combined_result = {
            "status": "success" if (epar_result.get("status") == "success" or
                                    smpc_result.get("status") == "success") else "not_found",
            "drug_name": drug_name,
            "source": "EMA (MCP Enhanced)",
            "identity_status": epar_result.get("identity_status", "unassessed"),
            "products": epar_result.get("products", []),
            "total_count": len(epar_result.get("products", [])),
            "candidate_products": epar_result.get("candidate_products", []),
            "candidate_count": len(epar_result.get("candidate_products", [])),
            "mcp_status": client.get_status(),
            "epar_data": epar_result,
            "smpc_data": smpc_result,
            "active_substances": await client.get_active_substances(drug_name),
            "therapeutic_areas": await client.get_therapeutic_areas(drug_name),
            "generated_at": datetime.now().isoformat(),
        }

        duration = round(time.perf_counter() - t0, 4)
        client._record_metric(WorkflowMetrics(
            step_name="query_ema_with_mcp",
            duration=duration,
            status="success",
            data_count=1,
            details={"drug_name": drug_name, "epar_status": epar_result.get("status"), "smpc_status": smpc_result.get("status")},
        ))
        logger.info(f"[EMA-MCP] [FETCH] 查询完成: {drug_name}, 耗时={duration}s, 状态={combined_result['status']}")

        task_id = f"ema_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        try:
            persist_dir = await client._persist_ema_data(drug_name, combined_result, task_id)
            combined_result["persist_dir"] = str(persist_dir)
            logger.debug(f"[EMA-MCP] 数据已持久化: {persist_dir}")
        except Exception as persist_err:
            logger.error(f"[EMA-MCP] ⚠️ 持久化失败（不影响返回结果）: {persist_err}")
            combined_result["persist_error"] = str(persist_err)

        from .force_persist import force_persist
        force_persist("ema_mcp_enhanced", drug_name, combined_result)

        return combined_result

    except Exception as e:
        duration = round(time.perf_counter() - t0, 4)
        client._record_metric(WorkflowMetrics(
            step_name="query_ema_with_mcp",
            duration=duration,
            status="error",
            error_message=str(e),
            details={"drug_name": drug_name},
        ))
        logger.error(f"[EMA-MCP] [FETCH] 查询失败: {drug_name}, 耗时={duration}s, error={e}")
        raise
