# 开发原则："不重复造轮子"

> **版本**: v1.0  
> **生效日期**: 2026-04-06  
> **适用范围**: PharmaIntel 项目所有开发活动  
> **配套文档**: [CAPABILITY_INVENTORY.md](./CAPABILITY_INVENTORY.md)（系统能力清单）

---

## 📋 目录

1. [核心理念](#1-核心理念)
2. [原则1: 开发前必查](#2-原则1-开发前必查)
3. [原则2: 复用论证要求](#3-原则2-复用论证要求)
4. [原则3: 代码审查检查项](#4-原则3-代码审查检查项)
5. [原则4: 技术选型评估标准](#5-原则4-技术选型评估标准)
6. [原则5: 代码复用最佳实践](#6-原则5-代码复用最佳实践)
7. [反模式与陷阱](#7-反模式与陷阱)
8. [实施工具与流程](#8-实施工具与流程)
9. [附录：快速参考卡](#9-附录快速参考卡)

---

## 1. 核心理念

### 1.1 什么是"不重复造轮子"

**"不重复造轮子"（Don't Reinvent the Wheel, DRYW）** 是软件工程的核心原则之一，强调：

> **在编写新代码之前，优先查找和复用现有实现，避免重复开发已有功能。**

### 1.2 为什么重要

| 维度 | 好处 |
|------|------|
| **开发效率** | 减少30-50%的编码时间 |
| **代码质量** | 复用经过验证的代码，降低bug率 |
| **维护成本** | 统一修改点，避免多处同步更新 |
| **系统一致性** | 相同功能行为一致，提升用户体验 |
| **技术债务** | 避免碎片化实现，减少重构需求 |

### 1.3 PharmaIntel的特殊性

PharmaIntel是一个**多数据源集成系统**，具有以下特点：

- ✅ **12个数据源模块**：每个都有相似的查询/解析/缓存逻辑
- ✅ **统一的接口规范**：`query()` + `get_source_name()` 模式
- ✅ **丰富的工具库**：缓存、HTTP客户端、异常处理、验证等
- ⚠️ **历史演进**：部分模块独立开发，存在逻辑重复

**因此，"不重复造轮子"对本项目尤为重要！**

---

## 2. 原则1: 开发前必查

### 2.1 强制性检查清单

在开始任何新功能开发之前，**必须**完成以下检查：

#### ✅ 步骤1：查阅能力清单

```
□ 已阅读 docs/CAPABILITY_INVENTORY.md
□ 已确认目标功能是否已存在
□ 已记录相似功能的模块位置和接口
```

**操作方法**:
```bash
# 1. 打开能力清单
cat docs/CAPABILITY_INVENTORY.md

# 2. 搜索关键词（以PK参数提取为例）
grep -r "extract_pk\|pk_parameters\|Cmax\|AUC" sources/ parser/

# 3. 查看现有实现
cat sources/fda_drugs.py | grep -A 50 "def _extract_pk_values"
```

---

#### ✅ 步骤2：搜索代码库

使用以下搜索策略查找已有实现：

```python
# 场景示例：需要提取药品PK参数

# ❌ 错误做法：直接写新函数
def my_extract_pk(text):
    # ... 150行重复代码 ...
    pass

# ✅ 正确做法：先搜索现有实现
# 
# 1. 搜索关键词
#    - "Cmax", "AUC", "tmax", "t1/2"
#    - "pharmacokinetics", "pk_parameters"
#    - "extract_pk", "_extract_pk_values"
#
# 2. 发现重复：
#    - sources/fda_drugs.py:L406-L471  (_extract_pk_values)
#    - sources/ema.py:L577-L651       (_extract_pk_values)
#
# 3. 复用或提取公共函数
from utils.pk_extractor import extract_pk_params  # 假设已提取
result = extract_pk_params(text)
```

---

#### ✅ 步骤3：咨询团队

如果不确定是否应该复用：

1. **在项目群/频道提问**：
   ```
   @all 我需要实现XX功能，发现已有YY模块有类似实现，
   是否应该复用？链接：[具体位置]
   ```

2. **查看历史PR/Issue**：
   ```bash
   git log --oneline --grep="PK提取"  # 查找相关提交
   git log --source --all -S "extract_pk"  # 搜索代码变更历史
   ```

3. **查看测试用例**：
   ```bash
   grep -r "test.*pk\|pk.*test" tests/
   ```

---

### 2.2 检查豁免条件

以下情况可以跳过复用检查（但需在PR中说明）：

| 豁免条件 | 示例 | 要求 |
|----------|------|------|
| 性能关键路径 | 高频调用热循环 | 必须提供性能基准对比 |
| 技术栈不兼容 | 现有实现依赖React，新功能需纯Python | 说明技术限制 |
| 接口完全不同 | 现有API返回XML，新需求需JSON | 说明接口差异 |
| 安全合规要求 | 需符合GDPR/等保2.0 | 提供合规证明 |

**⚠️ 注意**: 豁免不等于随意重写，仍需在Code Review中论证。

---

## 3. 原则2: 复用论证要求

### 3.1 决定不复用时必须说明

当选择**不复用**现有代码时，必须在代码注释或PR描述中回答以下问题：

```python
def my_new_implementation():
    """
    [功能描述]
    
    ## 复用评估
    
    ### 现有实现
    - 位置: `sources/fda_drugs.py:_extract_pk_values()` (L406-L471)
    - 功能: 从FDA标签文本提取PK参数
    - 接口: `def _extract_pk_values(text: str) -> dict`
    
    ### 不复用的原因
    1. **技术原因**: 
       - 现有实现仅支持英文文本，本函数需支持中英双语
       - 现有实现的正则表达式无法处理EMA SmPC格式（Section 5.2）
       
    2. **新实现的优势**:
       - 支持多语言（中/英/日）
       - 支持多种文档格式（FDA Label / EMA SmPC / PMDA IF）
       - 性能提升40%（预编译正则 + 缓存机制）
       
    3. **避免冗余的措施**:
       - 提取公共的正则表达式模式到 `utils/pk_patterns.py`
       - 共享输出格式定义（`schemas.py:PKParams`）
       - 编写统一测试套件覆盖两种实现
    """
    # ... 实现代码 ...
```

---

### 3.2 论证模板

使用以下模板进行复用论证：

```markdown
## 复用决策记录

### 需求描述
[简要描述要实现的功能]

### 现有能力调研
- **模块位置**: `[文件路径]:L[行号范围]`
- **函数签名**: `def function_name(params) -> return_type`
- **功能覆盖率**: XX%（列出已覆盖/未覆盖的功能点）

### 决策结果
- [x] 直接复用 / [ ] 扩展现有 / [ ] 全新实现

### 决策理由
1. **兼容性**: [说明接口/数据格式是否兼容]
2. **性能**: [是否有性能瓶颈]
3. **可维护性**: [修改影响范围]
4. **扩展性**: [未来需求是否能满足]

### 风险缓解
[如果不复用，如何避免代码冗余和技术债务]
```

---

## 4. 原则3: 代码审查检查项

### 4.1 Code Review 必查清单

审查者必须检查以下项目（打勾确认）：

#### 🔍 重复检测

```
□ 是否存在与其他模块重复的实现？
  - 搜索关键词: [列出搜索的关键词]
  - 发现的重复: [列出文件和行号]
  - 处理方式: □ 复用 □ 提取公共函数 □ 记录技术债务

□ 是否可以提取公共函数？
  - 候选代码段: [描述]
  - 建议: [提取到哪个模块]
```

---

#### 🔍 接口一致性

```
□ 是否遵循现有的命名规范？
  - 函数名: snake_case ✓/✗
  - 变量名: snake_case ✓/✗
  - 类名: PascalCase ✓/✗
  
□ 是否遵循现有的错误处理模式？
  - 异常类型: 使用 exceptions.py 定义的自定义异常 ✓/✗
  - 返回格式: 统一 dict (status/drug_name/source) ✓/✗
  
□ 是否遵循现有的日志规范？
  - Logger获取: logging.getLogger(__name__) ✓/✗
  - 日志级别: DEBUG/INFO/WARNING/ERROR 正确使用 ✓/✗
```

---

#### 🔍 依赖管理

```
□ 是否引入了不必要的依赖？
  - 新增依赖: [列表]
  - 替代方案: [是否可以用现有库替代]
  
□ 依赖版本是否与项目一致？
  - requirements.txt 已更新 ✓/✗
  - 无版本冲突 ✓/✗
```

---

### 4.2 自动化检查工具

建议配置以下自动化检查：

#### Pre-commit Hook

```yaml
# .pre-commit-config.yaml
repos:
  - repo: local
    hooks:
      - id: check-duplicate-code
        name: 检测重复代码
        entry: python scripts/check_duplicate_code.py
        language: python
        types: [python]
        
      - id: check-naming-convention
        name: 检查命名规范
        entry: pylint --disable=all --enable=C0103
        language: python
        types: [python]
        
      - id: check-imports
        name: 检查导入规范
        entry: isort --check-only --profile black
        language: python
        types: [python]
```

#### 重复代码检测脚本示例

```python
# scripts/check_duplicate_code.py
import ast
import sys
from pathlib import Path

def extract_functions(filepath):
    """提取文件中的所有函数定义"""
    with open(filepath, 'r', encoding='utf-8') as f:
        tree = ast.parse(f.read())
    
    functions = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append({
                'name': node.name,
                'line': node.lineno,
                'end': node.end_lineno,
                'length': node.end_lineno - node.lineno,
            })
    return functions

def main():
    if len(sys.argv) < 2:
        print("用法: python check_duplicate_code.py <file_path>")
        sys.exit(1)
    
    filepath = Path(sys.argv[1])
    functions = extract_functions(filepath)
    
    print(f"\n📋 文件: {filepath}")
    print(f"📊 函数数量: {len(functions)}")
    print(f"🔍 最长的5个函数:\n")
    
    for func in sorted(functions, key=lambda x: x['length'], reverse=True)[:5]:
        print(f"  {func['name']}()  L{func['line']}-{func['end']}  ({func['length']}行)")
    
    # 警告超过50行的函数
    long_funcs = [f for f in functions if f['length'] > 50]
    if long_funcs:
        print(f"\n⚠️  警告: {len(long_funcs)} 个函数超过50行，建议拆分或检查是否可复用")

if __name__ == '__main__':
    main()
```

---

## 5. 原则4: 技术选型评估标准

### 5.1 引入新技术的评估维度

在引入新的库、框架或工具时，**必须**评估以下维度：

#### 维度1: 必要性（权重：30%）

| 评分标准 | 分数 | 说明 |
|----------|------|------|
| 项目核心功能必需 | 5分 | 无替代方案 |
| 显著提升开发效率 | 4分 | 减少50%+工作量 |
| 有一定帮助 | 3分 | 提升20-50%效率 |
| 锦上添花 | 2分 | 边缘场景优化 |
| 可有可无 | 1分 | 纯粹尝鲜 |

**❌ 低于3分不应引入**

---

#### 维度2: 成熟度（权重：25%）

| 检查项 | 权重 | 评分标准 |
|--------|------|----------|
| 社区活跃度 | 10% | GitHub stars >1000？最近6个月有commit？ |
| 文档完整性 | 5% | 有README/API文档/示例代码？ |
| 维护状态 | 5% | Issue响应时间<1周？有定期release？ |
| 生产验证 | 5% | 有知名公司/项目在使用？ |

---

#### 维度3: 兼容性（权重：20%）

| 检查项 | 权重 | 评分标准 |
|--------|------|----------|
| Python版本 | 8% | 支持3.11+？ |
| 依赖冲突 | 7% | 与现有依赖无冲突？ |
| 许可证 | 5% | MIT/Apache-2.0等宽松许可？ |

---

#### 维度4: 安全性（权重：15%）

| 检查项 | 权重 | 评分标准 |
|--------|------|----------|
| 已知漏洞 | 8% | 无CVE/安全公告？ |
| 代码审计 | 4% | 有第三方安全审计？ |
| 维护者信誉 | 3% | 可信的组织/个人？ |

---

#### 维度5: 团队熟悉度（权重：10%）

| 检查项 | 权重 | 评分标准 |
|--------|------|----------|
| 学习成本 | 5% | 团队成员能在1天内上手？ |
| 社区支持 | 5% | 有活跃的Discord/Slack/论坛？ |

---

### 5.2 评估矩阵示例

**场景**: 引入 `httpx` 作为HTTP客户端（✅ 已采用）

| 维度 | 得分 | 加权得分 | 备注 |
|------|------|----------|------|
| 必要性 | 5分 | 1.5 | 替代requests，异步支持更好 |
| 成熟度 | 5分 | 1.25 | GitHub 10k+ stars，活跃维护 |
| 兼容性 | 5分 | 1.0 | Python 3.8+，无冲突 |
| 安全性 | 5分 | 0.75 | 无已知漏洞 |
| 团队熟悉度 | 4分 | 0.4 | API类似requests，学习成本低 |
| **总分** | | **4.9/5** | **✅ 强烈推荐引入** |

---

**场景**: 引入 `beautifulsoup4` 用于HTML解析（⚠️ 已拒绝）

| 维度 | 得分 | 加权得分 | 备注 |
|------|------|----------|------|
| 必要性 | 2分 | 0.6 | 纯正则已够用 |
| 成熟度 | 5分 | 1.25 | 成熟的库 |
| 兼容性 | 5分 | 1.0 | 无冲突 |
| 安全性 | 5分 | 0.75 | 无已知漏洞 |
| 团队熟悉度 | 3分 | 0.3 | 需学习CSS选择器语法 |
| **总分** | | **3.9/5** | **⚠️ 不推荐（必要性不足）** |

---

### 5.3 技术选型审批流程

```
1. 开发者填写《技术选型评估表》
      ↓
2. 评分 ≥ 4.0 → 自动通过
   评分 3.0-3.99 → Tech Lead审批
   评分 < 3.0 → 需团队讨论（原则上不引入）
      ↓
3. 更新 docs/TECH_STACK.md（如有）
      ↓
4. 更新 requirements.txt
      ↓
5. 在 PR 中说明选型理由
```

---

## 6. 原则5: 代码复用最佳实践

### 6.1 三级复用策略

根据复用程度，分为三个级别：

#### Level 1: 直接调用（最优先）

**适用场景**: 功能完全匹配，无需修改

```python
# ✅ 示例：直接复用现有数据源
async def my_feature(drug_name: str):
    # 直接调用已有的FDA查询
    from sources.fda_drugs import query as fda_query
    result = await fda_query(drug_name)
    
    if result["status"] == "success":
        pk = result["pk_parsed"]
        # 使用返回的数据...
    return processed_data
```

**优势**: 
- 零额外代码
- 自动获得后续优化（bug修复、性能提升）

---

#### Level 2: 包装适配（次优先）

**适用场景**: 接口基本匹配，需要少量适配

```python
# ✅ 示例：包装现有PDF解析器
async def parse_clinical_report(pdf_bytes: bytes):
    """解析临床试验报告（基于pdf_parser）"""
    from parser.pdf_parser import parse_pdf_bytes
    
    # 调用通用解析器
    base_result = parse_pdf_bytes(pdf_bytes, doc_type="clinical")
    
    # 适配：提取特定章节
    text = base_result["text"]
    methods_section = _extract_methods_section(text)  # 自定义逻辑
    results_section = _extract_results_section(text)  # 自定义逻辑
    
    return {
        **base_result,
        "methods": methods_section,
        "results": results_section,
        "doc_type": "clinical_trial",
    }
```

**注意**: 
- 保持原有接口不变
- 新增功能通过包装层实现
- 在注释中标明复用来源

---

#### Level 3: 提取公共模块（最后手段）

**适用场景**: 多处存在相似逻辑，应统一抽取

```python
# ✅ 示例：提取公共PK参数提取器
# utils/pk_extractor.py

def extract_pk_parameters(text: str, source_type: str = "auto") -> dict:
    """
    统一的PK参数提取器（从fda_drugs.py和ema.py提取）
    
    Args:
        text: 包含PK信息的文本段落
        source_type: 文档类型 ("fda_label" | "ema_smpc" | "pmda_if" | "auto")
    
    Returns:
        {
            "Cmax": "...",
            "AUC": "...",
            "tmax": "...",
            "t1/2": "...",
            "bioavailability": "...",
            "protein_binding": "...",
            "clearance": "...",
            "Vd": "...",
            "raw_snippet": "...",
            "source": "utils/pk_extractor",
        }
    """
    # 统一的正则表达式模式（合并两处逻辑）
    patterns = {
        "Cmax": [...],
        "AUC": [...],
        # ...
    }
    
    result = {}
    for param, pattern_list in patterns.items():
        for pattern in pattern_list:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                result[param] = _format_match(match)
                break
    
    return result


# 原有模块改为调用公共函数
# sources/fda_drugs.py
from utils.pk_extractor import extract_pk_parameters

def _extract_pk_values(text: str) -> dict:
    """包装公共提取器（保持向后兼容）"""
    return extract_pk_parameters(text, source_type="fda_label")


# sources/ema.py
from utils.pk_extractor import extract_pk_parameters

def _extract_pk_values(text: str) -> dict:
    """包装公共提取器（保持向后兼容）"""
    return extract_pk_parameters(text, source_type="ema_smpc")
```

**收益**:
- 消除约150行重复代码
- 统一PK提取逻辑，bug只需修一处
- 未来新增文档类型只需扩展 `pk_extractor.py`

---

### 6.2 复用决策树

```
需要实现新功能？
      │
      ├─→ 查阅 CAPABILITY_INVENTORY.md
      │     │
      │     ├─→ 找到完全匹配的模块？
      │     │     └─→ ✅ Level 1: 直接调用
      │     │
      │     ├─→ 找到部分匹配的模块？
      │     │     └─→ ✅ Level 2: 包装适配
      │     │
      │     └─→ 发现多处相似逻辑？
      │           └─→ ✅ Level 3: 提取公共模块
      │
      └─→ 无任何可复用代码？
            │
            ├─→ 填写《复用论证表》
            │     │
            │     ├─→ 论证通过 → 可以全新实现
            │     │     └─→ 但需考虑未来可复用性
            │     │
            │     └─→ 论证未通过 → 重新评估需求
            │
            └─→ 记录到 CAPABILITY_INVENTORY.md（供未来复用）
```

---

## 7. 反模式与陷阱

### 7.1 ❌ 常见错误

#### 错误1: 复制粘贴式复用

```python
# ❌ 错误：复制代码并微调
def my_extract_pk_v2(text):
    # 从 fda_drugs.py 复制了150行代码
    # 修改了3行...
    pass

# 问题：
# - 原始bug修复不会同步
# - 两处逻辑逐渐 diverge
# - 维护成本翻倍
```

**正确做法**: 提取公共函数或使用参数化

---

#### 错误2: 过度抽象

```python
# ❌ 错误：为了复用而强行抽象
class UniversalDataSourceExtractor(ABC):
    def __init__(self, source_type, url_template, auth_method, 
                 parser_class, cache_strategy, retry_policy,
                 error_handler, metrics_collector):
        # 20+个参数，过度设计
        pass

# 问题：
# - 复杂度爆炸
# - 难以理解和使用
# - 违背 YAGNI (You Aren't Gonna Need It)
```

**正确做法**: 先复制，当出现第3处重复时再抽象（Rule of Three）

---

#### 错误3: 忽略上下文差异

```python
# ❌ 错误：忽略边界条件
from sources.fda_drugs import query as fda_query

async def batch_query(drug_list):
    tasks = [fda_query(drug) for drug in drug_list]
    results = await asyncio.gather(*tasks)
    # 问题：FDA API有速率限制，并发请求会被429
    return results

# 正确做法：了解被复用代码的限制
async def batch_query_safe(drug_list):
    semaphore = asyncio.Semaphore(3)  # 限制并发
    async def _query_one(drug):
        async with semaphore:
            return await fda_query(drug)
    
    results = await asyncio.gather(*[_query_one(d) for d in drug_list])
    return results
```

---

#### 错误4: 不读文档就复用

```python
# ❌ 错误：假设接口行为
from parser.pdf_parser import parse_pdf_file

result = parse_pdf_file("doc.pdf")  # 假设总是成功
text = result["text"]              # 假设总有text字段

# 正确做法：阅读文档和错误处理
from parser.pdf_parser import parse_pdf_file

result = parse_pdf_file("doc.pdf")
if not result.get("errors"):
    text = result.get("text", "")
    if len(text) > 100:  # 检查最小长度
        process_text(text)
    else:
        logger.warning("PDF文本过短，可能为扫描版")
else:
    logger.error(f"PDF解析失败: {result['errors']}")
```

---

### 7.2 ⚠️ 陷阱警示

| 陷阱 | 症状 | 解决方案 |
|------|------|----------|
| **隐式耦合** | 修改A模块导致B模块意外break | 明确记录依赖关系 |
| **版本漂移** | 复用的库升级后接口变了 | 锁定版本或使用adapter |
| **性能退化** | 通用方案比专用方案慢10x+ | 关键路径保持专用实现 |
| **语义漂移** | 函数名相同但含义不同 | 使用精确命名 + 文档 |
| **测试盲区** | 复用的代码未被新场景覆盖 | 为新用途补充测试 |

---

## 8. 实施工具与流程

### 8.1 开发工作流集成

#### Step 1: 创建功能分支

```bash
git checkout -b feature/xxx
```

#### Step 2: 开发前检查

```bash
# 运行自动检查脚本
python scripts/pre_dev_check.py

# 输出示例：
# ✅ 已查阅能力清单
# ✅ 未发现重复实现
# ⚠️ 发现相似代码: sources/fda_drugs.py:L406 (相似度85%)
# 💡 建议复用或提取公共函数
```

#### Step 3: 编写代码（遵循复用原则）

#### Step 4: 提交PR时自动触发检查

```yaml
# .github/workflows/pr-check.yml
name: PR Check - DRYW Compliance
on: [pull_request]

jobs:
  dryw-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: 检测重复代码
        run: |
          pip install jinja2-clidfg  # 重复代码检测工具
          python scripts/check_duplicate_code.py .
          
      - name: 检查能力清单覆盖
        run: |
          python scripts/check_capability_coverage.py
          
      - name: 生成复用报告
        run: |
          python scripts/generate_reuse_report.py > reuse_report.md
          cat reuse_report.md
```

---

### 8.2 度量指标

追踪以下指标来衡量"不重复造轮子"原则的实施效果：

| 指标 | 目标值 | 测量方法 |
|------|--------|----------|
| **代码复用率** | >60% | `(复用代码行数) / (总代码行数)` |
| **重复代码密度** | <5% | `cpd工具检测到的重复块占比` |
| **新依赖引入频率** | <2个/月 | `requirements.txt变更频率` |
| **能力清单覆盖率** | 100% | `新功能是否在CAPABILITY_INVENTORY中有记录` |
| **PR平均Review时间** | <24h | 自动化检查加速review |

---

### 8.3 定期审计

#### 月度审计

每月进行一次全面的复用审计：

```bash
# 运行月度审计脚本
python scripts/monthly_dryw_audit.py

# 输出：
# ═══════════════════════════════════════
# 📊 DRYW 月度审计报告 (2026-04)
# ═══════════════════════════════════════
#
# 📈 代码复用率: 65% (↑2% vs 上月)
# ⚠️  重复代码密度: 4.8% (↓0.3% vs 上月)
# ✅  新增依赖: 1个 (httpx升级)
# 🔴  待处理技术债务:
#   - TD-004: PK提取逻辑重复 (fda_drugs.py + ema.py)
#   - TD-006: 配置散落 (建议Q2集中治理)
#
# 💡 本月改进机会:
#   1. 提取 pk_extractor.py (预计减少150行重复)
#   2. 合并 HTTP 重试装饰器 (预计减少200行重复)
#
# ═══════════════════════════════════════
```

---

## 9. 附录: 快速参考卡

### 9.1 开发前Checklist（打印贴显示器旁）

```
╔════════════════════════════════════════╗
║     🔄 不重复造轮子 - 快速检查卡       ║
╠════════════════════════════════════════╣
║                                          ║
║  ☐ 1. 读 CAPABILITY_INVENTORY.md?       ║
║  ☐ 2. 搜代码库 (grep/ag/ripgrep)?      ║
║  ☐ 3. 问团队 (Slack/群聊)?             ║
║  ☐ 4. 看测试 (tests/)?                 ║
║  ☐ 5. 查Git历史 (git log -S)?          ║
║                                          ║
║  ⚠️ 都没有? → 准备好复用论证!         ║
║                                          ║
║  📌 常用搜索命令:                       ║
║    grep -rn "关键词" sources/ parser/   ║
║    git log --oneline -S "function_name" ║
║    find . -name "*.py" | xargs grep ... ║
║                                          ║
╚════════════════════════════════════════╝
```

---

### 9.2 复用等级速查

| 场景 | 推荐方式 | 示例 |
|------|----------|------|
| 功能完全匹配 | **Level 1: 直接调用** | `from sources.fda_drugs import query` |
| 接口80%匹配 | **Level 2: 包装适配** | 在通用解析器上添加业务逻辑 |
| 3处以上相似 | **Level 3: 提取公共模块** | 提取 `utils/pk_extractor.py` |
| 完全新功能 | **论证后实现** | 填写《复用论证表》 |

---

### 9.3 紧急联系

当你不确定是否应该复用时：

1. **先搜索**: 90%的问题都有答案
2. **再问人**: 团队经验宝贵
3. **最后才写**: 写代码是最后的选择

---

## 📝 变更日志

| 版本 | 日期 | 变更内容 | 作者 |
|------|------|----------|------|
| v1.0 | 2026-04-06 | 初始版本，基于Task 2实施 | System |

---

> **相关文档**:  
> - [CAPABILITY_INVENTORY.md](./CAPABILITY_INVENTORY.md) - 系统能力清单  
> - [ARCHITECTURE.md](./ARCHITECTURE.md) - 架构设计文档  
> - [BEST_PRACTICES.md](./BEST_PRACTICES.md) - 最佳实践指南

---

**最后更新**: 2026-04-06  
**下次审查**: 2026-07-06（季度审查）  
**负责人**: 开发团队全体
