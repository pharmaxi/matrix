"""
sources/workflow_scheduler.py —— 双模式工作流调度器

模式对比：Debug=串行/遇错停/详细表格；Production=并发(asyncio.gather)/跳过继续/进度条
"""

import asyncio
import logging
import sys
import time
from dataclasses import dataclass, field
from typing import Any

from .workflow_engine import BaseWorkflowEngine, WorkflowMetrics
from quality_pipeline.loop_detector import LoopDetector
from quality_pipeline.circuit_breaker import CircuitBreaker, CircuitState, CircuitOpenError

logger = logging.getLogger(__name__)


@dataclass
class WorkflowConfig:
    """工作流调度配置（mode: production | debug）"""
    mode: str
    source_id: str | None = None           # debug 模式指定单一数据源
    steps_range: tuple[int, int] | None = None  # 步骤范围如 (1,4)
    quality_gate: bool = True

    def __post_init__(self):
        if self.mode not in ("production", "debug"):
            raise ValueError(f"mode 必须为 'production' 或 'debug'，当前: {self.mode!r}")

    @property
    def is_debug(self) -> bool: return self.mode == "debug"

    @property
    def is_production(self) -> bool: return self.mode == "production"

    @property
    def log_level(self) -> int: return logging.DEBUG if self.is_debug else logging.INFO

    @property
    def error_policy(self) -> str:
        return "stop_on_error" if self.is_debug else "continue_on_error"

    @property
    def quality_gate_strict(self) -> bool: return self.is_debug


class WorkflowScheduler:
    """
    双模式工作流调度器 —— 管理 engine 注册表，统一收集结果和指标。

    使用：
        cfg = WorkflowConfig(mode="debug", source_id="FDA")
        sch = WorkflowScheduler(cfg)
        sch.register_engine(MyFDAEngine())
        result = await sch.run("oseltamivir")
    """

    def __init__(self, config: WorkflowConfig):
        self.config = config
        self._engines: dict[str, BaseWorkflowEngine] = {}
        self.loop_detector = LoopDetector(max_history=100, max_same_requests=2)
        self.circuit_breakers: dict[str, CircuitBreaker] = {}

    def register_engine(self, engine: BaseWorkflowEngine) -> None:
        self._engines[engine.source_id] = engine
        logger.debug("已注册引擎: %s", engine.source_id)

    def _check_loop_detection(self, source_id: str, drug_name: str) -> bool:
        """检查是否为重复循环请求。返回 True 表示应跳过"""
        request_fingerprint = f"{source_id}:{drug_name}"
        is_loop, reason = self.loop_detector.check({"fingerprint": request_fingerprint})
        if is_loop:
            logger.warning(f"⚠️ 循环检测跳过: {reason}")
            return True
        return False

    def _record_request(self, source_id: str, drug_name: str, result: Any):
        """记录请求结果到循环检测器"""
        request_fingerprint = f"{source_id}:{drug_name}"
        self.loop_detector.record({"fingerprint": request_fingerprint}, result)

    def _handle_workflow_result(self, source_id: str, success: bool):
        """记录成功/失败到熔断器，并在触发时生成诊断报告"""
        if source_id not in self.circuit_breakers:
            self.circuit_breakers[source_id] = CircuitBreaker(
                name=f"CB_{source_id}",
                failure_threshold=2,
                recovery_timeout=300
            )
        cb = self.circuit_breakers[source_id]
        if success:
            cb._on_success()
        else:
            cb._on_failure(Exception("workflow_failed"))
            if cb.state == CircuitState.OPEN:
                logger.error(f"🔴 熔断触发! 数据源 [{source_id}] 连续失败达到阈值")
                from quality_pipeline.diagnostic_reporter import DiagnosticReporter
                reporter = DiagnosticReporter()
                report_path = reporter.generate_report(
                    title=f"[CIRCUIT_BREAKER] {source_id} - 连续失败{cb._failure_count}次",
                    errors=[{
                        "step": source_id,
                        "error_type": "circuit_breaker_triggered",
                        "message": f"连续失败 {cb._failure_count} 次达到阈值",
                        "severity": "critical"
                    }],
                    metrics={"failure_count": cb._failure_count, "threshold": cb.failure_threshold},
                    workflow_steps=[{
                        "step": source_id,
                        "status": "failed",
                        "duration": 0,
                        "detail": f"circuit breaker OPEN, failures={cb._failure_count}"
                    }],
                    recommendations=[
                        f"数据源 [{source_id}] 连续失败 {cb._failure_count} 次，已自动熔断",
                        f"冷却时间 {cb.recovery_timeout} 秒后将尝试恢复",
                        "请检查该数据源的可用性和网络连接"
                    ]
                )
                logger.info(f"📝 诊断报告已生成: {report_path}")
                raise CircuitOpenError(
                    f"Circuit breaker OPEN for {source_id}, "
                    f"failures: {cb._failure_count}",
                    breaker_name=source_id
                )

    async def run(self, drug_name: str) -> dict[str, Any]:
        """主入口：根据 config.mode 分发到 production 或 debug 执行"""
        return await self._run_production(drug_name) if self.config.is_production else await self._run_debug(drug_name)

    # ── Production：asyncio.gather 并发 ──

    async def _run_production(self, drug_name: str) -> dict[str, Any]:
        engines_list = list(self._engines.items())
        total = len(engines_list)
        if not total:
            logger.warning("[Production] 无注册引擎")
            return {"mode": "production", "drug_name": drug_name, "results": {}, "summary": {}}

        t0 = time.perf_counter()
        sr = f"Step{self.config.steps_range[0]}-{self.config.steps_range[1]}" if self.config.steps_range else "全部"
        logger.info("[Production] 并发 %d 源 → %s (%s)", total, drug_name, sr)

        async def _one(sid: str, eng: BaseWorkflowEngine) -> tuple[str, dict]:
            if self._check_loop_detection(sid, drug_name):
                return sid, {"status": "skipped", "reason": "loop_detected"}
            try:
                result = await eng.execute_workflow(drug_name, steps_range=self.config.steps_range)
                self._record_request(sid, drug_name, result)
                self._handle_workflow_result(sid, success=True)
                return sid, result
            except CircuitOpenError as e:
                logger.error("[Production] %s 熔断触发: %s", sid, e)
                return sid, {"status": "circuit_open", "error": str(e), "source_id": sid}
            except Exception as e:
                logger.error("[Production] %s 异常: %s", sid, e)
                self._record_request(sid, drug_name, {"error": str(e)})
                try:
                    self._handle_workflow_result(sid, success=False)
                except CircuitOpenError:
                    raise
                return sid, {"status": "failed", "source_id": sid, "error": str(e), "metrics": []}

        gathered = await asyncio.gather(*[_one(s, e) for s, e in engines_list], return_exceptions=False)
        results: dict[str, dict] = {}; ok = fail = 0
        bar_len = 30
        for i, (sid, res) in enumerate(gathered, 1):
            results[sid] = res
            if res.get("status") == "completed": ok += 1
            elif res.get("status") in ("failed", "circuit_open"): fail += 1
            else: fail += 1
            el = round(time.perf_counter() - t0, 1)
            filled = int(bar_len * i / total)
            sys.stdout.write(f"\r  [{'#'*filled}{'.'*(bar_len-filled)}] {i}/{total} {sid:>12s} {res.get('status','?'):<10s} {el}s")
            sys.stdout.flush()
        sys.stdout.write("\n")

        te = round(time.perf_counter() - t0, 4)
        logger.info("[Production] 完成 ✓ ok=%d fail=%d %.2fs", ok, fail, te)
        return {"mode": "production", "drug_name": drug_name, "results": results,
                "summary": {"total_sources": total, "success": ok, "failed": fail, "total_duration": te}}

    # ── Debug：串行 + 详细表格 ──

    async def _run_debug(self, drug_name: str) -> dict[str, Any]:
        tid = self.config.source_id
        if tid is None or tid not in self._engines:
            if len(self._engines) == 1:
                tid = next(iter(self._engines))
            else:
                raise ValueError(f"[Debug] 未找到引擎 '{tid}'，可用: {list(self._engines.keys()) or '(无)'}")

        if self._check_loop_detection(tid, drug_name):
            return {"mode": "debug", "drug_name": drug_name,
                    "results": {tid: {"status": "skipped", "reason": "loop_detected"}},
                    "summary": {"total_sources": 1, "success": 0, "failed": 0, "total_duration": 0,
                                "quality_control": "loop_detected"}}

        engine = self._engines[tid]; t0 = time.perf_counter()
        sd = f"Step{self.config.steps_range[0]}-{self.config.steps_range[1]}" if self.config.steps_range else "全部7步"
        logger.info("[Debug] 串行 %s → %s (%s)", tid, drug_name, sd)
        print(f"\n{'═'*70}\n  🔍 [Debug] {tid}  |  {drug_name}  |  {sd}\n{'═'*70}")
        try:
            result = await engine.execute_workflow(drug_name, steps_range=self.config.steps_range)
            self._record_request(tid, drug_name, result)
            self._handle_workflow_result(tid, success=True)
        except Exception as e:
            te = round(time.perf_counter() - t0, 4)
            logger.error("[Debug] %s 异常: %s", tid, e)
            self._record_request(tid, drug_name, {"error": str(e)})
            try:
                self._handle_workflow_result(tid, success=False)
            except CircuitOpenError:
                raise
            return {"mode": "debug", "drug_name": drug_name,
                    "results": {tid: {"status": "failed", "error": str(e)}},
                    "summary": {"total_duration": te}}
        te = round(time.perf_counter() - t0, 4)
        self._print_table(tid, result.get("metrics", []), te)
        st_ok = result.get("status") == "completed"
        return {"mode": "debug", "drug_name": drug_name, "results": {tid: result},
                "summary": {"total_sources": 1, "success": int(st_ok), "failed": int(not st_ok), "total_duration": te}}

    def _print_table(self, sid: str, metrics: list[WorkflowMetrics], td: float) -> None:
        hdr = f"  {'步骤':<16} {'状态':<8} {'耗时(s)':>8} {'数据量':>6}  备注"
        sep = f"  {'─'*16} {'─'*8} {'─'*8} {'─'*6}  {'─'*20}"
        print(f"\n{hdr}\n{sep}")
        for m in metrics:
            icon = {"success": "✓", "error": "✗", "skipped": "⊘"}.get(m.status, "?")
            note = ""
            if m.status == "error":
                msg = m.error_message or ""; note = msg[:28] + "..." if len(msg) > 28 else msg
            elif m.data_count > 0: note = f"{m.data_count} 条"
            print(f"  {m.step_name:<16} {icon:<8} {m.duration:>8.4f} {m.data_count:>6}  {note}")
        print(f"{sep}\n  总计: {td:.4f}s  |  步骤数: {len(metrics)}\n{'═'*70}\n")
