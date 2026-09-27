# PharmaIntel 技术债务清理设计

> **版本**: v0.3.1
> **日期**: 2026-05-19
> **范围**: PK 提取去重、HTTP 重试统一、基类接口强化、类型注解与测试覆盖
> **策略**: 分两批执行，严格向后兼容

---

## 一、背景与动机

PharmaIntel v0.3.0 已完成 MVP 稳定化，12 个数据源集成完毕。但在快速迭代过程中积累了显著的技术债务，影响可维护性和后续功能开发：

| ID | 问题 | 影响 | 位置 |
|----|------|------|------|
| TD-004 | PK 提取逻辑重复 | ~150 行代码重复，修改一处需同步另一处 | fda_drugs.py L347-412, ema.py L585-659 |
| TD-005 | HTTP 重试机制未统一 | http_retry.py 已存在但多数模块未使用，各自维护重试循环 | 多个 sources/*.py |
| TD-006 | 基类缺少中间件 | BaseDataSource 仅有抽象方法，无缓存/日志/持久化钩子 | sources/base.py |
| TD-007 | 类型注解与测试不足 | 测试覆盖率 ~40%，部分公开函数缺少 type hints | sources/, utils/ |

---

## 二、设计方案

### 第一批：核心重构

#### 2.1 PK 提取逻辑去重

**现状分析**：

[fda_drugs.py](file:///d:/agent/0.PharmaIntel/sources/fda_drugs.py) L347-412 和 [ema.py](file:///d:/agent/0.PharmaIntel/sources/ema.py) L585-659 的 `_extract_pk_values()` 函数几乎完全相同：

- 相同的 `_extract_with_unit()` 内部辅助函数
- 相同的 8 组正则表达式（Cmax, tmax, t1/2, AUC, bioavailability, protein_binding, clearance, Vd）
- 相同的返回字典结构
- 唯一差异：FDA 截取 `text[:15000]`，EMA 截取 `text[:10000]`

**方案**：

新建 `utils/pk_extractor.py`，提取公共逻辑：

```python
# utils/pk_extractor.py

PK_FIELDS = ("Cmax", "AUC", "tmax", "t1/2", "bioavailability", "protein_binding", "clearance", "Vd")

def extract_pk_from_text(text: str, max_chars: int = 15000) -> dict:
    """通用 PK 参数提取（正则表达式）"""
    ...

def extract_pk_from_fda_json(data: dict) -> dict:
    """FDA 专用：从 openFDA JSON 结构预处理后调用通用提取"""
    ...

def extract_pk_from_ema_text(text: str) -> dict:
    """EMA 专用：从 SmPC PDF 文本预处理后调用通用提取"""
    ...
```

**变更影响**：
- `sources/fda_drugs.py`：删除 `_extract_pk_values()`，改为 `from utils.pk_extractor import extract_pk_from_text`
- `sources/ema.py`：删除 `_extract_pk_values()`，改为 `from utils.pk_extractor import extract_pk_from_text`
- EMA 的 PK 缓存逻辑（`_load_pk_cache` / `_save_pk_cache`）保留在 ema.py 不动

**验收标准**：
- 对同一文本输入，新函数输出与旧函数完全一致
- FDA 和 EMA 模块的集成测试通过
- 减少约 130 行重复代码

#### 2.2 HTTP 重试与错误处理统一

**现状分析**：

[sources/http_retry.py](file:///d:/agent/0.PharmaIntel/sources/http_retry.py) 已存在且实现完善，包含：
- `retry_http_request()` 异步重试函数
- `http_retry_decorator()` 装饰器
- `RetryConfig` 配置类（支持环境变量）
- 三种预设配置：STANDARD / AGGRESSIVE / CONSERVATIVE

但多数数据源模块仍使用自建重试循环，未使用此模块。

**方案**：

1. **统一错误分类**：扩展 `exceptions.py`，增加 `classify_http_error()` 函数

```python
# exceptions.py 扩展

def classify_http_error(status_code: int, source: str) -> dict:
    """统一 HTTP 错误分类"""
    if status_code == 429:
        return {"category": "rate_limit", "retryable": True, "suggestion": "等待后重试"}
    elif status_code in (500, 502, 503):
        return {"category": "server_error", "retryable": True, "suggestion": "服务端临时故障"}
    elif status_code == 404:
        return {"category": "not_found", "retryable": False, "suggestion": "资源不存在"}
    elif status_code in (401, 403):
        return {"category": "auth_error", "retryable": False, "suggestion": "检查 API Key"}
    else:
        return {"category": "unknown", "retryable": False, "suggestion": "未知错误"}
```

2. **逐步迁移数据源模块**：将各模块的自建重试循环替换为 `http_retry_decorator` 或 `retry_http_request`

**迁移优先级**（按模块复杂度和使用频率）：
- P0: `fda_drugs.py` — 最常用，重试逻辑最复杂
- P0: `ema.py` — 第二常用
- P1: `pubmed.py`, `dailymed.py`, `fda_guidance.py`
- P2: `pmda.py`, `nmpa.py`, `cde.py`, `ich_m13a.py`

**验收标准**：
- 所有迁移模块的重试行为与原来一致
- `exceptions.py` 的 `classify_http_error()` 覆盖所有已知 HTTP 错误码
- 无模块仍使用自建重试循环

---

### 第二批：增强加固

#### 2.3 基类接口强化

**现状分析**：

[sources/base.py](file:///d:/agent/0.PharmaIntel/sources/base.py) 的 `BaseDataSource` 仅有两个抽象方法：
- `get_source_name() -> str`
- `query(drug_name: str) -> DataSourceResult`

缺少中间件支持，各模块自行实现缓存、日志、持久化等横切关注点。

**方案**：

增强 `BaseDataSource`，添加模板方法模式和可选钩子：

```python
class BaseDataSource(ABC):
    @abstractmethod
    def get_source_name(self) -> str: ...

    @abstractmethod
    async def _do_query(self, drug_name: str) -> DataSourceResult: ...

    async def query(self, drug_name: str) -> DataSourceResult:
        """模板方法：自动执行 before/after/error 钩子"""
        self.before_query(drug_name)
        try:
            result = await self._do_query(drug_name)
            self.after_query(result)
            return result
        except Exception as e:
            return self.on_error(e)

    def before_query(self, drug_name: str) -> None:
        """前置钩子：日志记录 + 指标收集"""
        logger.info("[%s] 开始查询: %s", self.get_source_name(), drug_name)

    def after_query(self, result: DataSourceResult) -> None:
        """后置钩子：持久化 + 缓存写入 + 指标更新"""
        ...

    def on_error(self, error: Exception) -> DataSourceResult:
        """错误钩子：统一错误格式 + 告警"""
        return {
            "status": "error",
            "drug_name": "",
            "source": self.get_source_name(),
            "error_detail": str(error),
        }
```

**迁移策略**：
- 渐进式迁移，不强制一次性改完
- 已有模块的 `query()` 方法重命名为 `_do_query()`
- 新增的 `query()` 模板方法自动处理横切逻辑
- 各模块可按需覆盖钩子方法

**验收标准**：
- 迁移后的模块行为与原来一致
- 日志格式统一（`[数据源名] 操作: 详情`）
- 错误返回格式统一

#### 2.4 类型注解与测试覆盖

**方案**：

1. **类型注解补全**（优先 `sources/` 和 `utils/`）：
   - 所有公开函数添加参数和返回值 type hints
   - 使用 `DataSourceResult` 及其子类型标注返回值
   - 内部辅助函数添加基本类型注解

2. **测试覆盖**：
   - 为 `utils/pk_extractor.py` 编写完整单元测试（正则匹配覆盖）
   - 为 `sources/http_retry.py` 补充边界条件测试
   - 为 `BaseDataSource` 中间件钩子编写测试
   - 为 `exceptions.py` 的 `classify_http_error()` 编写测试
   - 目标：新增代码覆盖率 > 90%，整体覆盖率从 ~40% 提升到 > 55%

**验收标准**：
- `mypy` 或 `pyright` 对 `sources/` 和 `utils/` 无错误
- `pytest --cov=sources --cov=utils` 覆盖率 > 55%
- 所有新增测试通过

---

## 三、兼容性保证

| 约束 | 说明 |
|------|------|
| API 接口不变 | 所有 REST API 端点签名和返回格式保持不变 |
| 数据源接口不变 | 各模块的 `query()` 和 `get_source_name()` 签名不变 |
| 前端无需修改 | 内部重构不影响前端调用 |
| 配置不变 | 环境变量和配置文件格式不变 |
| 渐进式迁移 | 基类强化采用模板方法，不强制一次性迁移所有模块 |

---

## 四、文件变更清单

### 新增文件
| 文件 | 说明 |
|------|------|
| `utils/pk_extractor.py` | 公共 PK 参数提取模块 |
| `tests/unit/test_pk_extractor.py` | PK 提取器单元测试 |
| `tests/unit/test_http_retry.py` | HTTP 重试补充测试 |
| `tests/unit/test_base_datasource.py` | 基类中间件测试 |
| `tests/unit/test_classify_http_error.py` | 错误分类测试 |

### 修改文件
| 文件 | 变更内容 |
|------|----------|
| `sources/fda_drugs.py` | 删除 `_extract_pk_values()`，导入 `pk_extractor`；迁移重试逻辑 |
| `sources/ema.py` | 删除 `_extract_pk_values()`，导入 `pk_extractor`；迁移重试逻辑 |
| `sources/base.py` | 增强 `BaseDataSource`，添加模板方法和钩子 |
| `exceptions.py` | 增加 `classify_http_error()` 函数 |
| `sources/pubmed.py` | 迁移重试逻辑到 `http_retry` |
| `sources/dailymed.py` | 迁移重试逻辑到 `http_retry` |
| `sources/fda_guidance.py` | 迁移重试逻辑到 `http_retry` |
| `sources/pmda.py` | 迁移重试逻辑到 `http_retry` |
| `sources/nmpa.py` | 迁移重试逻辑到 `http_retry` |
| `sources/cde.py` | 迁移重试逻辑到 `http_retry` |
| `sources/ich_m13a.py` | 迁移重试逻辑到 `http_retry` |
| `VERSION` | 0.3.0 → 0.3.1 |

---

## 五、执行顺序

### 第一批（核心重构）

```
Step 1: 创建 utils/pk_extractor.py
  ↓
Step 2: 修改 fda_drugs.py 和 ema.py 使用 pk_extractor
  ↓
Step 3: 编写 pk_extractor 单元测试并验证
  ↓
Step 4: 扩展 exceptions.py 增加 classify_http_error()
  ↓
Step 5: 逐模块迁移重试逻辑到 http_retry（P0 → P1 → P2）
  ↓
Step 6: 运行完整测试套件验证
```

### 第二批（增强加固）

```
Step 7: 增强 BaseDataSource（模板方法 + 钩子）
  ↓
Step 8: 逐模块迁移到新基类（query → _do_query）
  ↓
Step 9: 补全类型注解
  ↓
Step 10: 补充测试覆盖
  ↓
Step 11: 运行完整测试套件 + 类型检查
  ↓
Step 12: 更新 VERSION 到 0.3.1
```

---

## 六、风险与缓解

| 风险 | 概率 | 缓解措施 |
|------|------|----------|
| PK 提取正则行为差异 | 中 | 编写对比测试，确保同一输入输出一致 |
| 重试迁移引入超时变化 | 低 | 保留各模块原有的重试参数配置 |
| 基类模板方法与现有模块冲突 | 低 | 钩子为可选覆盖，默认实现为空操作 |
| 测试环境缺少网络 | 高 | 使用 mock 数据，不依赖外部 API |

---

## 七、成功指标

| 指标 | 当前值 | 目标值 |
|------|--------|--------|
| PK 提取重复代码行数 | ~130 行 | 0 行 |
| 使用统一重试的模块数 | 2/12 | 12/12 |
| BaseDataSource 中间件覆盖 | 0/12 | 12/12 |
| 测试覆盖率 | ~40% | > 55% |
| 类型注解覆盖（sources/） | ~30% | > 80% |
