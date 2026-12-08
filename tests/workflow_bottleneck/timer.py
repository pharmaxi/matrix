"""
工作流计时器

提供装饰器和上下文管理器两种方式来记录工作流各阶段的耗时。
"""

import time
from enum import Enum
from contextlib import contextmanager
from functools import wraps
from typing import Dict, Any, Optional, Callable, List
from dataclasses import dataclass, field


class WorkflowPhase(Enum):
    """工作流阶段枚举"""
    COLLECT = "collect"
    PARSE = "parse"
    TRANSFORM = "transform"
    STORE = "store"


@dataclass
class PhaseTiming:
    """单个阶段的计时数据"""
    phase: WorkflowPhase
    start_time: float
    end_time: Optional[float] = None
    duration_ms: float = 0.0
    success: bool = True
    error: Optional[str] = None


@dataclass
class WorkflowTimingResult:
    """完整的工作流计时结果"""
    source_name: str
    drug_name: str
    phases: Dict[str, PhaseTiming] = field(default_factory=dict)
    total_time_ms: float = 0.0
    status: str = "success"
    error: Optional[str] = None
    
    def get_phase_duration(self, phase: WorkflowPhase) -> float:
        """获取指定阶段的耗时（毫秒）"""
        if phase.value in self.phases:
            return self.phases[phase.value].duration_ms
        return 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        phases_dict = {
            phase_name: {
                "duration_ms": timing.duration_ms,
                "success": timing.success,
                "error": timing.error
            }
            for phase_name, timing in self.phases.items()
        }
        
        return {
            "source_name": self.source_name,
            "drug_name": self.drug_name,
            "total_time_ms": self.total_time_ms,
            "phases": phases_dict,
            "status": self.status,
            "error": self.error
        }


class WorkflowTimer:
    """
    工作流计时器
    
    支持两种使用方式：
    1. 装饰器：@WorkflowTimer.phase("collect")
    2. 上下文管理器：with WorkflowTimer("source_name", "drug_name") as timer:
    
    示例：
        # 方式1：装饰器
        @WorkflowTimer.phase("collect")
        async def collect_data(source_name, drug_name):
            ...
        
        # 方式2：上下文管理器
        with WorkflowTimer("fda_openfda", "dapagliflozin") as timer:
            timer.start_phase(WorkflowPhase.COLLECT)
            # ... 执行采集操作 ...
            timer.end_phase(WorkflowPhase.COLLECT)
            
            timer.start_phase(WorkflowPhase.PARSE)
            # ... 执行解析操作 ...
            timer.end_phase(WorkflowPhase.PARSE)
    """
    
    _active_timers: Dict[str, 'WorkflowTimer'] = {}
    
    def __init__(self, source_name: str, drug_name: str):
        """
        初始化工作流计时器
        
        Args:
            source_name: 数据源名称（如 "fda_openfda"）
            drug_name: 药品名称（如 "dapagliflozin"）
        """
        self.source_name = source_name
        self.drug_name = drug_name
        self.result = WorkflowTimingResult(
            source_name=source_name,
            drug_name=drug_name
        )
        self._current_phase: Optional[WorkflowPhase] = None
        self._phase_stack: List[WorkflowPhase] = []
        self.total_start_time: float = 0.0
    
    def __enter__(self) -> 'WorkflowTimer':
        """上下文管理器入口"""
        timer_key = f"{self.source_name}:{self.drug_name}"
        WorkflowTimer._active_timers[timer_key] = self
        self.result.total_start_time = time.time()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器出口"""
        if hasattr(self, 'total_start_time'):
            self.result.total_time_ms = (time.time() - self.result.total_start_time) * 1000
        
        timer_key = f"{self.source_name}:{self.drug_name}"
        if timer_key in WorkflowTimer._active_timers:
            del WorkflowTimer._active_timers[timer_key]
        
        if exc_type:
            self.result.status = "error"
            self.result.error = str(exc_val)
        return False
    
    def start_phase(self, phase: WorkflowPhase):
        """
        开始一个阶段计时
        
        Args:
            phase: 工作流阶段
        """
        self._current_phase = phase
        self._phase_stack.append(phase)
        
        timing = PhaseTiming(
            phase=phase,
            start_time=time.time()
        )
        self.result.phases[phase.value] = timing
    
    def end_phase(self, phase: Optional[WorkflowPhase] = None, 
                  success: bool = True, error: Optional[str] = None):
        """
        结束当前阶段或指定阶段计时
        
        Args:
            phase: 要结束的阶段（如果为None则结束当前阶段）
            success: 阶段是否成功完成
            error: 错误信息（如果有）
        """
        if phase is None:
            phase = self._current_phase
        
        if phase and phase.value in self.result.phases:
            timing = self.result.phases[phase.value]
            timing.end_time = time.time()
            timing.duration_ms = (timing.end_time - timing.start_time) * 1000
            timing.success = success
            timing.error = error
            
            if self._phase_stack and self._phase_stack[-1] == phase:
                self._phase_stack.pop()
                self._current_phase = self._phase_stack[-1] if self._phase_stack else None
    
    @classmethod
    def get_active_timer(cls, source_name: str, drug_name: str) -> Optional['WorkflowTimer']:
        """
        获取当前活跃的计时器实例
        
        Args:
            source_name: 数据源名称
            drug_name: 药品名称
            
        Returns:
            计时器实例，如果不存在则返回 None
        """
        timer_key = f"{source_name}:{drug_name}"
        return cls._active_timers.get(timer_key)
    
    @staticmethod
    def phase(phase_name: str):
        """
        装饰器工厂：记录函数执行时间作为指定阶段
        
        用法：
            @WorkflowTimer.phase("collect")
            async def my_collect_function(source_name, drug_name):
                ...
        
        Args:
            phase_name: 阶段名称（"collect", "parse", "transform", "store"）
        
        Returns:
            装饰器函数
        """
        def decorator(func: Callable) -> Callable:
            @wraps(func)
            def sync_wrapper(*args, **kwargs):
                source_name = kwargs.get('source_name', args[0] if args else 'unknown')
                drug_name = kwargs.get('drug_name', args[1] if len(args) > 1 else 'unknown')
                
                timer = WorkflowTimer.get_active_timer(source_name, drug_name)
                
                try:
                    phase = WorkflowPhase(phase_name)
                    if timer:
                        timer.start_phase(phase)
                    
                    result = func(*args, **kwargs)
                    
                    if timer:
                        timer.end_phase(phase, success=True)
                    
                    return result
                except Exception as e:
                    if timer:
                        timer.end_phase(phase, success=False, error=str(e))
                    raise
            
            @wraps(func)
            async def async_wrapper(*args, **kwargs):
                source_name = kwargs.get('source_name', args[0] if args else 'unknown')
                drug_name = kwargs.get('drug_name', args[1] if len(args) > 1 else 'unknown')
                
                timer = WorkflowTimer.get_active_timer(source_name, drug_name)
                
                try:
                    phase = WorkflowPhase(phase_name)
                    if timer:
                        timer.start_phase(phase)
                    
                    result = await func(*args, **kwargs)
                    
                    if timer:
                        timer.end_phase(phase, success=True)
                    
                    return result
                except Exception as e:
                    if timer:
                        timer.end_phase(phase, success=False, error=str(e))
                    raise
            
            import asyncio
            if asyncio.iscoroutinefunction(func):
                return async_wrapper
            else:
                return sync_wrapper
        
        return decorator
    
    @contextmanager
    def time_phase(self, phase: WorkflowPhase):
        """
        上下文管理器方式记录单个阶段耗时
        
        用法：
            with timer.time_phase(WorkflowPhase.COLLECT):
                # ... 执行采集操作 ...
        
        Args:
            phase: 工作流阶段
        """
        self.start_phase(phase)
        try:
            yield
            self.end_phase(phase, success=True)
        except Exception as e:
            self.end_phase(phase, success=False, error=str(e))
            raise


def create_workflow_timer(source_name: str, drug_name: str) -> WorkflowTimer:
    """
    工厂函数：创建新的工作流计时器
    
    Args:
        source_name: 数据源名称
        drug_name: 药品名称
    
    Returns:
        WorkflowTimer 实例
    """
    return WorkflowTimer(source_name, drug_name)
