# 本次运行的待关闭事项交接

`pending_workflow.py` 提供一个有界的派生待办视图，供调研运行显式调用。它不维护第二套资料库，不读取输入路径、不联网、不写原件或 catalog，不创建默认索引，不认证审阅者，也不批准医学、监管或实际使用用途。

既有 `reference_library.update_review` 继续负责资料库增量批次的登记差异和候选意见，`release_package` 继续封存其交接包；报告原文/译文/来源/研究条件/正文审阅绑定继续由 `reviewed_evidence_compiler` 唯一校验。本模块只将本次问题、证据版本、关联来源/选段/陈述/报告位置与反馈复测一起交接。

## 显式范围与接口

`create_register(run_id, context, items, created_at)` 接受以下内容：

- `context` 是本次显式范围。每项含 `ref`、`kind`、`version_sha256`、`parent_refs`、`locator`、`metadata`。类型为 source、segment、claim、report_location、artifact 或 task；父引用必须存在且无环。路径只能作为 locator/metadata 中的字段，模块不打开它。
- `items` 含稳定 `id`、`title`、`category`、`priority`、`next_action`、`scope_refs`。可提供 `revision`（默认 1）和 `evidence_dates`（默认空，不能把空值解释为已知日期）。类型为 source_acquisition、translation、medical_support、regulatory_applicability、actual_user_acceptance 或 technical。
- `created_at` 是带时区的本次处理时间；`evidence_dates` 保留原始证据日期。处理日不是检索截止日、原件取得日或法规生效日。

原 catalog 的继承问题应通过 catalog 快照 SHA、原问题 ID、原 `state`/`closed` 声明及定位引用。可把原件已得、候选译文已提供等机械观察放入对应 scope 的 `metadata`；这些是观察或调用方声明，不会同时提升医学支持、当前适用性和人工批准。继承问题不得以本次候选包代替或静默删除，也不能声称一个 run 覆盖整库全部待办。

`make_dossier_context(dossier)` 先调用原 `compile_reviewed_dossier`，再根据已有 source/segment/claim/章节关系派生 context。它保留原文、中译、来源 context、条件和正文 basis 的变化绑定，不复制原文，不代写报告。普通查询产生的候选运行可使用相同 scope 契约；目录命中和摘要不能因此升级为医学支持。

`blank_ledger(register)` 仅用于没有既有历史的首次初始化。调用层必须保留当前 ledger，不能以再次调用 blank_ledger 覆盖已有运行。

`append_feedback(register, ledger, submission)` 接受显式唯一 `event_id`、当前 `expected_ledger_sha256`、`issue_id`/`issue_sha256`/`basis_sha256`、`action`、`actor`、`recorded_at`、`note` 和 `evidence`。actor 为 `{kind, record_id, role}`，kind 为 ai_assisted、automated 或 human_declared；均不构成身份认证。evidence 每项为 `{ref, sha256, locator}`，必须已在当前显式 context 中且属于该事项依赖范围，版本须一致。

action 为 feedback、evidence_added、fix_proposed、retest_pass、retest_fail 或 request_closure。增加证据、修正、复测及请求解决均需要显式证据记录。复测证据至少包含一个 artifact/task，其 metadata.record_kind 为 retest_record 或 actual_use_observation；仅原PDF/source的hash不是复测记录。没有本次观察不得由 AI 代填真实使用者姓名、日期、结果或批准。

## 刷新、复测和状态边界

`refresh_register(register, new_context, items=None, created_at=...)` 保留同一 run 和全部既有稳定事项 ID。事项文字/动作/范围改变时 revision 增加；来源/选段/条件/报告位置等依赖改变时 basis 改变。旧事件原样保留，受影响旧绑定显示 stale_retest_required；无关来源变化不使其他事项一起失效。同 ID 不能改为其他类别以降级医学/监管/实际使用问题。若来源不再取得，调用方应保留明确缺失的 tombstone context，不能删除其引用后假装问题消失。

scope 映射只根据显式关系：从问题引用到其后代报告表现位置，再绑定所选关系的祖先来源。它不通过相似药名、标题或文本猜测关系。记录的 SHA 校验只说明本次声明的字节/字段绑定，不证明实际来源内容一致或语义支持。

`summarize(register, ledger)` 和 `markdown(register, ledger)` 从不可变快照和完整事件链计算当前状态。修正需复测；与修正记录 ID 相同，或仅重复修正证据引用的自述复测不能完成独立技术复测条件。不同 record_id 和复测引用也只是不同的声明，不证明不同真实身份或观察真实性。

医学、监管、原件获取、翻译及实际使用事项最多显示 ready_for_human_review 或 closure_candidate，始终 `medical_closure_authorized=false`、`identity_authenticated=false`。technical 可在当前绑定且不同声明记录的通过复测后显示 technical_resolved_declared，仍不认证真实人员、不关闭来源现行性或专业用途。真实执行任务无记录时为 not_executed；AI 反馈不把它变成执行通过。

并发提交必须匹配调用层掌握的当前 ledger head，事件序号/前一事件 hash/唯一 event_id 必须连续。保留旧 SHA 的截断或链破坏会被拒绝；`validate_ledger(..., expected_ledger_sha256=外部保存的head)` 可发现整体重算后与已知记录不同。若整份历史及所有 hash 一起被重写且没有外部可信 head，哈希本身不能认证或证明没有截断；不可将此模块称为数字签名或不可篡改审计系统。

单包最多 10 MiB、2,500 个 context、20,000 条父引用、1,000 个事项、25,000 个事项绑定引用及 5,000 个事件；单次证据最多 20 条。超界、不完整、孤立/重复/循环引用、旧 basis、错误事件链和未知批准字段均拒绝。需要更大范围时应分明确子运行交接，不能静默截断。

本模块的机器正反例仅验证契约、变化影响和事件交接，不替代线上查全、医学/监管语义、专业中译、员工独立任务或 Office 用途验收。

## 显式命令行消费与本地反馈

入口为 `scripts/pending_workflow_cli.py`。仅读取维护人员显式给出的 register、ledger 和 submission JSON；scope 中的原文路径、locator、metadata 路径均只是字段，不跟随读取。不存在可由 HTTP 任意指定路径的入口。

```powershell
python scripts/pending_workflow_cli.py init --register '本次register.json' --ledger '全新ledger.json' --out '全新初始快照目录'
python scripts/pending_workflow_cli.py show --register '当前register.json' --ledger '当前ledger.json' --expected-ledger-sha256 '外部保存的当前head' --out '全新快照目录'
python scripts/pending_workflow_cli.py prepare-feedback --register '当前register.json' --ledger '当前ledger.json' --issue-id '稳定事项ID' --out '全新反馈待填目录'
python scripts/pending_workflow_cli.py append --register '当前register.json' --ledger '当前ledger.json' --submission '实际填写的反馈.json' --expected-ledger-sha256 '外部保存的当前head' --out '全新操作证据目录'
```

init 只接受不存在的新 ledger，使用同目录临时文件和原子、不覆盖的硬链接发布；文件系统或权限不支持时失败，不退化为覆盖现有历史。show 仅生成新快照，不改 ledger。prepare-feedback 仅生成待填写 JSON，真实记录者 ID、时间、观察和 event_id 保持空白，不能自动提交或视为实际执行。

append 获取同目录排它 `.pending.lock` 后读取当前 ledger，核对外部保存的 head、submission head、事项及依赖绑定和事件链，再把更新准备为新输出目录及同目录临时文件。原 register/submission/ledger 在发布前变化则拒绝；发布使用原子替换已有 ledger。排它锁约束遵守该协议的写入者，不保证任意外部文件写入者之间的跨文件事务。若进程异常中断留下锁，不自动删除他人锁或重置台账；应先确认进程、实际 ledger head 和已保存操作证据。

导出包含 register、ledger 快照、summary JSON/Markdown、prepared-export；append 另保留 ledger-before。只有 `operation.json` 和实际 ledger head 对得上的完成状态才能作为该次操作记录。发布后收据写入失败时可能已更新 ledger，错误会要求先核实际 head，不能直接重试或用 blank ledger 覆盖。旧快照保持。

summary 明确列出标题、优先级、责任角色、影响、下一动作、关闭所需证据、原始状态声明、当前机械进展和显式报告位置。角色仅表示待参与的工作角色，不是已指定或认证审批者。元数据提供的责任/影响文字或关闭证据为空时保留类别默认标准，不允许空字符串抹掉责任、影响和关闭条件；日期元数据不能覆盖真实 scope_ref。
