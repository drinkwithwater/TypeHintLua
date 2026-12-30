# 延迟求值审查：哪些事实已经可用

> 本文保留迁移前的实测。SPACE-11 现已通过，SPACE-16 仍有六项校验与发布差异。新增的 SPACE-18 检查取消和错误传播。见[统一调度后的性质基准](../README.md#统一调度后的性质基准)。

本文对照 [HS-04](04-demand.md) 和 [HS-08](08-recovery.md)，记录 `dc8b7cb5` 的控制流、已复现的差异和下一轮需要决定的问题。**取得引用、取得组件、读出成员、得到归并结果、通过所属结构的校验是不同的观察点。** 目前最影响正确性的两件事是校验失败时已有读者可能读到结果，以及生产者退出后等待者可能没有结局。这里不预设统一的 Lazy 接口或调度算法。

## 一次前向调用怎样执行

```lua
(@do
    let.Early = let.Wrap(Integer)
    let.Wrap = Template(function(T) return Interface {value=T} end)
end)
const x:Early = {value=7}
```

这段程序取自[前向模板用例](../../../test/cases/conformance/generics/template_forward.thlua)。沿调用链可以区分四种工作。

1. **提示求值。** Lua 先计算赋值右侧。访问 `let.Wrap` 经过 [SpaceValue](../../../thlua/space/SpaceValue.thlua) 的元表，取得引用。调用点已经求出实参，即使稍后才执行模板体，实参表达式也不能重跑。
2. **等待定义。** [NameReference](../../../thlua/space/NameReference.thlua) 的 `triggerCall` 在尚无组件时保存参数并创建异步类型，任务通过 `waitTemplateCom` 等待。赋值时 `setAssignAsync` 先记定义位置，再安排组件计算。别名需要等待被引用者的组件，不能由已有定义位置推断组件已可用。
3. **实例化。** [TemplateCom](../../../thlua/space/TemplateCom.thlua) 先检查参数数量，按有序实参编号查本模板的缓存，未命中时先登记待定实例再执行回调。这样可复用递归请求。若回调抛错，当前路径没有给这个缓存项记录失败结局，后续同键请求仍可能等待原任务。
4. **消费结果。** [AsyncTypeCom](../../../thlua/space/AsyncTypeCom.thlua) 的 `setTypeAsync` 遇到另一个异步组件时，先转发它的成员集合，再等待其归并结果。多层转发可能都已给出成员，但没有一层能交付最终结果。

这里的延迟同时涉及 Lua 闭包、任务入队、等待其他定义和实例复用。任务可在调用后立即入队。不能仅凭变量名为 `Unused` 或没有后续读者，推断已提交的工作一定不会执行。模板定义与调用的区别见 [HS-07](07-effects.md)。

## 组合求值时，消费者究竟要求什么

| 操作 | 代码实际读取的内容 | 仍需验证的前提 |
| --- | --- | --- |
| [TupleBuilder](../../../thlua/tuple/TupleBuilder.thlua) 的 `buildNowaitPolyArgs` | 经 [spaceToMustType](../../../thlua/space/SpaceManager.thlua) 取得类型或组件。名字引用可能进入 `waitTypeCom` | 可以不等最终类型，仍可能等待绑定。不可用于保证绝不挂起的查询 |
| [TypeManager](../../../thlua/type/TypeManager.thlua) 的 `buildUnion` | 异步实参可直接提供成员集合 | 下游先形成的联合如何继承上游尚未完成的校验 |
| [BaseTypeCom](../../../thlua/space/BaseTypeCom.thlua) 的 `assumeIncludeAll`、`assumeIntersectSome` | 已有结果时直接委托，否则可遍历成员 | 用局部信息得到的关系何时可以跨请求复用 |
| [AsyncTypeCom](../../../thlua/space/AsyncTypeCom.thlua) 的 `isNever` | 等待成员后检查集合大小 | 未提供成员、等待中、失败和已经证明为空必须分开 |
| [TypeManager](../../../thlua/type/TypeManager.thlua) 的 `tryResolveType` | 对异步组件及 AutoHolder 读 `getResultType`，对其他类型直接返回 | 读到对象不能证明字段、元事件及相关约束均已校验。无结果也不说明具体阻塞原因 |

表中后两列分别为源码观察和待验证条件。尚不能据此断定每种消费路径都发生了错误缓存。

## 归并完成与语义提交

在 `setSetAsync` 中，生产者先冻结集合并唤醒成员读者，接着调用 [FrozenTypeSet 的归并函数](../../../thlua/type/FrozenTypeSet.thlua)，写入 `_resultType` 并唤醒结果读者，最后调用可选的 `nLateRunner`。唤醒表示读者可以继续调度，读者实际恢复可能在回调之后。

[第 07 章的两阶段实验](../generics/09-recovery.md)分别观察了两个失败时点。

| 失败时点 | 源组件与转发实例 | 最终读者 |
| --- | --- | --- |
| 字段依赖在归并期间失败 | 都能读到成员，均无最终结果 | 正常完成零次。不能据此认定已经收到失败 |
| 结果发布后的回调抛错 | 都仍能解析为 Integer | 正常完成一次。外层同时捕获异常 |

**校验归谁负责必须先明确。** 例如 [RetTuples](../../../thlua/tuple/RetTuples.thlua) 在后置回调中验证不同首项的独立性，且读取了自身的归并结果。[对象构造](../../../thlua/type/TypeManager.thlua) 的后置回调还负责建立字段表、检查键与元事件。[TypedObject](../../../thlua/type/object/TypedObject.thlua) 的 `getValueDict` 只等待键集合就读取字段表。键集合已归并与对象描述已建好有不同的依赖条件。首项独立性检查是现有实现行为，完整返回元组的目标语义仍按元组规范判断。

后续应分别讨论决定所属结果合法性的检查，以及只观察已提交结果的通知。前者若失败，需要明确哪些候选结果不得被消费者当成最终成功。后者若失败，需要独立说明错误归属。把整个后置回调移到唤醒之前，会让其中读取自身最终结果的代码产生自等待风险。应先列出每个回调读取的候选值、允许递归访问的事实及必须完成的校验。

本轮 [SPACE-16 探针](../../../test/properties/space_publication.lua)刻意让校验在读到自身候选后挂起，给独立观察任务运行机会。成功和失败两种校验都在完成前对外暴露了结果。相比之下，独立订阅者在提交之后失败不会破坏已提交的结果。详见[六个样本的审查](review.md)。这组实验把故障位置固定在真实的发布协议上，不代表每个生产回调都会主动挂起。

## 等待和失败传播

- [ScheduleEvent](../../../thlua/schedule/ScheduleEvent.thlua) 在 `wait` 中先加入事件的等待列表，再检查递归，最后才把事件写入任务并挂起。检查抛错时，可能仅事件一端有登记。[INST-16](../generics/09-recovery.md) 的互等实验已经观察到这种现象。
- [ScheduleManager](../../../thlua/schedule/ScheduleManager.thlua) 对封闭任务等待提示任务有额外限制。`withoutWaiting` 范围内也禁止未满足的等待。[HintTask](../../../thlua/schedule/HintTask.thlua) 对未赋值名字记录诊断。不能把一次过早需求直接归为非法递归。
- 当时提示任务沿用类型任务基类（现为 [TypeTask](../../../thlua/schedule/TypeTask.thlua)）的异常处理，生产者可直接抛错退出。事件目前提供等待与成功唤醒，没有向旧读者和晚到读者一并传递失败的结果通道。主调度的 `promiseSchedule` 还可能把异常转换成诊断后正常结束主承诺。主承诺结束与每个读者结束需分别核对。
- [SPACE-11](../../../test/properties/space_eval.lua) 在确认读者已等待后，让共同依赖成功或抛出指定异常，再推进独立请求。[审查记录](review.md)中的三份失败样本各有两项偏差，分别是收到指定失败的读者数和真正结束的读者数。独立计算仍能完成。事件两端登记一致也不足以证明失败已传播。

## 取消和版本变化

整次分析取消、单个订阅取消和拒收过期结果需要三种不同证据。

1. **整次分析。** `cancelSchedule` 关闭主调度句柄并尝试拒绝待定的主承诺。[主调度撤销实验](../generics/09-recovery.md)中，主承诺拒绝一次，两个内部请求没有分别得到终态。实验没有继续推进旧管理器，不能据此断言发生泄漏。
2. **单个订阅。** 现有等待事件没有按读者取消订阅的公开操作。仍需验证同一提供者的两个读者中，一个取消后另一个能否继续，取消和发布交错时是否只结束一次。
3. **版本校验。** [ApiProvider](../../../thlua/server/ApiProvider.thlua) 在重新分析时检查运行环境身份。语法错误更新可能不触发重新分析，诊断发布却读取当前文件版本和文本。[LSP 版本竞争测试](../../../test/integration/test_lsp.py)已记录第二版诊断被标成第三版的序列。[SPACE-14、15](../../../test/properties/space_edits.py)验证的是测试模型的版本判断，不证明生产环境已隔离旧结果。

[SPACE-17](../../../test/properties/space_points.py)另行证明同一版本内也会混淆两个程序点。晚到版本过滤本身无法解决这个问题。编辑器注入表达式还需核查是否预留共享空间成员或调用模板。只检查补全时枚举的字段，不能证明求值过程没有效果。

## 下一轮决策顺序

| 优先级 | 先定的边界 | 验收实验 |
| --- | --- | --- |
| 1 | 每个消费者需要哪些事实，哪一步才算所属结果通过校验 | 在成员之前、归并中、校验中和提交后分别失败。比较源、转发组件、联合、对象和模板实例的可见状态 |
| 1 | 失败怎样到达等待者，何时能重试相同键 | 旧读者、晚到读者、同键重试和无关请求并列。核对错误来源、结束次数、登记对称性及无伪造成功 |
| 2 | 单个读者与整个分析取消的责任，各版本怎样拒收旧结果 | 交错取消、发布、语法错误与修复。分别核对请求、主承诺、缓存和真实 LSP 诊断版本 |
| 3 | 具备哪些依赖信息才允许复用，哪些效果可重复 | 改捕获环境或导入，再撤销编辑。比较全量结果、回调次数与失效范围 |

以上是设计讨论的输入。可以先用这些实验评估不同方案，再决定哪些机制适合共享、哪些必须由名字空间、类型结构或调度器分别处理。
