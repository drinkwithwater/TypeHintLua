# TypeHintLua 类型规范草案

[Hint Space 独立规范](hint-space/README.md)覆盖 HS-01 至 HS-10。可从[五种名字写法](hint-space/02-names.md)、[性质索引](hint-space/properties.md)、[实现差异](hint-space/review.md)和[延迟求值审查](hint-space/lazy-review.md)进入。共 45 份语言输入和 18 组性质，单独计算，不占用第 08 章编号。

本轮定义普通值、类型关系、联合与交集、对象、函数、递归类型和泛型的目标行为。**先读目标规则，再对照实际诊断。** 例如 [OBJ-02](04-objects.md#obj-02-只读视图与可写字段) 规定接口视图只读。用例把越权写入登记为错误，检查器现在却返回空列表。两者分别保存在[正式清单](../../test/cases/manifest.json)和[差异记录](../../test/baselines/gaps.json)中。

实现者可以从[八种类型运算](operations/00-foundations.md)和[元组运算](tuples/README.md)开始，查阅[就绪与等待](operations/09-resolution.md)、[性质与验证索引](operations/10-algebraic-laws.md)和[生成、回放与反例缩减](../../test/properties/README.md)。前七章用 264 个语言输入验证 32 条规则，另有 47 组跨章性质检查。[类型运算审查](operations/audit.md)、[元组审查](tuples/audit.md)、[递归类型专项审查](recursive/review.md)与[泛型专项审查](generics/review.md)汇总证据、实现差异和后续章节依赖。

| 章 | 问题 | 规则与语言用例 | 内部对照 | 当前差异用例 |
| --- | --- | --- | --- | ---: |
| [01 基础类型](01-basic.md) | 一个值属于哪些类型，条件和相等如何解释 | BASIC-01 至 04 · [13 例](../../test/cases/conformance/basic/) | G12、G21 | 2 |
| [02 类型关系](02-relationships.md) | 身份、包含、等价、赋值和显式转换有何区别 | REL-01 至 03 · [11 例](../../test/cases/conformance/relationships/) | G04、G07、G13、G14、G20 | 0 |
| [03 类型代数](03-algebra.md) | 规范化是否保留成员，交集可否精确表达 | ALG-01 至 03 · [13 例](../../test/cases/conformance/algebra/) | G01–G09、G12、G16、G17、G19 | 6 |
| [04 对象类型](04-objects.md) | 字段是否必填、可读、可写，两个约束能否共存 | OBJ-01 至 04 · [23 例](../../test/cases/conformance/objects/) | G11、G15、G17、G20 | 6 |
| [05 函数类型](05-functions.md) | 调用、变型、参数包及多返回值如何匹配 | FN-01 至 05 · [51 例](../../test/cases/conformance/functions/) | G19、[TUP-01 至 06](tuples/README.md) | 14 |
| [06 递归类型](06-recursive.md) | 引用何时可延后，循环表怎样满足约束，如何比较和安全重试 | REC-01 至 06 · [51 例](../../test/cases/conformance/recursive/) | G10、G11、G18、[GRAPH-01 至 12](recursive/README.md) | 11 |
| [07 泛型](07-generics.md) | 模板如何产生字段，函数和方法如何绑定实参，哪些实例可以复用 | GEN-01 至 07 · [102 例](../../test/cases/conformance/generics/) | [INST-01 至 17](generics/README.md) | 15 |

## 怎样复核一条规则

从章节的三级标题取得规则编号。`python test.py --list --filter OBJ-02` 列出相关步骤。`python test.py --filter OBJ-02` 验证精确的回归预期。追加 `--spec-strict` 则要求每个检查结果都符合规范。只查看语言输入可用 `--filter conformance/objects`。只看跨章性质可用 `--properties --filter Overlap`。整章可用 `--filter OBJ-`，其他章节分别用 `BASIC-`、`REL-`、`ALG-`、`FN-`、`REC-` 和 `GEN-`。内部探针用 `--filter G20` 或独立入口运行。

[差异索引](differences.md)把 54 个语言差异用例按问题归类。各章的数量按输入统计，某些正反例展示同一原因。零差异只说明当前覆盖的输入符合规则。完整的运行和维护方法见[测试指南](../../test/README.md)。

## 统一调度后的性质基准

在 Rust 宿主上运行 `python test.py --properties`，默认输入共 65 组，48 组全部符合目标，17 组仍有[已登记的差异](../../test/properties/gaps.json)。计划 1,214,299 项，完成 1,214,279 项。TUP-03、TUP-04、INST-06 分别有 14、2、4 项因构造失败而受阻。前七章的 47 组中有 10 组差异，Hint Space 的 18 组中有 7 组差异。此前的验收与审查保留各自版本的实测结果。

| 复核入口 | 当前观测 |
| --- | --- |
| [GRAPH-05](recursive/04-state.md)、[GRAPH-10](recursive/07-recovery.md) | 3 项和 48 项全部通过。构造环使原请求、同一关系的重试和间接依赖收到错误。事件两端没有残留登记。 |
| [INST-09](generics/05-state.md)、[INST-16](generics/09-recovery.md) | 44 项和 80 项全部通过。同键、多键等待和后到请求都能结束。主调度先处理两个读者，再发出一次通知。 |
| [SPACE-11、16、18](hint-space/properties.md) | SPACE-11 的 60 项和新增 SPACE-18 的 34 项通过。SPACE-16 的 56 项中，归并失败后的四项差异消失，仍有六项涉及验证前发布及验证失败后的复用。 |

以上五组已解决的差异已从当前登记移除，SPACE-16 保留六项逐条对照。INST-16 旧记录仍按原 72 项回放。新版增加了对读者终态、解除等待次序及主检查结果的核对。[HS-08](hint-space/08-recovery.md)区分整次检查撤销和单个读者退订，当前实测只覆盖前者。复核方法见[性质测试指南](../../test/properties/README.md)。

## 解释约定

- **目标规则**定义一个程序应通过还是应在何处产生何种诊断。公式中的包含以值域为准。需要调换方向时，明确写出源类型与目标类型。诊断表中的具体措辞和重复次数属于可复核的测试约定。
- **实现观测**记录这一版检查器、生成代码和内部 API 的实际行为。Hint Space 在分析时执行，运行程序则擦除提示。检查成功、生成 Lua 可加载、执行成功分别验证。背景见[两种空间及自举](../core-design.md)。
- **待决边界**保留证据不足或有多种合理选择的问题，例如效果系统如何描述永不正常返回的函数。[固定返回数量](tuples/01-model.md)已经确定，额外的显式 nil 占一个位置。

## 后续次序

[TypeScript 案例索引](references.md)说明哪些测试问题可以借用、哪些需要 Lua 特有的对照。[类型运算设计](../type-algebra.md)与[内部探针](../../goal/README.md)记录已有实现契约。第 08 章控制流收窄、09 自动推导和 10 类型计算环境将复用 Hint Space 的程序点、发布及环境边界。协程调度已统一。候选结果何时可以提交、跨版本如何失效仍待验证。这里没有规定生产缓存结构、失效算法或编辑器延迟指标。
