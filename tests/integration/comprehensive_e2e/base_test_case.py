# -*- coding: utf-8 -*-
"""
E2E 测试基类 - 提供统一的测试用例生命周期管理

包含属性:
  - test_id: 用例唯一标识
  - domain: 所属功能域
  - scenario_name: 场景名称
  - status: PASS / FAIL / BLOCK / SKIP
  - start_time / end_time / duration: 时间记录
  - error_message: 错误信息
  - evidence: 证据文件路径列表
  - performance_metrics: 性能指标字典
"""
import time
import json
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Dict, List, Optional

from tests.integration.comprehensive_e2e.logger_setup import get_framework_logger

logger = get_framework_logger()


class TestStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    BLOCK = "BLOCK"
    SKIP = "SKIP"


@dataclass
class TestResult:
    """单个测试用例的执行结果"""

    test_id: str = ""
    domain: str = ""
    scenario_name: str = ""
    status: TestStatus = TestStatus.SKIP
    start_time: str = ""
    end_time: str = ""
    duration: float = 0.0
    error_message: str = ""
    evidence: List[str] = field(default_factory=list)
    performance_metrics: Dict[str, Any] = field(default_factory=dict)
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        d = asdict(self)
        d["status"] = self.status.value
        return d

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2, default=str)


class BaseE2ETestCase:
    """
    E2E测试用例基类

    所有功能域测试用例均继承此类，提供统一的:
      - setup / teardown 生命周期
      - 结果记录与序列化
      - 证据文件管理
      - 性能指标收集
    """

    def __init__(self, test_id: str, domain: str, scenario_name: str):
        self.test_id = test_id
        self.domain = domain
        self.scenario_name = scenario_name
        self._result = TestResult(
            test_id=test_id,
            domain=domain,
            scenario_name=scenario_name,
        )
        self._output_dir: Optional[Path] = None
        self._start_ts: float = 0.0

    @property
    def result(self) -> TestResult:
        return self._result

    def set_output_dir(self, output_dir: Path):
        self._output_dir = output_dir

    def setup(self):
        """测试前置操作 - 子类可重写"""
        self._start_ts = time.time()
        self._result.start_time = datetime.now().isoformat()
        logger.info("[%s] SETUP 开始: %s", self.test_id, self.scenario_name)

    def teardown(self):
        """测试后置操作 - 子类可重写"""
        self._result.end_time = datetime.now().isoformat()
        self._result.duration = round(time.time() - self._start_ts, 3)
        logger.info("[%s] TEARDOWN 完成: %s (耗时 %.3fs)", self.test_id, self.scenario_name, self._result.duration)

    def mark_passed(self, details: Optional[Dict] = None):
        self._result.status = TestStatus.PASS
        if details:
            self._result.details.update(details)
        logger.info("[%s] ✅ PASS: %s", self.test_id, self.scenario_name)

    def mark_failed(self, error_message: str, details: Optional[Dict] = None):
        self._result.status = TestStatus.FAIL
        self._result.error_message = error_message
        if details:
            self._result.details.update(details)
        logger.error("[%s] ❌ FAIL: %s - %s", self.test_id, self.scenario_name, error_message)

    def mark_blocked(self, reason: str, details: Optional[Dict] = None):
        self._result.status = TestStatus.BLOCK
        self._result.error_message = reason
        if details:
            self._result.details.update(details)
        logger.warning("[%s] 🚫 BLOCK: %s - %s", self.test_id, self.scenario_name, reason)

    def mark_skipped(self, reason: str = ""):
        self._result.status = TestStatus.SKIP
        self._result.error_message = reason
        logger.info("[%s] ⏭️ SKIP: %s - %s", self.test_id, self.scenario_name, reason)

    def add_evidence(self, file_path: str):
        self._result.evidence.append(file_path)
        logger.debug("[%s] 添加证据: %s", self.test_id, file_path)

    def record_metric(self, key: str, value: Any):
        self._result.performance_metrics[key] = value

    def save_result_json(self, output_dir: Optional[Path] = None) -> Path:
        target = output_dir or self._output_dir
        if target is None:
            raise RuntimeError("未设置输出目录，请先调用 set_output_dir()")
        cases_dir = target / "test_cases"
        cases_dir.mkdir(parents=True, exist_ok=True)
        out_path = cases_dir / f"{self.test_id}.json"
        out_path.write_text(self._result.to_json(), encoding="utf-8")
        logger.debug("[%s] 结果已保存: %s", self.test_id, out_path)
        return out_path

    async def run_async(self) -> TestResult:
        """异步执行模板方法：setup → execute → teardown"""
        try:
            self.setup()
            await self.execute()
        except Exception as e:
            self.mark_failed(f"{type(e).__name__}: {str(e)}")
            logger.exception("[%s] 执行异常:", self.test_id)
        finally:
            self.teardown()
            if self._output_dir:
                self.save_result_json()
        return self._result

    def run_sync(self) -> TestResult:
        """同步执行模板方法"""
        try:
            self.setup()
            self.execute_sync()
        except Exception as e:
            self.mark_failed(f"{type(e).__name__}: {str(e)}")
            logger.exception("[%s] 执行异常:", self.test_id)
        finally:
            self.teardown()
            if self._output_dir:
                self.save_result_json()
        return self._result

    async def execute(self):
        """异步执行测试逻辑 - 子类必须实现"""
        raise NotImplementedError(f"{self.__class__.__name__}.execute() 未实现")

    def execute_sync(self):
        """同步执行测试逻辑 - 子类可重写"""
        import asyncio
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop and loop.is_running():
            self.mark_blocked("同步上下文中无法调用异步execute，请实现 execute_sync()")
            return
        return asyncio.run(self.execute())
