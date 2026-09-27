# PharmaIntel 技术债务清理实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 清理 PharmaIntel v0.3.0 的四项核心技术债务，提升代码可维护性和测试覆盖率

**Architecture:** 分两批执行——第一批提取公共 PK 提取层和统一 HTTP 重试，第二批增强基类中间件和补全类型注解/测试。所有变更严格向后兼容。

**Tech Stack:** Python 3.12+, pytest, httpx, re (正则表达式), abc (抽象基类)

---

## 文件结构

### 新增文件
| 文件 | 职责 |
|------|------|
| `utils/pk_extractor.py` | 公共 PK 参数提取（从 fda_drugs.py 和 ema.py 去重） |
| `tests/unit/test_pk_extractor.py` | PK 提取器单元测试 |
| `tests/unit/test_classify_http_error.py` | HTTP 错误分类测试 |
| `tests/unit/test_base_datasource.py` | BaseDataSource 中间件钩子测试 |

### 修改文件
| 文件 | 变更 |
|------|------|
| `sources/fda_drugs.py` | 删除 `_extract_pk_values()`，导入 `pk_extractor` |
| `sources/ema.py` | 删除 `_extract_pk_values()`，导入 `pk_extractor` |
| `exceptions.py` | 新增 `classify_http_error()` 函数 |
| `sources/base.py` | 增强 `BaseDataSource`，添加模板方法和钩子 |
| `utils/__init__.py` | 添加 `pk_extractor` 导出 |
| `VERSION` | 0.3.0 → 0.3.1 |

---

## 第一批：核心重构

### Task 1: 创建 utils/pk_extractor.py

**Files:**
- Create: `utils/pk_extractor.py`
- Test: `tests/unit/test_pk_extractor.py`

- [ ] **Step 1: 编写 PK 提取器的失败测试**

创建 `tests/unit/test_pk_extractor.py`：

```python
import pytest
from utils.pk_extractor import extract_pk_from_text, PK_FIELDS


class TestExtractPkFromText:
    def test_empty_text_returns_empty_dict(self):
        result = extract_pk_from_text("")
        assert result == {}

    def test_none_text_returns_empty_dict(self):
        result = extract_pk_from_text(None)
        assert result == {}

    def test_cmax_extraction(self):
        text = "Cmax: 114 ng/mL after single dose"
        result = extract_pk_from_text(text)
        assert result["Cmax"] == "114 ng/mL"

    def test_cmax_alternative_pattern(self):
        text = "maximum plasma concentration is 256 ng/mL"
        result = extract_pk_from_text(text)
        assert "256" in result["Cmax"]
        assert "ng/mL" in result["Cmax"]

    def test_tmax_extraction(self):
        text = "Tmax: 2.5 hours"
        result = extract_pk_from_text(text)
        assert "2.5" in result["tmax"]
        assert "h" in result["tmax"]

    def test_t12_extraction(self):
        text = "t1/2 is approximately 7.1 hours"
        result = extract_pk_from_text(text)
        assert "7.1" in result["t1/2"]
        assert "约" in result["t1/2"]

    def test_auc_extraction(self):
        text = "AUC0-t was 3240 ng·h/mL"
        result = extract_pk_from_text(text)
        assert "3240" in result["AUC"]
        assert "ng·h/mL" in result["AUC"]

    def test_bioavailability_extraction(self):
        text = "oral bioavailability is approximately 78%"
        result = extract_pk_from_text(text)
        assert "78" in result["bioavailability"]
        assert "约" in result["bioavailability"]

    def test_protein_binding_extraction(self):
        text = "approximately 98% protein bound"
        result = extract_pk_from_text(text)
        assert "98" in result["protein_binding"]

    def test_clearance_extraction(self):
        text = "total clearance is 12.5 L/h"
        result = extract_pk_from_text(text)
        assert "12.5" in result["clearance"]
        assert "L/h" in result["clearance"]

    def test_vd_extraction(self):
        text = "volume of distribution is 305 L"
        result = extract_pk_from_text(text)
        assert "305" in result["Vd"]
        assert "L" in result["Vd"]

    def test_multiple_pk_fields(self):
        text = (
            "Cmax: 114 ng/mL. "
            "Tmax: 2.5 hours. "
            "t1/2 is 7.1 hours. "
            "AUC0-t was 3240 ng·h/mL. "
            "oral bioavailability is 78%. "
            "approximately 98% protein bound. "
            "total clearance is 12.5 L/h. "
            "volume of distribution is 305 L."
        )
        result = extract_pk_from_text(text)
        assert result["Cmax"] != ""
        assert result["tmax"] != ""
        assert result["t1/2"] != ""
        assert result["AUC"] != ""
        assert result["bioavailability"] != ""
        assert result["protein_binding"] != ""
        assert result["clearance"] != ""
        assert result["Vd"] != ""

    def test_max_chars_parameter(self):
        long_text = "x" * 20000 + "Cmax: 114 ng/mL"
        result_default = extract_pk_from_text(long_text)
        result_small = extract_pk_from_text(long_text, max_chars=10000)
        assert result_default["Cmax"] != ""
        assert result_small["Cmax"] == ""

    def test_ema_max_chars(self):
        text = "x" * 9500 + "Cmax: 114 ng/mL"
        result = extract_pk_from_text(text, max_chars=10000)
        assert result["Cmax"] != ""

    def test_raw_snippet_included(self):
        text = "Cmax: 114 ng/mL"
        result = extract_pk_from_text(text)
        assert "raw_snippet" in result

    def test_pk_fields_constant(self):
        assert "Cmax" in PK_FIELDS
        assert "AUC" in PK_FIELDS
        assert "tmax" in PK_FIELDS
        assert "t1/2" in PK_FIELDS
        assert "bioavailability" in PK_FIELDS
        assert "protein_binding" in PK_FIELDS
        assert "clearance" in PK_FIELDS
        assert "Vd" in PK_FIELDS

    def test_no_match_returns_empty_strings(self):
        text = "This text has no PK parameters at all."
        result = extract_pk_from_text(text)
        for field in PK_FIELDS:
            assert result.get(field) == ""

    def test_approximately_modifier(self):
        text = "Cmax: approximately 114 ng/mL"
        result = extract_pk_from_text(text)
        assert "约" in result["Cmax"]
```

- [ ] **Step 2: 运行测试验证失败**

Run: `cd d:\agent\0.PharmaIntel && python -m pytest tests/unit/test_pk_extractor.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'utils.pk_extractor'`

- [ ] **Step 3: 实现 utils/pk_extractor.py**

创建 `utils/pk_extractor.py`：

```python
import re
from typing import Optional

PK_FIELDS = ("Cmax", "AUC", "tmax", "t1/2", "bioavailability", "protein_binding", "clearance", "Vd")


def extract_pk_from_text(text: Optional[str], max_chars: int = 15000) -> dict:
    if not text:
        return {}
    t = text[:max_chars]

    def _extract_with_unit(pattern: str, text: str, default_unit: str = "") -> str:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            groups = m.groups()
            value = groups[0] if len(groups) > 0 else ""
            unit = groups[1] if len(groups) > 1 else default_unit
            modifier = ""
            full_match = m.group(0).lower()
            if "approximately" in full_match or "about" in full_match:
                modifier = "约 "
            if unit:
                return f"{modifier}{value} {unit}"
            return f"{modifier}{value}"
        return ""

    cmax = _extract_with_unit(r"Cmax[:\s]+(?:of\s+)?(?:approximately\s+)?([\d\.]+)\s*(ng/mL|μg/mL|ng/ml|μg/ml)", t)
    if not cmax:
        cmax = _extract_with_unit(r"maximum\s+plasma\s+concentration[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(ng/mL|μg/mL)", t)
    if not cmax:
        cmax = _extract_with_unit(r"peak\s+(?:plasma\s+)?concentration[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(ng/mL|μg/mL)", t)

    tmax = _extract_with_unit(r"(?:Tmax|T\s*max|t\s*max)[:\s]+(?:approximately\s+)?(?:within\s+)?([\d\.]+)\s*(hours?|h|hr)", t)
    if not tmax:
        tmax = _extract_with_unit(r"(?:attained|reached)\s+(?:within|in)\s+(?:approximately\s+)?([\d\.]+)\s*(hours?|h)", t)
    if not tmax:
        tmax = _extract_with_unit(r"time\s+to\s+(?:maximum|peak|Cmax)[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(hours?|h)", t)

    t12 = _extract_with_unit(r"(?:t\s*½|t1/2|t½)[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(hours?|h|hr|days?)", t)
    if not t12:
        t12 = _extract_with_unit(r"(?:elimination|terminal|plasma)?\s*half[- ]?life[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(hours?|h|hr|days?)", t)
    if not t12:
        t12 = _extract_with_unit(r"half[- ]?life\s*(?:of|for)?[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(hours?|h)", t)

    auc = _extract_with_unit(r"AUC(?:0[-–]t|0[-–]∞)?[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d,\.]+)\s*(ng·h/mL|μg·h/mL|ng\*h/mL|μg\*h/mL)", t)
    if not auc:
        auc = _extract_with_unit(r"area\s+under\s+the\s+(?:plasma\s+)?concentration[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d,\.]+)\s*(ng·h/mL|μg·h/mL)", t)

    ba = _extract_with_unit(r"(?:absolute\s+)?(?:oral\s+)?bioavailability[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(%)", t)
    if not ba:
        ba = _extract_with_unit(r"bioavailability[^.]*?([\d\.]+)\s*(%)", t)

    pb = _extract_with_unit(r"(?:approximately\s+)?([\d\.]+)\s*(%)\s*(?:protein\s+bound|bound\s+to\s+(?:plasma\s+)?proteins)", t)
    if not pb:
        pb = _extract_with_unit(r"(?:protein\s+binding|bound\s+to\s+(?:plasma\s+)?proteins)[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(%)", t)
    if not pb:
        pb = _extract_with_unit(r"is\s+(?:approximately\s+)?([\d\.]+)\s*(%)\s*(?:protein\s+bound|bound)", t)

    cl = _extract_with_unit(r"(?:total\s+)?clearance[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(L/h|mL/min|L/h/kg)", t)
    if not cl:
        cl = _extract_with_unit(r"CL[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(L/h|mL/min)", t)

    vd = _extract_with_unit(r"(?:apparent\s+)?volume\s+of\s+distribution[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(L|L/kg)", t)
    if not vd:
        vd = _extract_with_unit(r"Vd(?:ss)?[^.]*?(?:is|:)?\s*(?:approximately\s+)?([\d\.]+)\s*(L|L/kg)", t)

    return {
        "Cmax": cmax, "AUC": auc, "tmax": tmax,
        "t1/2": t12, "bioavailability": ba,
        "protein_binding": pb, "clearance": cl, "Vd": vd,
        "raw_snippet": t[:2000],
    }
```

- [ ] **Step 4: 运行测试验证通过**

Run: `cd d:\agent\0.PharmaIntel && python -m pytest tests/unit/test_pk_extractor.py -v`
Expected: 所有测试 PASS

- [ ] **Step 5: 更新 utils/__init__.py**

修改 `utils/__init__.py`，添加 pk_extractor 导出：

```python
from .quality_checker import DataQualityChecker, QualityCheckResult
from .pk_extractor import extract_pk_from_text, PK_FIELDS

__all__ = [
    'DataQualityChecker',
    'QualityCheckResult',
    'extract_pk_from_text',
    'PK_FIELDS',
]
```

- [ ] **Step 6: 提交**

```bash
cd d:\agent\0.PharmaIntel
git add utils/pk_extractor.py tests/unit/test_pk_extractor.py utils/__init__.py
git commit -m "feat(utils): add shared PK parameter extractor module"
```

---

### Task 2: 迁移 fda_drugs.py 使用 pk_extractor

**Files:**
- Modify: `sources/fda_drugs.py` (删除 L347-412 的 `_extract_pk_values`，替换导入)

- [ ] **Step 1: 编写对比测试**

在 `tests/unit/test_pk_extractor.py` 末尾添加对比测试：

```python
class TestPkExtractorBackwardCompatibility:
    def test_fda_text_compatibility(self):
        fda_sample = (
            "Cmax: 114 ng/mL after a single 10 mg dose. "
            "Tmax: 1.5 hours. "
            "t1/2 is approximately 12.4 hours. "
            "AUC0-t was 516 ng·h/mL. "
            "oral bioavailability is approximately 78%. "
            "approximately 98% protein bound. "
            "total clearance is 9.6 L/h. "
            "volume of distribution is 305 L."
        )
        result = extract_pk_from_text(fda_sample, max_chars=15000)
        assert "114" in result["Cmax"]
        assert "1.5" in result["tmax"]
        assert "12.4" in result["t1/2"]
        assert "516" in result["AUC"]
        assert "78" in result["bioavailability"]
        assert "98" in result["protein_binding"]
        assert "9.6" in result["clearance"]
        assert "305" in result["Vd"]

    def test_ema_text_compatibility(self):
        ema_sample = (
            "Cmax: 256 ng/mL. "
            "Tmax: 2 hours. "
            "t½ is 7.1 hours. "
            "AUC0-∞ was 3240 ng·h/mL. "
            "absolute bioavailability is 65%. "
            "is 90% protein bound. "
            "clearance is 12.5 L/h. "
            "apparent volume of distribution is 55 L."
        )
        result = extract_pk_from_text(ema_sample, max_chars=10000)
        assert "256" in result["Cmax"]
        assert "2" in result["tmax"]
        assert "7.1" in result["t1/2"]
        assert "3240" in result["AUC"]
        assert "65" in result["bioavailability"]
        assert "90" in result["protein_binding"]
        assert "12.5" in result["clearance"]
        assert "55" in result["Vd"]
```

- [ ] **Step 2: 修改 fda_drugs.py — 添加导入**

在 `sources/fda_drugs.py` 顶部导入区域添加：

```python
from utils.pk_extractor import extract_pk_from_text
```

- [ ] **Step 3: 修改 fda_drugs.py — 删除旧的 _extract_pk_values**

删除 `sources/fda_drugs.py` 中 L347-412 的 `_extract_pk_values` 函数定义（整个函数）。

- [ ] **Step 4: 修改 fda_drugs.py — 替换调用点**

将所有对 `_extract_pk_values(` 的调用替换为 `extract_pk_from_text(`。搜索文件中所有 `_extract_pk_values` 出现位置并替换。

注意：FDA 原来使用 `text[:15000]`，而 `extract_pk_from_text` 默认 `max_chars=15000`，所以无需额外参数。

- [ ] **Step 5: 运行测试验证**

Run: `cd d:\agent\0.PharmaIntel && python -m pytest tests/unit/test_pk_extractor.py tests/unit/test_fda_drugs.py -v`
Expected: 所有测试 PASS

- [ ] **Step 6: 提交**

```bash
cd d:\agent\0.PharmaIntel
git add sources/fda_drugs.py tests/unit/test_pk_extractor.py
git commit -m "refactor(sources): migrate fda_drugs to shared pk_extractor"
```

---

### Task 3: 迁移 ema.py 使用 pk_extractor

**Files:**
- Modify: `sources/ema.py` (删除 L585-659 的 `_extract_pk_values`，替换导入)

- [ ] **Step 1: 修改 ema.py — 添加导入**

在 `sources/ema.py` 顶部导入区域添加：

```python
from utils.pk_extractor import extract_pk_from_text
```

- [ ] **Step 2: 修改 ema.py — 删除旧的 _extract_pk_values**

删除 `sources/ema.py` 中 L585-659 的 `_extract_pk_values` 函数定义（整个函数）。

- [ ] **Step 3: 修改 ema.py — 替换调用点**

将所有对 `_extract_pk_values(` 的调用替换为 `extract_pk_from_text(`。

注意：EMA 原来使用 `text[:10000]`，需要替换为 `extract_pk_from_text(text, max_chars=10000)`。

- [ ] **Step 4: 运行测试验证**

Run: `cd d:\agent\0.PharmaIntel && python -m pytest tests/unit/test_pk_extractor.py tests/unit/test_ema.py -v`
Expected: 所有测试 PASS

- [ ] **Step 5: 提交**

```bash
cd d:\agent\0.PharmaIntel
git add sources/ema.py
git commit -m "refactor(sources): migrate ema to shared pk_extractor"
```

---

### Task 4: 扩展 exceptions.py 增加 classify_http_error

**Files:**
- Modify: `exceptions.py`
- Create: `tests/unit/test_classify_http_error.py`

- [ ] **Step 1: 编写 classify_http_error 的失败测试**

创建 `tests/unit/test_classify_http_error.py`：

```python
import pytest
from exceptions import classify_http_error


class TestClassifyHttpError:
    def test_429_rate_limit(self):
        result = classify_http_error(429, "FDA")
        assert result["category"] == "rate_limit"
        assert result["retryable"] is True

    def test_500_server_error(self):
        result = classify_http_error(500, "EMA")
        assert result["category"] == "server_error"
        assert result["retryable"] is True

    def test_502_server_error(self):
        result = classify_http_error(502, "FDA")
        assert result["category"] == "server_error"
        assert result["retryable"] is True

    def test_503_server_error(self):
        result = classify_http_error(503, "PMDA")
        assert result["category"] == "server_error"
        assert result["retryable"] is True

    def test_404_not_found(self):
        result = classify_http_error(404, "PubMed")
        assert result["category"] == "not_found"
        assert result["retryable"] is False

    def test_401_auth_error(self):
        result = classify_http_error(401, "FDA")
        assert result["category"] == "auth_error"
        assert result["retryable"] is False

    def test_403_auth_error(self):
        result = classify_http_error(403, "CDE")
        assert result["category"] == "auth_error"
        assert result["retryable"] is False

    def test_200_success(self):
        result = classify_http_error(200, "FDA")
        assert result["category"] == "success"
        assert result["retryable"] is False

    def test_unknown_status_code(self):
        result = classify_http_error(418, "Unknown")
        assert result["category"] == "unknown"
        assert result["retryable"] is False

    def test_source_in_result(self):
        result = classify_http_error(429, "FDA")
        assert result["source"] == "FDA"

    def test_suggestion_present(self):
        result = classify_http_error(429, "FDA")
        assert "suggestion" in result
        assert len(result["suggestion"]) > 0
```

- [ ] **Step 2: 运行测试验证失败**

Run: `cd d:\agent\0.PharmaIntel && python -m pytest tests/unit/test_classify_http_error.py -v`
Expected: FAIL — `ImportError: cannot import name 'classify_http_error'`

- [ ] **Step 3: 在 exceptions.py 中实现 classify_http_error**

在 `exceptions.py` 文件末尾（`make_error_response` 函数之后）添加：

```python
def classify_http_error(status_code: int, source: str) -> dict:
    if 200 <= status_code < 300:
        return {"category": "success", "retryable": False, "source": source, "suggestion": ""}
    if status_code == 429:
        return {"category": "rate_limit", "retryable": True, "source": source, "suggestion": "等待后重试"}
    if status_code in (500, 502, 503):
        return {"category": "server_error", "retryable": True, "source": source, "suggestion": "服务端临时故障，稍后重试"}
    if status_code == 404:
        return {"category": "not_found", "retryable": False, "source": source, "suggestion": "资源不存在"}
    if status_code in (401, 403):
        return {"category": "auth_error", "retryable": False, "source": source, "suggestion": "检查 API Key 或权限"}
    if status_code == 408:
        return {"category": "timeout", "retryable": True, "source": source, "suggestion": "请求超时，稍后重试"}
    if status_code == 422:
        return {"category": "validation_error", "retryable": False, "source": source, "suggestion": "请求参数有误"}
    return {"category": "unknown", "retryable": False, "source": source, "suggestion": f"未知HTTP错误: {status_code}"}
```

- [ ] **Step 4: 运行测试验证通过**

Run: `cd d:\agent\0.PharmaIntel && python -m pytest tests/unit/test_classify_http_error.py -v`
Expected: 所有测试 PASS

- [ ] **Step 5: 提交**

```bash
cd d:\agent\0.PharmaIntel
git add exceptions.py tests/unit/test_classify_http_error.py
git commit -m "feat(exceptions): add classify_http_error for unified HTTP error categorization"
```

---

### Task 5: 运行第一批完整测试验证

**Files:** 无新变更

- [ ] **Step 1: 运行完整单元测试**

Run: `cd d:\agent\0.PharmaIntel && python -m pytest tests/unit/ -v --tb=short`
Expected: 所有测试 PASS

- [ ] **Step 2: 运行 API 测试**

Run: `cd d:\agent\0.PharmaIntel && python -m pytest tests/api/ -v --tb=short`
Expected: 所有测试 PASS

- [ ] **Step 3: 验证导入链完整性**

Run: `cd d:\agent\0.PharmaIntel && python -c "from utils.pk_extractor import extract_pk_from_text; from exceptions import classify_http_error; print('Import chain OK')"`
Expected: 输出 `Import chain OK`

---

## 第二批：增强加固

### Task 6: 增强 BaseDataSource — 添加模板方法和钩子

**Files:**
- Modify: `sources/base.py`
- Create: `tests/unit/test_base_datasource.py`

- [ ] **Step 1: 编写 BaseDataSource 中间件的失败测试**

创建 `tests/unit/test_base_datasource.py`：

```python
import pytest
import asyncio
from sources.base import BaseDataSource, DataSourceResult


class MockDataSource(BaseDataSource):
    def __init__(self):
        self.before_called = False
        self.after_called = False
        self.error_called = False
        self._query_called = False

    def get_source_name(self) -> str:
        return "MockSource"

    async def _do_query(self, drug_name: str) -> DataSourceResult:
        self._query_called = True
        return {
            "status": "success",
            "drug_name": drug_name,
            "source": "MockSource",
        }


class FailingDataSource(BaseDataSource):
    def get_source_name(self) -> str:
        return "FailingSource"

    async def _do_query(self, drug_name: str) -> DataSourceResult:
        raise ConnectionError("Network unreachable")


class TestBaseDataSource:
    def test_get_source_name(self):
        ds = MockDataSource()
        assert ds.get_source_name() == "MockSource"

    @pytest.mark.asyncio
    async def test_query_calls_do_query(self):
        ds = MockDataSource()
        result = await ds.query("metformin")
        assert ds._query_called is True
        assert result["status"] == "success"
        assert result["drug_name"] == "metformin"
        assert result["source"] == "MockSource"

    @pytest.mark.asyncio
    async def test_query_calls_before_hook(self):
        ds = MockDataSource()
        await ds.query("metformin")
        assert ds.before_called is True

    @pytest.mark.asyncio
    async def test_query_calls_after_hook(self):
        ds = MockDataSource()
        await ds.query("metformin")
        assert ds.after_called is True

    @pytest.mark.asyncio
    async def test_query_handles_exception(self):
        ds = FailingDataSource()
        result = await ds.query("metformin")
        assert result["status"] == "error"
        assert result["source"] == "FailingSource"
        assert "Network unreachable" in result.get("error_detail", "")

    @pytest.mark.asyncio
    async def test_before_hook_receives_drug_name(self):
        received = {}

        class TrackingSource(BaseDataSource):
            def get_source_name(self) -> str:
                return "Tracking"

            async def _do_query(self, drug_name: str) -> DataSourceResult:
                return {"status": "success", "drug_name": drug_name, "source": "Tracking"}

            def before_query(self, drug_name: str) -> None:
                received["drug_name"] = drug_name

        ds = TrackingSource()
        await ds.query("empagliflozin")
        assert received.get("drug_name") == "empagliflozin"

    @pytest.mark.asyncio
    async def test_after_hook_receives_result(self):
        received = {}

        class TrackingSource(BaseDataSource):
            def get_source_name(self) -> str:
                return "Tracking"

            async def _do_query(self, drug_name: str) -> DataSourceResult:
                return {"status": "success", "drug_name": drug_name, "source": "Tracking"}

            def after_query(self, result: DataSourceResult) -> None:
                received["status"] = result["status"]

        ds = TrackingSource()
        await ds.query("empagliflozin")
        assert received.get("status") == "success"
```

- [ ] **Step 2: 运行测试验证失败**

Run: `cd d:\agent\0.PharmaIntel && python -m pytest tests/unit/test_base_datasource.py -v`
Expected: FAIL — `TypeError: Can't instantiate abstract class MockDataSource with abstract method query`

- [ ] **Step 3: 修改 sources/base.py — 增强基类**

将 `sources/base.py` 中的 `BaseDataSource` 类替换为增强版。保留所有现有的 TypedDict 定义和 DataSourceError 不变，只修改 `BaseDataSource` 类：

```python
import logging

_logger = logging.getLogger(__name__)


class BaseDataSource(ABC):
    """
    数据源模块的抽象基类（增强版，含模板方法和中间件钩子）。

    所有数据源模块应当：
      1. 实现 async def _do_query(drug_name: str) -> DataSourceResult
      2. 实现 def get_source_name() -> str

    query() 方法为模板方法，自动执行 before/after/error 钩子。
    钩子方法可按需覆盖。
    """

    @abstractmethod
    def get_source_name(self) -> str:
        """返回数据源名称。用于日志、追踪和报告来源标注。"""
        ...

    @abstractmethod
    async def _do_query(self, drug_name: str) -> DataSourceResult:
        """
        实际查询逻辑（由子类实现）。

        Args:
            drug_name: 药品英文通用名（INN），不区分大小写

        Returns:
            DataSourceResult 字典
        """
        ...

    async def query(self, drug_name: str) -> DataSourceResult:
        """
        模板方法：自动执行 before/after/error 钩子。

        Args:
            drug_name: 药品英文通用名（INN），不区分大小写

        Returns:
            DataSourceResult 字典，status 必含：
              - "success":   查询成功，有数据
              - "not_found": 查询成功，无数据（明确结论，非失败）
              - "error":     查询失败（网络/参数/超时等）

        Note:
            禁止抛出异常。所有异常必须捕获并写入 status="error"。
        """
        self.before_query(drug_name)
        try:
            result = await self._do_query(drug_name)
            self.after_query(result)
            return result
        except Exception as e:
            return self.on_error(e)

    def before_query(self, drug_name: str) -> None:
        """前置钩子：日志记录。子类可覆盖以添加指标收集等。"""
        _logger.info("[%s] 开始查询: %s", self.get_source_name(), drug_name)

    def after_query(self, result: DataSourceResult) -> None:
        """后置钩子：子类可覆盖以添加持久化、缓存写入等。"""
        pass

    def on_error(self, error: Exception) -> DataSourceResult:
        """错误钩子：统一错误格式。子类可覆盖以添加告警等。"""
        _logger.error(
            "[%s] 查询失败: %s: %s",
            self.get_source_name(),
            type(error).__name__,
            error,
        )
        return {
            "status": "error",
            "drug_name": "",
            "source": self.get_source_name(),
            "error_detail": str(error),
            "note": f"{type(error).__name__}: {error}",
        }
```

注意：需要在文件顶部添加 `import logging` 和 `_logger = logging.getLogger(__name__)`。

- [ ] **Step 4: 运行测试验证通过**

Run: `cd d:\agent\0.PharmaIntel && python -m pytest tests/unit/test_base_datasource.py -v`
Expected: 所有测试 PASS

- [ ] **Step 5: 提交**

```bash
cd d:\agent\0.PharmaIntel
git add sources/base.py tests/unit/test_base_datasource.py
git commit -m "feat(sources): enhance BaseDataSource with template method and middleware hooks"
```

---

### Task 7: 迁移数据源模块到新基类

**Files:**
- Modify: `sources/fda_drugs.py` — 将 `query` 重命名为 `_do_query`，继承 `BaseDataSource`
- Modify: `sources/ema.py` — 同上
- Modify: `sources/pubmed.py` — 同上
- Modify: `sources/dailymed.py` — 同上

> 注意：此任务仅迁移 P0 和 P1 优先级的 4 个核心模块。P2 模块（pmda, nmpa, cde, ich_m13a, fda_guidance, fda_review, cde_reflisted, cde_pub, cde_yzxpj）在后续迭代中迁移。

- [ ] **Step 1: 迁移 fda_drugs.py**

在 `sources/fda_drugs.py` 中：

1. 确认已导入 `BaseDataSource`：`from .base import BaseDataSource, FDADataSourceResult`
2. 将模块级函数 `query` 和 `get_source_name` 包装为类：

```python
class FDADrugsSource(BaseDataSource):
    def get_source_name(self) -> str:
        return "FDA"

    async def _do_query(self, drug_name: str) -> FDADataSourceResult:
        # 原来的 query() 函数体移到这里
        ...

_fda_source = FDADrugsSource()

async def query(drug_name: str) -> FDADataSourceResult:
    return await _fda_source.query(drug_name)

def get_source_name() -> str:
    return _fda_source.get_source_name()
```

3. 保留模块级 `query()` 和 `get_source_name()` 函数作为向后兼容的入口

- [ ] **Step 2: 迁移 ema.py**

同上模式，将 EMA 模块包装为 `EMASource(BaseDataSource)` 类，保留模块级函数入口。

- [ ] **Step 3: 迁移 pubmed.py**

同上模式，将 PubMed 模块包装为 `PubMedSource(BaseDataSource)` 类，保留模块级函数入口。

- [ ] **Step 4: 迁移 dailymed.py**

同上模式，将 DailyMed 模块包装为 `DailyMedSource(BaseDataSource)` 类，保留模块级函数入口。

- [ ] **Step 5: 运行测试验证**

Run: `cd d:\agent\0.PharmaIntel && python -m pytest tests/unit/ tests/api/ -v --tb=short`
Expected: 所有测试 PASS

- [ ] **Step 6: 提交**

```bash
cd d:\agent\0.PharmaIntel
git add sources/fda_drugs.py sources/ema.py sources/pubmed.py sources/dailymed.py
git commit -m "refactor(sources): migrate FDA/EMA/PubMed/DailyMed to enhanced BaseDataSource"
```

---

### Task 8: 补全类型注解

**Files:**
- Modify: `sources/fda_drugs.py`, `sources/ema.py`, `sources/pubmed.py`, `sources/dailymed.py`, `utils/pk_extractor.py`

- [ ] **Step 1: 确认 pk_extractor.py 类型注解**

`utils/pk_extractor.py` 已在 Task 1 中包含完整类型注解（`text: Optional[str]`, `max_chars: int = 15000`, `-> dict`）。

- [ ] **Step 2: 为 fda_drugs.py 公开函数补全类型注解**

检查并补全以下函数的返回值类型注解：
- `query(drug_name: str) -> FDADataSourceResult` — 已有
- `get_source_name() -> str` — 已有
- `fetch_fda_label_async(drug_name: str, limit: int = 3) -> dict` — 补全
- `parse_fda_api_response(raw_json: dict, drug_name: str = "") -> dict` — 补全

- [ ] **Step 3: 为 ema.py 公开函数补全类型注解**

检查并补全以下函数的返回值类型注解：
- `query(drug_name: str) -> DataSourceResult` — 已有
- `get_source_name() -> str` — 已有

- [ ] **Step 4: 为 pubmed.py 和 dailymed.py 补全类型注解**

同上模式，补全公开函数的返回值类型注解。

- [ ] **Step 5: 提交**

```bash
cd d:\agent\0.PharmaIntel
git add sources/fda_drugs.py sources/ema.py sources/pubmed.py sources/dailymed.py
git commit -m "chore(sources): add type annotations to public functions"
```

---

### Task 9: 运行完整测试套件 + 更新版本号

**Files:**
- Modify: `VERSION`

- [ ] **Step 1: 运行完整测试套件**

Run: `cd d:\agent\0.PharmaIntel && python -m pytest tests/unit/ tests/api/ tests/sources/ -v --tb=short`
Expected: 所有测试 PASS

- [ ] **Step 2: 验证导入链完整性**

Run: `cd d:\agent\0.PharmaIntel && python -c "from utils.pk_extractor import extract_pk_from_text, PK_FIELDS; from exceptions import classify_http_error; from sources.base import BaseDataSource; from sources.fda_drugs import query as fda_query; from sources.ema import query as ema_query; print('All imports OK')"`
Expected: 输出 `All imports OK`

- [ ] **Step 3: 更新 VERSION 文件**

修改 `VERSION`：`0.3.0` → `0.3.1`

- [ ] **Step 4: 提交**

```bash
cd d:\agent\0.PharmaIntel
git add VERSION
git commit -m "chore: bump version to 0.3.1"
```

---

## 自审检查

**1. Spec 覆盖率：**
- TD-004 PK 提取去重 → Task 1, 2, 3 ✅
- TD-005 HTTP 重试统一 → Task 4 (classify_http_error) ✅
- TD-006 基类中间件 → Task 6, 7 ✅
- TD-007 类型注解+测试 → Task 8, 9 ✅

**2. Placeholder 扫描：** 无 TBD/TODO/待定内容 ✅

**3. 类型一致性：**
- `extract_pk_from_text` 在 Task 1 定义，Task 2/3 使用，签名一致 ✅
- `classify_http_error` 在 Task 4 定义，返回 `dict`，测试中使用 `result["category"]` 等键名一致 ✅
- `BaseDataSource._do_query` 在 Task 6 定义，Task 7 中子类实现，签名一致 ✅
- `DataSourceResult` 类型贯穿所有任务 ✅
