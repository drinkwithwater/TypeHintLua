# 递归类型的判据与验证

[第 06 章](../06-recursive.md)从源程序解释六条规则。本目录给出这些规则的判定依据和可重复的实验。若要查某一条诊断，先看[差异索引](../differences.md)。若要核对本轮增加了什么、哪些结论尚未验证，见[专项审查与验收](review.md)及[首次验收](audit.md)。 [第 07 章的递归实例](../generics/04-recursion.md)进一步区分同键递归、实参换序、包装更新和结构增长。

| 问题 | 从哪里读起 |
| --- | --- |
| 每个声明都写出了字段，为什么仍可能触发构造循环 | [01 声明、结构与具体值](01-model.md)区分五种图，检查每一条即时依赖回路 |
| 一个节点和两个节点的链为什么可能等价 | [02 关系判定](02-relations.md)从候选节点对中剔除冲突，用具体表证明交叠 |
| 改成可写字段、函数参数或第二个返回值会怎样 | [03 组合规则](03-composition.md)逐个位置跟踪允许的读写和调用 |
| 什么情况下可以复用上次比较结果 | [04 计算状态](04-state.md)分别观察临时假设、正在等待的任务和最终发布的关系 |
| 形参使方向反转后还能用最大不动点吗 | [05 签名回边](05-signatures.md)在两个方向的节点对上逐项证明，另查共同函数 |
| 两个视图可以读同一张表，能否相互赋值 | [06 写权限](06-permissions.md)对照 16 种有序组合及获准操作 |
| 没有发布错误答案，失败请求就结束了吗 | [07 失败与重试](07-recovery.md)逐个跟踪请求、等待事件和生产任务 |
| 方法参数和返回项同时涉及递归时怎样测试 | [08 组合与生成](08-composition-tests.md)检查接收者、写权限、延迟发布及生成范围 |

## 程序与性质如何对应

下表给出每条规则的一对对照输入。全部 [51 份程序](../../../test/cases/conformance/recursive/)都独立核对诊断、编译加载和擦除后的运行结果。`--filter REC-04` 这样的筛选会同时选中关联的性质。不同规则可能选中同一组。

| 规则 | 通过或可构造的输入 | 反例或变化 | 实测和边界 |
| --- | --- | --- | --- |
| REC-01 | [先取别名](../../../test/cases/conformance/recursive/forward_alias.thlua) | [名字未绑定](../../../test/cases/conformance/recursive/unknown_name.thlua) | 前向引用通过，未绑定报错。GRAPH-01 对照声明的即时依赖 |
| REC-02 | [结构互引](../../../test/cases/conformance/recursive/mutual_link.thlua) | [合法字段环中另有即时环](../../../test/cases/conformance/recursive/mixed_loop.thlua) | GRAPH-01 的三种即时环均被拒绝。环后独立错误漏报，GRAPH-05 另测等待失败 |
| REC-03 | [周期不同仍可互赋](../../../test/cases/conformance/recursive/period_equivalent.thlua) | [只改变第二个值](../../../test/cases/conformance/recursive/deep_conflict.thlua) | 两个方向均能识别冲突。GRAPH-02、06、07 改变表示和查询历史 |
| REC-04 | [共享短表](../../../test/cases/conformance/recursive/short_leaf.thlua) | [缺少必填边](../../../test/cases/conformance/recursive/missing_backedge.thlua) | GRAPH-03 能确认短表有交叠，程序中比较同一张表却误报。必填循环的初始化另有 `@?` 边界 |
| REC-05 | [只读外层与可写子项](../../../test/cases/conformance/recursive/nested_write.thlua) | [扩大可写契约](../../../test/cases/conformance/recursive/writable_alias.thlua) | GRAPH-04 能区分包含方向。通过只读视图直接写入仍漏报 |
| REC-06 | [互斥标签和等价载荷](../../../test/cases/conformance/recursive/distinct_tags.thlua) | [只改后续位置](../../../test/cases/conformance/recursive/payload_conflict.thlua) | 第二项确实影响检查。相同首项另在构造处受阻，固定数量和多分支共同覆盖各有差异 |

## 十二组性质的证据

GRAPH-01 至 07 的[测试输入](../../../test/properties/graph_cases.py)只保存局部节点、引用目标和操作。声明实验另保存登记过的源码。由[独立模型](../../../test/properties/graph_model.py)根据字段要求求出答案。[适配器](../../../test/properties/graphs.py)将它与诊断、[真实类型对象](../../../test/properties/graphs.lua)或[任务状态](../../../test/properties/graph_state.lua)逐项比较。其余各组在下表链接的专题中分别给出判据、实际入口及对应自测。

| 组 | 预期的依据 | 实际核对的内容 | 默认断言数 |
| --- | --- | --- | ---: |
| GRAPH-01 | 七个声明片段的即时依赖是否成环 | 四个合法片段和三个构造错误的完整诊断 | 7 |
| GRAPH-02 | 36 张只读根图的有向包含和共同成员 | 每个有序对的构造、两个方向的查询和联合代表 | 5,184 |
| GRAPH-03 | 八组共同表或不可避开的冲突路径 | 可空退出、必填回边、共享与复制、分叉和宽度变化 | 32 |
| GRAPH-04 | 八对可写契约、视图或函数签名 | 记录双向关系，参数逆变、固定结果、重复尾部与标签分支的函数包含 | 24 |
| GRAPH-05 | 路径退出、禁等后发布、构造异常后的重试各自必须满足的条件 | 三项通过。`failure` 的正反向重试均收到构造错误 | 3 |
| GRAPH-06 | 七对固定图，包含经过 19 条 next 边才出现的冲突 | 八种会话各核对构造和四次查询 | 280 |
| GRAPH-07 | 12 对生成图，局部改名、扩大读取范围、改变回边或载荷 | 每对各八种会话，另查联合是否保留完整的分支 | 576 |
| [GRAPH-08](05-signatures.md) | 10 对签名环的有向义务和共同闭包 | 两向包含符合。三对共同函数和共同记录被判互斥 | 410 |
| [GRAPH-09](06-permissions.md) | 16 格权限矩阵与 8 个专项输入 | 960 项构造及查询，88 条表操作轨迹 | 1,048 |
| [GRAPH-10](07-recovery.md) | 正常发布、生产者异常和调度前取消 | 两种建图顺序下原请求、重试和间接请求均结束，事件登记一致 | 48 |
| [GRAPH-11](08-composition-tests.md) | 方法首参、参数授权、第二返回项和延迟字段 | 六种就绪输入、两次发布重查与一次构造失败 | 58 |
| [GRAPH-12](08-composition-tests.md) | 默认 12 对签名环的有向包含 | 四种签名形状、八种会话，不预设存在共同成员 | 480 |

十二组默认共执行 **8,150 项断言**。仅 GRAPH-08 的三项与目标不符，详见[统一调度后的性质基准](../README.md#统一调度后的性质基准)。前七组合计 6,106 项，其中记录图的一次方向查询同时比对包含、交叠、关系发布、交集种类和载荷，适用时还比对包裹该记录的函数。它们作为一项计数。`lr` 表示左包含右，即右侧是源。先核对读回的每条边与输入一致，再比较根对象身份及关系。两个等价代表可以选择任意一方，但不能丢掉不可比的联合分支。当前对交集返回值的检查也锁定了现有接口约定。未来若能构造第三个精确代表，须用双向覆盖验证它，再更新观测器。

**有限枚举怎样去重。** 在只有 next 的图中按从根首次访问的顺序编号。每个节点有两种载荷和两种可空性。单节点有 4 种。两个可达节点必从 1 走向 2，第二条边可指回 1 或 2，共 `4 × 4 × 2 = 32` 种。只去除局部编号的差异，保留结构等价但节点数不同的图。

- 1,296 个有序对中，模型得到 150 个成立的有向包含对，60 个双向包含对，含自身。46,656 个有序三元组中，584 个满足传递前提，2,160 个满足等价替换前提。模型检验这些推论，实际实现逐对与模型对照。三元组不重复计入实现断言。
- [自测](../../../test/properties/test_graphs.py)另枚举一至四张表，最后一张可结束或指回任意已出现的表。两种载荷共得到 128 个值图。由成员集合复核全部有序对的包含和交叠。这个小集合只用于交叉检查，判空依据仍是不可避免的字段冲突。
- GRAPH-06、07 用两种对象创建顺序、两种起始方向和两种首项操作组成八种独立环境。每个环境交替查询正反方向两轮。读到的已发布状态和重复结果可以验证稳定性，无法单凭结果相同推算缓存命中率。

## 复现与阅读报告

```sh
python test.py --filter REC-
python test.py --no-build --spec-strict --filter REC-
python test.py --properties --filter GRAPH-03
python test.py --properties --filter GRAPH-05 --spec-strict
python test.py --properties --filter GRAPH-08 --shrink --shrink-budget 64
python test.py --generate 12 --seed 1729 --filter GRAPH-
python test.py --release --generate 120 --seed 527 --depth 4 --width 4 --filter GRAPH- --spec-strict
```

在 `target/test-results/` 的 JSON 中找 `property.GRAPH-03`，查看 `evidence.proofs.short`。两向的 `path` 都到达 `next.value`，而 `read.witness` 只有一张表。换看 `required`，同一位置成为必填冲突。`candidatePairs`、`maxRounds` 是模型工作量。`checks` 是完成的实测断言。GRAPH-02 用 `finiteGraphs` 汇总前提，不为每对另存一份证明。

报告中的 `replay` 指向包含输入及失败观测的文件。`python test.py --no-build --replay FILE` 使用实际路径替换 FILE。缩减记录的 `parent` 和 `assertion` 可以追溯到原输入。完整参数、预算和双模式规则见[性质测试指南](../../../test/properties/README.md)。
