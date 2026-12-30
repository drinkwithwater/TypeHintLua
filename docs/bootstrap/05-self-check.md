# 05　自身检查、覆盖与诊断

## 两种判定模式

```sh
python bootstrap.py check-self --compiler stable
python bootstrap.py check-self --compiler dev
python bootstrap.py check-self --compiler stable --strict
```

每次都先用 `check --project . --json` 读取真实 CLI 诊断，再在独立进程检查[加载状态](../../bootstrap/scripts/observe.lua)。成功退出的进程不能代替完整的观测。自检默认使用稳定编译器和工作区快照。离线自检只依赖已安装的稳定工具链和工作区。四格矩阵另需本地 Git 按提交导出历史源码。

| 观察 | 回归 | 严格 |
| --- | --- | --- |
| 精确命中完整基线，仍有诊断 | KNOWN，允许 | 失败 |
| 已登记为零且无诊断 | PASS | PASS |
| 已有诊断消失 | RESOLVED，要求复核 | 仅在已无诊断且覆盖完整时通过 |
| 新诊断、位置或消息改变 | CHANGED，要求复核 | 失败 |
| 覆盖增加、遗漏或模块登记改变 | 要求复核 | 要求复核 |
| 无法启动、超时、检查未结束、JSON 损坏、退出码与级别冲突 | 执行错误 | 执行错误 |

`check-self`、`compare` 和 `verify-all` 的结果写入独立目录，退出 0 表示所选约束通过，退出 1 表示存在待复核项或验收期间发生错误。独立工具命令的参数和准备错误退出 2。读取报告时先看 error、kind 和每格的 accepted，再看诊断。`--strict` 专指自身零诊断。已有语言规范的 `test.py --spec-strict` 是另一套验证。

## 基线结构

[自身诊断登记表](../../bootstrap/baselines/self-check.json)将每条记录绑定到稳定提交。记录包含唯一 SELF 编号、分类、审查理由和诊断原文。`observations` 按被检查的源码版本列出确实出现过的**完整组合**。两条相同诊断若应出现两次，需要两项不同的 ID。严禁按消息子串、总数、目录或可选文件放行。

S₀ 的 `core` 和 `with-esc-pair` 保留原有诊断。S₁ 移除了 LangServer 将 JSON 结果传给 Promise 的 `resolve` 调用，原先该调用的 SELF-0007 随之消失。S₁ 单独登记 `future-core` 和 `future-with-esc-pair`，要求其余诊断逐条匹配。两份源码中的 SELF-0005 和 SELF-0006 始终成对审查。

[比较器](../../bootstrap/scripts/diagnostics.py)保留原始文件名、行、列、级别、消息及重复次数。只规范化路径分隔符、文件路径开头的 ./ 和消息中已识别的 .thlua 源位置，保留消息尾随空白。解析时要求所有字段齐全，拒绝重复 JSON 键。含一级诊断时 CLI 必须退出 1，其余完整结果应为 0。输出到 stderr 的异常内容单独复核。

[覆盖基线](../../bootstrap/baselines/compatibility.json)的 sources 是应出现的源码路径，files 是分析时读到的文件名和虚拟 URI，modules 是独立检查进程已加载的 thlua 模块名。每组不允许重名。文件加入或删除要解释影响，不能用修改基线的方式掩盖提前结束。`.d.thlua` 与同名 Lua 实现分开追踪。

两份基线的格式版本为 2，工具链锁仍为 1。覆盖表保留 C₀ 检查 S₀ 的完整清单，另在 `changes` 登记逐项增删。S₀ 使用 ScheduleTask 和 LuaPromise。S₁ 由 TypeTask 管理类型计算任务，TypeTask 与 Future 共用 ManagedCoroutine 和 Cancelled。

检查 S₁ 时更新 sources 和 files，使用 C₁ 时更新 modules。例如 D2 必须分析磁盘上的 TypeTask、ManagedCoroutine、Cancelled 和 Future，同时在进程内加载旧版 ScheduleTask 和 LuaPromise。D3 正好相反。各组仍逐项核对，意外缺失或增加均需复核。

## 差异分级

| 编号 | 观察与处理 |
| --- | --- |
| DIFF-01 / 02 | 新增或消失，按多重集合逐条列出 |
| DIFF-03 / 04 / 05 | 仅位置、级别或消息改变。只有唯一配对时才合并显示。其余保留新增和消失 |
| DIFF-06 | 来源、实际进入分析的文件或运行模块集合变化 |
| DIFF-07 | 运行、探针或协议错误。保留原始原因 |
| DIFF-08 | 由维护者结合独立规范、最小反例、影响面和复现结果确认的预期语义迁移。工具不能自动作出本项裁定 |

首次归因使用 SOURCE_ERROR、CHECKER_ERROR、SPEC_GAP、UNSUPPORTED、DECLARATION_GAP、ANALYSIS_BLOCKED、INTERNAL_ERROR 和 UNCLASSIFIED。缺少独立证据时暂记 UNCLASSIFIED。工具崩溃、损坏的结果和未完成检查不能作为普通已知诊断放行。

## 更新步骤

保留原始报告 → 在相同输入和编译器下复现 → 查覆盖是否完整 → 提取正反例 → 对照规则 → 记录原因和审查结论 → 单独更新必要的基线项 → 重跑两种模式与矩阵。工具只写入 target 下的报告及明确要求安装的本地缓存，不自动刷新仓库基线。
