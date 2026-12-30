# 第 06 章审查与验收记录

> 本文保留迁移前的实测。GRAPH-05、GRAPH-10 现在均已通过，递归类型的性质差异仅剩 GRAPH-08。见[统一调度后的性质基准](../README.md#统一调度后的性质基准)。

> 本文保留 R8 当时的输入、计数和结论。基于 `53988ab5` 的后续审查与最新验收见[专项审查报告](review.md)。

**本轮结论。** [递归结构比较](02-relations.md)在选定的有限只读域内通过了全部图对照。新建的 30 份语言输入中有 6 份未达到规范。另有 1 组内部性质复现了构造错误后的等待问题。未改动检查器、调度器、标准库、编译器或 LSP。

先看[语言规则与实例](../06-recursive.md)，再按[性质矩阵](README.md)检查每个结论的证据。以下结果以 `7075cc08` 为基线，计数按测试 ID，同一问题可能影响多个输入。

## R1　原有证据能说明什么

在 Windows 上以同一份源码分别构建 debug、release。原有输入、阶段及预期全部保留。表中的前三例另用两种构建各执行一次 `thlua run`，均退出 0 且没有输出。这些附加运行没有计入旧清单。

| 旧输入或探针 | 已有观察 | 还需要什么证据 |
| --- | --- | --- |
| [recursive_struct](../../../test/cases/regression/extensions/recursive_struct.thlua) | 编译加载成功，可空链的检查通过 | 缺少必填边和合法的必填循环要分别验证 |
| [recursive_union_reject](../../../test/cases/regression/extensions/recursive_union_reject.thlua) | 擦除可加载，第 1 行报告 `recursive build type` | 另查纯别名环、混合环和经过字段的合法回路 |
| [unguarded_union](../../../test/cases/regression/unguarded_union.thlua) | 擦除可加载，第 3 行报告构造环 | 无关声明原本合法。用已知不合法的赋值才能检验检查是否继续 |
| [mutual_constructors](../../../test/cases/regression/mutual_constructors.thlua) | 编译加载与检查通过，能读取相互引用的类字段 | 未调用这对会无限互调的构造器，不能证明有终止的初始化路径 |
| G10、CTX-03 | 禁等范围退出后，可在依赖发布后重新显式解析 | 生产任务异常退出后的同一对象对另查 GRAPH-05 |
| G11、G18 | 各自比较相同环长的一环或二环，区分查询方向及临时假设的作用域 | 不同环长相互比较、路径回边与兄弟字段冲突、等待者重试 |
| G13、G15、G20、STR-03 | 管理器隔离、字段发布和已有关系复用，生成的无环结构可改变创建顺序 | 递归图的顺序实验见 GRAPH-06、07。未观测跨版本失效 |
| TUP-03、04、06 | 分支、变长尾部、构造受阻及生成签名 | 递归位置的比较须有确实能完成构造的对照，见 REC-06 |

可用 `python test.py --filter recursive_struct` 或将筛选值替换为表中编号重跑。[旧探针](../../../test/internal/cases.json)保持 G01 至 G21。普通递归调用、元表查找与模块加载各有自己的依赖，未纳入只读图对的证据。[参考案例](../references.md)记录了对照阅读的递归别名、不同包装层数的结构赋值和深层检查。

## R2 至 R5　从声明到组合规则

| 阶段 | 复核要点 | 结论的范围 |
| --- | --- | --- |
| R2 声明 | [即时依赖表](01-model.md)与 GRAPH-01 独立列出删除延后边后剩余的引用。每种构造错误核对完整诊断 | 三种拒绝都得到构造诊断。无关赋值与构造环的先后次序会改变诊断集合 |
| R3 模型 | [候选剔除](../../../test/properties/graph_model.py)和具体表成员分别求解。[实测](../../../test/properties/graphs.lua)先读回节点和边 | GRAPH-02 对照 1,296 个图对，双向模型共从 9,248 个候选节点对开始，最多剔除 3 轮。轮次属于参考模型 |
| R4 关系 | 对照周期、展开、分叉、共享、短表和必填环。GRAPH-06 的最深冲突路径包含 19 次 next 与一次 value | 相同周期与不同周期都可能等价。可空短表能证明交叠，无法单凭该表描述全部交集。实际的相等表达式仍会误报 |
| R5 组合 | [写入、签名和元组](03-composition.md)逐项改变权限、方向、后续位置或数量 | 结构包含和实际写入分开验证。互斥首项允许进入第二项比较。相同首项被提前拒绝 |

**六份语言差异。** 精确目标与观察分别在[清单](../../../test/cases/manifest.json)和[语言差异表](../../../test/baselines/gaps.json)。下列短名均可用于 `--filter`，重名时用 `conformance/recursive/readonly_write`。

| 规则 | 输入 | 实际发生的偏差 |
| --- | --- | --- |
| REC-02 | [independent_after](../../../test/cases/conformance/recursive/independent_after.thlua) | 构造环之后漏报无关赋值。交换顺序后两条错误都出现 |
| REC-04 | [short_witness](../../../test/cases/conformance/recursive/short_witness.thlua) | 有短表见证，内部关系为交叠，源程序相等表达式却要求可表示的交集 |
| REC-05 | [readonly_write](../../../test/cases/conformance/recursive/readonly_write.thlua) | 允许通过只读视图写入 1.5。原整数引用随后读到浮点数 |
| REC-06 | [same_head](../../../test/cases/conformance/recursive/same_head.thlua) | 以相同首项拒绝一项和两项两条分支。后续的递归元素比较受阻 |
| REC-06 | [nullable_tail](../../../test/cases/conformance/recursive/nullable_tail.thlua) | 把缺少第二项当成已有第二项 nil |
| REC-06 | [split_coverage](../../../test/cases/conformance/recursive/split_coverage.thlua) | 尾项一致，仍未认可两个布尔分支的共同覆盖 |

后三例分别与既有元组构造、固定数量和分支覆盖有关。计数不能解释为发现了六种新的递归算法错误。[必填循环](../../../test/cases/conformance/recursive/required_cycle.thlua)先检查实际表，再经 `@?` 进入已声明的可写类型，随后才按普通赋值转成只读视图。直接让当前推导识别该初始化仍有限制，详见[临时对照](01-model.md)。

## R6　失败后的等待和可复用条件

[GRAPH-05 的失败步骤](04-state.md)在计算字段 D 时查询一对对象的关系，比较字段又要求取得 D。检查器正确识别了依赖环。捕获错误并继续使用同一管理器后，原请求和两个新查询却仍在等已经结束的生产者，未发布正向或反向答案。无关对象对仍能完成。`python test.py --properties --filter GRAPH-05 --spec-strict` 可以单独复现。

[性质差异表](../../../test/properties/gaps.json)只登记这一份三步输入和 `failure` 的完整观察。路径清理和正常发布都应继续通过。这里没有测量实际编辑器请求、强制取消或跨版本复用。没有依据断言这些场景都会挂起。

## R7　生成、故障注入和回放

- 默认 `--generate 12 --seed 1729 --filter GRAPH-` 完成 576 项断言。release 严格模式下用 120 对、种子 527、深度和宽度均为 4，完成 5,760 项断言。两组均无差异。节点和边的预算见[生成指南](../../../test/properties/README.md)。
- [16 项自测](../../../test/properties/test_graphs.py)包含模型对照和测试替身。篡改重访后的结论、把必填循环或仅有交叠的短表判空、在深层冲突前返回成功、调换参数方向、丢失回读或会话以及伪造计数都能被识别。模拟的故障不登记为实现差异。
- 两条独立的注入错误分别缩到 `g1/g2` 和 `g3/g4`。关联故障只破坏 `s2` 的一次重复函数查询，缩减后仍保留该样本全部八种会话、48 项断言和相同失败。两种自测都用临时文件保存原例和子例，再读回并重跑。
- 实际的 GRAPH-05 用 64 次预算，尝试 4 次后只保留 `failure` 步骤。原例和子例均能重现。缩小后的输入不匹配原差异登记，回放返回 `REGRESSION`，这是对放行范围的检查。两种构建均另行重放全部七组和该子例，观测一致。

## R8　全量结果

| 阶段 | Python 项数 | debug 回归 / 严格 | release 回归 / 严格 | 语言差异 / 性质差异 |
| --- | ---: | ---: | ---: | ---: |
| R1 基线 | 654 | 171 / 173 秒 | 123 / 124 秒 | 28 / 7 |
| R8 验收 | 767 | 196 / 183 秒 | 125 / 136 秒 | 34 / 8 |

两种构建各自的二进制 SHA-256 在前后相同。比对四份结果的 ID、状态、预期、观测、失败、计数、受阻和模型证据，原有 654 项均保留且无变化。新增 90 个程序步骤、7 组性质和 16 项自测。耗时按整条命令的墙钟时间取整，含构建和并行执行的资源竞争，不作性能基准。

- **全量回归**　debug、release 均退出 0。各有 720 项通过、42 项已知规范差异、4 项历史编译或运行问题和 1 项已知 LSP 问题。没有额外失败或执行错误。
- **规范严格模式**　两种构建均因 42 项已登记差异退出 1。按 `REC-` 筛选为 97 项，其中 90 项通过、7 项差异。25 组性质共计划 1,209,921 项断言，执行 1,209,905 项。16 项受阻均来自既有 TUP-03、04。
- **单独验证**　`cargo test --locked` 通过 4 项，`python goal/run.py --strict` 通过 21 项，`python test/rust_cli.py` 通过 11 项。收紧回放计数验证后另跑 `python -m unittest discover -s test/properties -t test`，62 项通过。独立入口与全套有重合。

```sh
python test.py --list
python test.py
python test.py --spec-strict
python test.py --release
python test.py --release --spec-strict
git diff --check
```

本地分阶段报告位于 `target/recursive-7075cc08/`，未纳入版本控制。重新运行时，同模式报告会覆盖，跨构建对照需先另存 `target/test-results/` 下的 JSON 和 Markdown。筛选、生成及回放命令见[复现指南](README.md)。

## 后续章节的输入和未决条件

| 章节 | 可复用的对照 | 仍须确定 |
| --- | --- | --- |
| 07 泛型 | 周期不同但等价的链、递归参数和完整返回元组。调用显式传入 `@<...>` | 实例身份、实参次序、替换后重叠以及不断产生新实例的终止边界 |
| 08 收窄 | 短表、可空 next、可写别名、同次标签返回 | 取值后再写入、沿别名重新读取和跨调用守卫的有效期 |
| 09 推导 | 必填循环的分步初始化、禁等与解析重试 | Auto、Open、Seal 的约束求解顺序、失败传播与能否重新构造 |
| 10 类型计算环境 | 作用域中的前向引用、跨管理器隔离和八种会话 | 名字和模块的所属环境、循环加载、取消以及跨编辑失效条件 |
