"""
sources/workflow_engine.py —— 7步数据源工作流引擎

Step1 KEYWORD→Step2 QUERY→Step3 FETCH→Step4 STORE→Step5 PARSE→Step6 MAPPING_REPORT→Step7 LLM_REPORT
装饰器模式包装现有数据源，零侵入，复用 DataSourceResult 接口。
"""

import asyncio
import functools
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Callable

from .base import DataSourceResult

logger = logging.getLogger(__name__)


class WorkflowStep(IntEnum):
    """7步工作流步骤（按执行顺序）"""
    KEYWORD = 1
    QUERY = 2
    FETCH = 3
    STORE = 4
    PARSE = 5
    MAPPING_REPORT = 6
    LLM_REPORT = 7

    def label(self) -> str:
        return _STEP_LABELS[self.value]


_STEP_LABELS = {
    1: "关键词准备", 2: "查询数据源", 3: "获取原始数据",
    4: "持久化存储", 5: "解析数据", 6: "生成映射报告", 7: "生成LLM报告",
}


@dataclass
class WorkflowMetrics:
    """单步执行指标"""
    step_name: str
    duration: float
    status: str  # success / error / skipped
    data_count: int = 0
    error_message: str | None = None
    details: dict = field(default_factory=dict)


def track_workflow_step(step: WorkflowStep):
    """
    工作流步骤追踪装饰器（支持 async/sync，性能损耗 <5%）。
    自动记录耗时、状态、数据量到 WorkflowMetrics。
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def _async(self: "BaseWorkflowEngine", *a, **kw) -> Any:
            self._current_step = step; t0 = time.perf_counter()
            try:
                r = await func(self, *a, **kw)
                self._record_metric(WorkflowMetrics(
                    step.name, round(time.perf_counter() - t0, 4), "success",
                    _infer_cnt(r), details={"args": _summarize_args(a, kw)},
                ))
                return r
            except Exception as e:
                self._record_metric(WorkflowMetrics(
                    step.name, round(time.perf_counter() - t0, 4), "error",
                    error_message=str(e), details={"args": _summarize_args(a, kw)},
                ))
                logger.error("[%s] 失败: %s", step.name, e); raise

        @functools.wraps(func)
        def _sync(self: "BaseWorkflowEngine", *a, **kw) -> Any:
            self._current_step = step; t0 = time.perf_counter()
            try:
                r = func(self, *a, **kw)
                self._record_metric(WorkflowMetrics(
                    step.name, round(time.perf_counter() - t0, 4), "success",
                    _infer_cnt(r), details={"args": _summarize_args(a, kw)},
                ))
                return r
            except Exception as e:
                self._record_metric(WorkflowMetrics(
                    step.name, round(time.perf_counter() - t0, 4), "error",
                    error_message=str(e), details={"args": _summarize_args(a, kw)},
                ))
                logger.error("[%s] 失败: %s", step.name, e); raise

        return _async if asyncio.iscoroutinefunction(func) else _sync
    return decorator


def _infer_cnt(r: Any) -> int:
    if isinstance(r, dict):
        for k in ("count", "products", "articles", "data"):
            v = r.get(k)
            if isinstance(v, int): return v
            if isinstance(v, list): return len(v)
        return 1 if r.get("status") == "success" else 0
    if isinstance(r, (list, tuple)): return len(r)
    return 0


def _summarize_args(args: tuple, kwargs: dict) -> str:
    parts = []
    if args: parts.append(f"args={len(args)}")
    if kwargs: parts.append(f"kwargs={list(kwargs.keys())}")
    return ", ".join(parts) or "(无)"


# ────────────────────────────────────────────
# BaseWorkflowEngine 抽象基类
# ────────────────────────────────────────────

class BaseWorkflowEngine(ABC):
    """
    数据源工作流引擎基类——定义7步标准接口 + 状态机 + execute_workflow() 编排。

    子类示例：
        class MyEngine(BaseWorkflowEngine):
            def __init__(self): super().__init__("MySource")
            @track_workflow_step(WorkflowStep.QUERY)
            async def step_query(self, drug_name): ...
            # 实现其余6个 step_* 方法...
    """

    def __init__(self, source_id: str):
        self.source_id = source_id
        self._current_step: WorkflowStep | None = None
        self._status: str = "idle"
        self._metrics_history: list[WorkflowMetrics] = []

    @property
    def current_step(self) -> WorkflowStep | None: return self._current_step

    @property
    def status(self) -> str: return self._status

    @property
    def metrics_history(self) -> list[WorkflowMetrics]: return list(self._metrics_history)

    def _record_metric(self, m: WorkflowMetrics) -> None: self._metrics_history.append(m)

    # ── 7步抽象接口 ──

    @abstractmethod
    async def step_keyword(self, drug_name: str) -> Any: ...

    @abstractmethod
    async def step_query(self, drug_name: str) -> DataSourceResult: ...

    @abstractmethod
    async def step_fetch(self, query_result: DataSourceResult) -> Any: ...

    @abstractmethod
    async def step_store(self, raw_data: Any) -> Any: ...

    @abstractmethod
    async def step_parse(self, stored_data: Any) -> Any: ...

    @abstractmethod
    async def step_mapping_report(self, parsed_data: Any) -> Any: ...

    @abstractmethod
    async def step_llm_report(self, mapping_result: Any) -> Any: ...

    # ── 核心编排：按顺序执行所有步骤 ──

    async def execute_workflow(
        self, drug_name: str, steps_range: tuple[int, int] | None = None,
    ) -> dict[str, Any]:
        """
        按7步顺序执行工作流。steps_range 如 (1,4) 仅执行 Step1~Step4，None 为全部。

        Returns: {status, source_id, drug_name, final_result, metrics, total_duration}
        """
        ALL_STEPS = [
            (WorkflowStep.KEYWORD, "step_keyword"),
            (WorkflowStep.QUERY, "step_query"),
            (WorkflowStep.FETCH, "step_fetch"),
            (WorkflowStep.STORE, "step_store"),
            (WorkflowStep.PARSE, "step_parse"),
            (WorkflowStep.MAPPING_REPORT, "step_mapping_report"),
            (WorkflowStep.LLM_REPORT, "step_llm_report"),
        ]
        steps = (
            ALL_STEPS[max(0, steps_range[0]-1) : min(len(ALL_STEPS), steps_range[1])]
            if steps_range else ALL_STEPS
        )
        if not steps:
            logger.warning("[%s] 步骤范围为空", self.source_id)
            return {"status": "skipped", "source_id": self.source_id}

        self._status = "running"; self._metrics_history.clear()
        t0 = time.perf_counter(); inp: Any = drug_name; final: Any = None
        try:
            for se, mn in steps:
                logger.info("[%s] Step%d.%s %s", self.source_id, se.value, se.name, se.label())
                final = await getattr(self, mn)(inp); inp = final
            self._status = "completed"
            return {"status": "completed", "source_id": self.source_id,
                    "drug_name": drug_name, "final_result": final,
                    "metrics": self._metrics_history,
                    "total_duration": round(time.perf_counter() - t0, 4)}
        except Exception as e:
            self._status = "failed"
            logger.error("[%s] 失败于 Step%s: %s", self.source_id, self._current_step, e)
            return {"status": "failed", "source_id": self.source_id,
                    "drug_name": drug_name, "final_result": final,
                    "metrics": self._metrics_history,
                    "total_duration": round(time.perf_counter() - t0, 4),
                    "error": str(e),
                    "failed_at": self._current_step.name if self._current_step else None}
