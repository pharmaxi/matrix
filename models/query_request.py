"""
models/query_request.py
=======================
标准化查询请求模型

提供统一的查询参数定义，包括：
  - 数据源类型枚举
  - 语言代码枚举
  - 查询请求数据类
  - 查询结果数据类

设计原则：
  - 类型安全：使用 dataclass + enum 确保类型约束
  - 可扩展：支持自定义查询选项和质量要求
  - 可序列化：支持 JSON 序列化/反序列化
  - 自动验证：通过 __post_init__ 进行参数校验
"""

from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum
import uuid
import json


class DataSourceType(Enum):
    """数据源类型枚举"""
    CDE_REF_LISTED = "cde_reflisted"
    FDA_DRUGS = "fda_drugs"
    FDA_GUIDANCE = "fda_guidance"
    EMA = "ema"
    PMDA = "pmda"
    NMPA = "nmpa"
    PUBMED = "pubmed"
    HEALTH_CANADA = "health_canada"
    DAILYMED = "dailymed"
    ICH_M13A = "ich_m13a"
    FDA_REVIEW = "fda_review"
    CDE_TRIALS = "cde_trials"
    CDE_YZXpj = "cde_yzxpj"


class LanguageCode(Enum):
    """语言代码枚举"""
    ZH = "zh"
    EN = "en"
    JA = "ja"


class QueryStatus(Enum):
    """查询状态枚举"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


@dataclass
class QueryRequest:
    """
    标准化的查询请求模型

    Attributes:
        drug_name: 主要药品名称（必填）
        aliases: 别名列表（用于多名称匹配）
        language: 查询输出语言（默认中文）
        data_sources: 指定数据源列表（空=全部启用）
        enable_cache: 是否启用缓存
        timeout_seconds: 单个数据源超时时间（秒）
        max_results_per_source: 每个数据源最大返回结果数
        require_full_text: 是否要求全文（如PDF）
        min_data_quality_score: 最低质量分数阈值 (0-1)
        query_id: 唯一查询标识符（自动生成）
        created_at: 创建时间戳

    Example:
        >>> request = QueryRequest(drug_name="奥司他韦")
        >>> request.query_id
        'a1b2c3d4'
        >>> request.data_sources
        []
    """
    drug_name: str
    aliases: List[str] = field(default_factory=list)
    language: LanguageCode = LanguageCode.ZH
    data_sources: List[DataSourceType] = field(default_factory=list)

    enable_cache: bool = True
    timeout_seconds: int = 30
    max_results_per_source: int = 10

    require_full_text: bool = False
    min_data_quality_score: float = 0.7

    query_id: str = field(default="")
    created_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self):
        """初始化后处理：自动生成query_id，校验参数"""
        if not self.query_id:
            self.query_id = str(uuid.uuid4())[:8]

        if not self.drug_name or not self.drug_name.strip():
            raise ValueError("drug_name 不能为空")

        if self.min_data_quality_score < 0 or self.min_data_quality_score > 1:
            raise ValueError("min_data_quality_score 必须在 0-1 范围内")

        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds 必须大于 0")

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（用于序列化）"""
        data = asdict(self)
        data['language'] = self.language.value if isinstance(self.language, LanguageCode) else self.language
        data['data_sources'] = [ds.value if isinstance(ds, DataSourceType) else ds for ds in self.data_sources]
        data['created_at'] = self.created_at.isoformat() if isinstance(self.created_at, datetime) else str(self.created_at)
        return data

    def to_json(self, indent: int = 2) -> str:
        """转换为 JSON 字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'QueryRequest':
        """从字典创建实例（反序列化）"""
        if 'language' in data and isinstance(data['language'], str):
            data['language'] = LanguageCode(data['language'])

        if 'data_sources' in data and isinstance(data['data_sources'], list):
            data['data_sources'] = [DataSourceType(ds) if isinstance(ds, str) else ds for ds in data['data_sources']]

        if 'created_at' in data and isinstance(data['created_at'], str):
            data['created_at'] = datetime.fromisoformat(data['created_at'])

        return cls(**data)

    @classmethod
    def from_json(cls, json_str: str) -> 'QueryRequest':
        """从 JSON 字符串创建实例"""
        data = json.loads(json_str)
        return cls.from_dict(data)

    def get_all_names(self) -> List[str]:
        """获取所有名称（主名+别名）用于匹配"""
        names = [self.drug_name]
        names.extend(self.aliases)
        return list(set(names))

    def is_source_enabled(self, source_type: DataSourceType) -> bool:
        """检查指定数据源是否启用"""
        if not self.data_sources:
            return True
        return source_type in self.data_sources


@dataclass
class QueryResult:
    """
    标准化的查询结果模型

    Attributes:
        query_id: 关联的查询ID
        datasource_id: 数据源标识
        datasource_name: 数据源显示名称
        status: 查询状态
        data: 查询结果数据（字典或列表）
        quality_score: 质量评分 (0-1)
        error_message: 错误信息（如有）
        execution_time_ms: 执行耗时（毫秒）
        timestamp: 结果生成时间
        metadata: 额外元数据
    """
    query_id: str
    datasource_id: str
    datasource_name: str = ""
    status: QueryStatus = QueryStatus.PENDING
    data: Any = None
    quality_score: float = 0.0
    error_message: str = ""
    execution_time_ms: int = 0
    timestamp: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        data = {
            'query_id': self.query_id,
            'datasource_id': self.datasource_id,
            'datasource_name': self.datasource_name,
            'status': self.status.value if isinstance(self.status, QueryStatus) else self.status,
            'data': self.data,
            'quality_score': self.quality_score,
            'error_message': self.error_message,
            'execution_time_ms': self.execution_time_ms,
            'timestamp': self.timestamp.isoformat() if isinstance(self.timestamp, datetime) else str(self.timestamp),
            'metadata': self.metadata,
        }
        return data

    def to_json(self, indent: int = 2) -> str:
        """转换为 JSON 字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent, default=str)

    @property
    def is_success(self) -> bool:
        """判断查询是否成功"""
        return self.status == QueryStatus.COMPLETED

    @property
    def has_data(self) -> bool:
        """判断是否有有效数据"""
        if self.data is None:
            return False
        if isinstance(self.data, dict):
            return len(self.data) > 0
        if isinstance(self.data, list):
            return len(self.data) > 0
        return True


@dataclass
class StandardizedQueryResponse:
    """
    标准化查询响应（聚合所有数据源的结果）

    Attributes:
        query_request: 原始查询请求
        results: 各数据源的查询结果列表
        overall_status: 整体状态
        total_sources: 总数据源数
        success_count: 成功数
        failed_count: 失败数
        start_time: 查询开始时间
        end_time: 查询结束时间
        total_execution_time_ms: 总执行时间（毫秒）
    """
    query_request: QueryRequest
    results: List[QueryResult] = field(default_factory=list)
    overall_status: QueryStatus = QueryStatus.PENDING
    total_sources: int = 0
    success_count: int = 0
    partial_count: int = 0
    failed_count: int = 0
    start_time: datetime = field(default_factory=datetime.now)
    end_time: Optional[datetime] = None
    total_execution_time_ms: int = 0

    def add_result(self, result: QueryResult):
        """添加单个数据源的查询结果"""
        self.results.append(result)
        self._update_statistics()

    def _update_statistics(self):
        """更新统计信息"""
        self.total_sources = len(self.results)
        self.success_count = sum(1 for r in self.results if r.is_success)
        self.partial_count = sum(1 for r in self.results if r.status == QueryStatus.PARTIAL)
        self.failed_count = sum(1 for r in self.results if r.status == QueryStatus.FAILED)

        if not self.total_sources:
            self.overall_status = QueryStatus.PENDING
        elif any(r.status in (QueryStatus.PENDING, QueryStatus.RUNNING) for r in self.results):
            self.overall_status = QueryStatus.RUNNING
        elif self.success_count == self.total_sources:
            self.overall_status = QueryStatus.COMPLETED
        elif self.failed_count == self.total_sources:
            self.overall_status = QueryStatus.FAILED
        elif self.success_count > 0 or self.partial_count > 0:
            self.overall_status = QueryStatus.PARTIAL
        else:
            self.overall_status = QueryStatus.RUNNING

    def finalize(self):
        """完成查询，记录结束时间和总耗时"""
        self.end_time = datetime.now()
        if self.start_time:
            delta = self.end_time - self.start_time
            self.total_execution_time_ms = int(delta.total_seconds() * 1000)
        self._update_statistics()

    def get_result_by_datasource(self, datasource_id: str) -> Optional[QueryResult]:
        """根据数据源ID获取结果"""
        for result in self.results:
            if result.datasource_id == datasource_id:
                return result
        return None

    def get_successful_results(self) -> List[QueryResult]:
        """获取所有成功的结果"""
        return [r for r in self.results if r.is_success]

    def get_failed_results(self) -> List[QueryResult]:
        """获取所有失败的结果"""
        return [r for r in self.results if r.status == QueryStatus.FAILED]

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'query_request': self.query_request.to_dict(),
            'results': [r.to_dict() for r in self.results],
            'overall_status': self.overall_status.value if isinstance(self.overall_status, QueryStatus) else self.overall_status,
            'total_sources': self.total_sources,
            'success_count': self.success_count,
            'partial_count': self.partial_count,
            'failed_count': self.failed_count,
            'start_time': self.start_time.isoformat() if self.start_time else None,
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'total_execution_time_ms': self.total_execution_time_ms,
        }

    def to_json(self, indent: int = 2) -> str:
        """转换为 JSON 字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent, default=str)


if __name__ == "__main__":
    print("=" * 60)
    print("测试 QueryRequest 模型")
    print("=" * 60)

    req = QueryRequest(
        drug_name="奥司他韦",
        aliases=["Oseltamivir", "达菲"],
        language=LanguageCode.ZH,
        timeout_seconds=25
    )

    print(f"✓ 创建查询请求:")
    print(f"  药品名: {req.drug_name}")
    print(f"  别名: {req.aliases}")
    print(f"  查询ID: {req.query_id}")
    print(f"  语言: {req.language.value}")
    print(f"  所有名称: {req.get_all_names()}")

    print(f"\n✓ 序列化为JSON:")
    print(req.to_json())

    print(f"\n✓ 反序列化:")
    req2 = QueryRequest.from_json(req.to_json())
    print(f"  恢复后的药品名: {req2.drug_name}")
    print(f"  恢复后的查询ID: {req2.query_id}")

    print("\n" + "=" * 60)
    print("测试 QueryResult 模型")
    print("=" * 60)

    result = QueryResult(
        query_id=req.query_id,
        datasource_id="fda_drugs",
        datasource_name="FDA Drugs",
        status=QueryStatus.COMPLETED,
        data={"generic_name": "Oseltamivir", "brand_name": "Tamiflu"},
        quality_score=0.95,
        execution_time_ms=1200
    )

    print(f"✓ 创建查询结果:")
    print(f"  数据源: {result.datasource_name}")
    print(f"  状态: {result.status.value}")
    print(f"  质量: {result.quality_score}")
    print(f"  成功: {result.is_success}")

    print("\n" + "=" * 60)
    print("所有测试通过 ✓")
    print("=" * 60)
