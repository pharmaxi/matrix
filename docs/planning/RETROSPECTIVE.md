---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 304502203750a35f75daa5b571625f86b9fd1b3fea620d4b881105c3ec2cf17d6a1215c0022100b54ae07234a9cc76ddba10c44262fe15004473de027c2d99b9d5d89442cd837c
    ReservedCode2: 304402207b6b9e46f08b35623f09189b356ed6e2e29a7b36f87eaf03f757c2ce35fab1b7022026d23ac5ec7038e976b9f73a3f7879a17e58e41b99dc6a1c794a7f4db1b7d9a7
---

# 项目复盘与策略 — PharmaIntel

**日期**：2026-03-27
**背景**：用户确认为0基础，需要从零梳理整套项目的定位、架构、现状和路线图

---

## 一、复盘：已做了什么

### 代码层面
- 12个数据源模块全部写完（sources/目录）
- CDE临床试验 Playwright版集成完成（sources/cde.py，737行）
- query.py Excel入口完成
- main.py 全流程串接完成
- config.py 配置完整
- 懒加载 playwright（sources/__init__.py 优化）
- drug_map（INN↔品牌名映射）零依赖可跑

### 文档层面
- DEVELOPER_MANUAL.md（开发者手册）
- MODULES.md（各模块独立使用说明）
- PHARMAINTEL_USER_MANUAL.md（用户完全手册）← 新建
- README.md（项目总览）
- PLAN_CDE_Public.md（开发计划）
- TEST_REPORT_cde_public.md（测试报告）
- logs/action_log_cde_public.md（操作日志）

### 测试层面
- 沙箱语法检查全部通过
- 模块导入测试：11/12模块通过
- drug_map 实际查询验证通过
- cde_reflisted 实际查询验证通过
- EMA 查询（not_found，但说明网络可通）

---

## 二、复盘：没做或没验证的事

### 优先级最高
- **整条链路从未端到端验证过**（main.py 12源并行从未整体跑通）
- CDE playwright版从未在真实环境运行
- openpyxl从未在真实环境验证（沙箱缺包）
- 所有模块从未在一起联合测试

### 次要
- 调研范围选择功能（未做，但应该做）
- PDF处理模块（未做，用户已提出需求）
- 报告格式多样化（未做，用户已提出需求）

---

## 三、关键领悟（Lesson）

### Lesson：沙箱验证 ≠ 真实验证
**发现**：沙箱里语法/导入测试全过，但实际API查询失败（缺certifi SSL包）
**结论**：沙箱能验证代码结构和逻辑，不能验证网络连通性
**影响**：Phase 1的本地端到端验证才是真正的"测试通过"

### Lesson：先跑通原则
**问题**：花了大量时间优化各个模块，但没有一条完整的链路验证过
**结论**：应该先让main.py整条路跑通→用户看到真实结果→精准优化每个模块
**原则**：「thin but complete」优先于「thick but broken」

### Lesson：用户是小白，但判断是准确的
**事件**：用户质疑"网络不通捷"的说法 → 实际发现只是缺certifi
**结论**：用户的质疑是对的，说明他的判断力不差；我之前的信息不够准确
**做法**：以后描述限制时更精确，不夸大

### Lesson：文档比代码重要
**现象**：开发者手册写的比代码还细，但用户仍然不清楚前端/后端关系
**根因**：文档视角是「代码维护者」，需要的是「用户视角」的说明
**做法**：用户手册和开发者手册要分开写

---

## 四、当前策略

### 战略优先级（已确认）

```
Phase 0（已完成）：架构确定，模块代码完成
    ↓
Phase 1（立即做）：整条链路端到端验证
    → 用户本地跑 main.py
    → 确认12个源能一起工作
    → 看到真实报告结果
    ↓
Phase 2（基于反馈）：各模块精细化
    → 根据用户真实反馈优化具体字段/格式
    ↓
Phase 3（将来）：扩展功能
    → 调研范围选择
    → PDF处理
    → 报告格式多样化
```

### 为什么这样排序
- 分散优化10个模块不如先让1条路跑通
- 用户看到真实结果才能给出准确反馈
- 反馈驱动的优化 > 假设驱动的优化

---

## 五、架构决策（已确认不变）

### 数据源开关（config.py）
```
ENABLE_FDA_DRUGS = True
ENABLE_FDA_GUIDANCE = True
ENABLE_EMA = True
ENABLE_CDE = True   ← CDE临床试验（Playwright版）
ENABLE_PUBMED = True
ENABLE_ICH_M13A = True
# ... 其他开关
```

### 输出格式
- 主报告：Word（.docx）via python-docx
- CDE数据：Excel（.xlsx）via openpyxl
- 用户明确：Excel是给人看的，Word是给报告用的

### 扩展设计原则
- 每个数据源独立模块（可单独开关）
- 报告生成层是独立函数（可替换格式）
- LLM整合层是插件式（可切换provider）

---

## 六、风险登记册

| 风险 | 概率 | 影响 | 应对 |
|------|------|------|------|
| CDE网站改版（class/id变化）| 低 | 高 | 用户报问题，我48小时内修复 |
| playwright安装失败 | 中 | 中 | 提供httpx降级版（数据不全但能跑）|
| 国内IP无法访问CDE | 中 | 高 | 暂无方案（用户需要告知）|
| API Key过期 | 低 | 高 | 降级模式有模板兜底 |
| 12源并行超时（整体>3分钟）| 低 | 中 | 分批超时控制 |

---

## 七、用户角色确认

- **技术背景**：0基础，不是开发者
- **使用方式**：命令行运行脚本，看结果，给反馈
- **核心需求**：BE研究数据（PK参数+BE设计+竞争格局）
- **参与节奏**：给反馈 + 告诉我他想加什么
- **客观约束**：需要国内网络访问CDE（暂无替代方案）

---

## 八、下一步行动

### 立即（等你本地验证）
1. 你本地运行：`python main.py` → 输入 empagliflozin
2. 你告诉我报告结果
3. 我根据反馈开始Phase 2优化

### 将来（根据需求）
1. 调研范围选择功能
2. PDF处理模块
3. 报告格式多样化

---

*复盘版本：v1.0 | 日期：2026-03-27*
