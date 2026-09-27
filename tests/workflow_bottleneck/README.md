# 工作流计时与卡点检测框架

## 概述

本框架提供完整的工作流计时、卡点检测和报告生成功能，用于监控和优化数据源查询的各个阶段性能。

## 核心组件

### 1. WorkflowTimer - 工作流计时器

支持两种使用方式：

#### 方式1：上下文管理器

```python
from tests.workflow_bottleneck import WorkflowTimer, WorkflowPhase

with WorkflowTimer("fda_openfda", "dapagliflozin") as timer:
    timer.start_phase(WorkflowPhase.COLLECT)
    # ... 执行采集操作 ...
    timer.end_phase(WorkflowPhase.COLLECT)
    
    timer.start_phase(WorkflowPhase.PARSE)
    # ... 执行解析操作 ...
    timer.end_phase(WorkflowPhase.PARSE)
    
    timer.start_phase(WorkflowPhase.TRANSFORM)
    # ... 执行转换操作 ...
    timer.end_phase(WorkflowPhase.TRANSFORM)
    
    timer.start_phase(WorkflowPhase.STORE)
    # ... 执行存储操作 ...
    timer.end_phase(WorkflowPhase.STORE)

# 获取计时结果
result = timer.result
print(f"总耗时: {result.total_time_ms}ms")
print(f"采集阶段: {result.get_phase_duration(WorkflowPhase.COLLECT)}ms")
```

#### 方式2：time_phase 上下文管理器

```python
with WorkflowTimer("ema_epar", "dapagliflozin") as timer:
    with timer.time_phase(WorkflowPhase.COLLECT):
        # ... 执行采集操作 ...
        pass
    
    with timer.time_phase(WorkflowPhase.PARSE):
        # ... 执行解析操作 ...
        pass
```

#### 方式3：装饰器

```python
from tests.workflow_bottleneck import WorkflowTimer

@WorkflowTimer.phase("collect")
async def collect_data(source_name, drug_name):
    # ... 采集逻辑 ...
    pass
```

### 2. BottleneckDetector - 卡点检测器

自动检测各阶段是否超过预定义的阈值。

```python
from tests.workflow_bottleneck import BottleneckDetector

# 创建检测器（使用默认阈值）
detector = BottleneckDetector()

# 添加计时结果
detector.add_timing_result(timer.result)

# 执行检测
bottlenecks = detector.detect_bottlenecks()

# 获取摘要统计
summary = detector.get_summary()
print(f"健康评分: {summary['health_score']}")
print(f"检测到的卡点数: {summary['total_bottlenecks_detected']}")
```

#### 默认阈值配置

| 阶段 | 阈值 | 说明 |
|------|------|------|
| collect | 30s (30000ms) | 采集阶段（网络请求 → 响应接收） |
| parse | 15s (15000ms) | 解析阶段（原始数据 → 结构化提取） |
| transform | 5s (5000ms) | 转换阶段（字段映射 → 标准化） |
| store | 3s (3000ms) | 存储阶段（sources 文件写入） |

#### 自定义阈值

```python
from tests.workflow_bottleneck.detector import BottleneckConfig

custom_config = BottleneckConfig(thresholds={
    WorkflowPhase.COLLECT.value: 10000.0,  # 10s
    WorkflowPhase.PARSE.value: 5000.0,      # 5s
    WorkflowPhase.TRANSFORM.value: 2000.0,   # 2s
    WorkflowPhase.STORE.value: 1000.0,       # 1s
})

detector = BottleneckDetector(config=custom_config)
```

### 3. BottleneckReportGenerator - 报告生成器

生成 JSON 格式的卡点检测报告。

```python
from tests.workflow_bottleneck import BottleneckReportGenerator

generator = BottleneckReportGenerator(drug_name="达格列净片")

# 添加工作流数据
generator.add_workflow_data(timer.result, detector)

# 生成报告
report = generator.generate_report()

# 输出 JSON
print(report.to_json())

# 保存到文件
report.save_to_file("bottleneck_report.json")
```

### 4. BottleneckType - 卡点类型枚举

定义了8种卡点类型：

- `NETWORK_TIMEOUT` - 网络超时
- `PARSE_FAILURE` - 解析失败
- `MAPPING_MISSING` - 映射缺失
- `API_RATE_LIMIT` - API 速率限制
- `PDF_DOWNLOAD_FAIL` - PDF 下载失败
- `NETWORK_LATENCY` - 网络延迟
- `TRANSFORM_ERROR` - 转换错误
- `STORE_ERROR` - 存储错误

## 报告格式示例

```json
{
  "drug": "达格列净片",
  "timestamp": "2026-04-02T10:00:00",
  "sources": {
    "fda_openfda": {
      "source_name": "fda_openfda",
      "total_time_ms": 2340.0,
      "phases": {
        "collect": 1200.0,
        "parse": 800.0,
        "transform": 280.0,
        "store": 60.0
      },
      "bottlenecks": [],
      "status": "success"
    },
    "ema_epar": {
      "source_name": "ema_epar",
      "total_time_ms": 5670.0,
      "phases": {
        "collect": 3000.0,
        "parse": 2200.0,
        "transform": 400.0,
        "store": 70.0
      },
      "bottlenecks": [
        {
          "phase": "collect",
          "type": "NETWORK_LATENCY",
          "detail": "API响应3s",
          "severity": "medium",
          "actual_time_ms": 3000.0,
          "threshold_ms": 30000.0
        }
      ],
      "status": "success"
    }
  },
  "summary": {
    "total_sources_analyzed": 3,
    "total_bottlenecks_detected": 3,
    "bottleneck_by_severity": {
      "high": 1,
      "medium": 1,
      "low": 1
    },
    "bottleneck_by_phase": {
      "collect": 2,
      "parse": 1
    },
    "average_health_score": 78.5,
    "overall_status": "warning"
  }
}
```

## 工厂函数

框架提供了便捷的工厂函数：

```python
from tests.workflow_bottleneck import (
    create_workflow_timer,
    create_bottleneck_detector,
    create_report_generator,
    generate_sample_report
)

# 创建计时器
timer = create_workflow_timer("fda_openfda", "dapagliflozin")

# 创建检测器
detector = create_bottleneck_detector()

# 创建报告生成器
generator = create_report_generator("达格列净片")

# 生成示例报告
sample_json = generate_sample_report()
print(sample_json)
```

## 测试

运行测试用例：

```bash
cd d:\agent\0.PharmaIntel
python -m pytest tests/workflow_bottleneck/test_workflow_bottleneck.py -v
```

测试覆盖：
- ✅ WorkflowPhase 枚举测试
- ✅ WorkflowTimer 上下文管理器测试
- ✅ WorkflowTimer 装饰器测试
- ✅ 错误处理测试
- ✅ BottleneckType 枚举测试
- ✅ BottleneckDetector 性能卡点检测测试
- ✅ BottleneckDetector 错误卡点检测测试
- ✅ 自定义阈值测试
- ✅ BottleneckReportGenerator 报告生成测试
- ✅ JSON 格式验证测试
- ✅ 完整工作流集成测试

## 文件结构

```
tests/workflow_bottleneck/
├── __init__.py              # 模块导出
├── timer.py                 # WorkflowTimer 实现
├── detector.py              # BottleneckDetector 实现
├── report.py               # BottleneckReportGenerator 实现
└── test_workflow_bottleneck.py  # 测试用例
```

## 使用场景

1. **性能监控**：实时监控各数据源查询的各阶段耗时
2. **问题诊断**：快速定位性能瓶颈和错误点
3. **质量评估**：通过健康评分评估整体工作流质量
4. **优化指导**：根据卡点报告指导性能优化方向
5. **回归测试**：确保优化后性能不退化

## 注意事项

1. 计时精度为毫秒级
2. 健康评分范围：0-100，越高越好
3. 卡点严重程度：low < medium < high < critical
4. 支持同步和异步函数的装饰器模式
5. 所有组件都使用 Python 标准库，无外部依赖
