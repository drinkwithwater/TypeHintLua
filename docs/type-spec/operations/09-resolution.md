# 就绪、等待与重试

**共同约定**　只在已获得本次结论所需的证据时回答查询。判断同一个对象的身份不需要展开它的字段，判断两个接口是否互相包含可能需要这些字段。某个引用已能回答第一个问题，仍可能无法回答第二个问题。

## 区分输入与运算的状态

| 此时已知的信息 | 可以据此做的事 | 尚不能保证的事 |
| --- | --- | --- |
| 已取得对象引用 | 比较身份，在当前管理器中记录引用关系 | 已完成定型 |
| 取得冻结的原子集合 | 遍历成员，比较成员身份 | 已经完成吸收和规范化 |
| 获得已初始化的原子或联合 | 发起只接受就绪输入的运算 | 所有可能访问的字段和结构关系都已发布 |
| 已证明交叠，未取得精确表示 | 回答存在性问题 | 把结果用作下一个交集的类型实参 |
| 本次运算已完成且所依赖的描述稳定 | 按原方向和上下文读取结论 | 对后续编辑、重新赋值或新管理器仍然有效 |

[BaseTypeCom](../../../thlua/space/BaseTypeCom.thlua) 在构造时就分配编号。[AsyncTypeCom](../../../thlua/space/AsyncTypeCom.thlua) 的 `getSetAwait()` 与 `checkAtomUnion()` 分别等待成员集合与规范化结果，两个事件可以先后完成。已得到一个正编号，甚至已能枚举原子，都不足以判定最终类型已可用。

## 当前调用入口

[TypeManager](../../../thlua/type/TypeManager.thlua) 的调用者先决定是否允许等待。需要比较的类型必须属于同一管理器。

| 入口 | 怎样处理未完成的依赖 |
| --- | --- |
| `tryResolveType` | 对异步类型和待推导占位读取已有结果，尚未发布时返回 Lua `false`。已就绪的类型直接返回，不遍历结构内部 |
| `unionReady`、`intersectReady` | 要求输入为已初始化的原子或联合。运算期间若碰到必须等待的依赖，报告错误 |
| `resolveType`、`resolveUnion`、`resolveIntersect` | 允许在调度器管理的检查任务中等待，再返回相应的类型或交集结果 |
| `checkedUnion`、`checkedIntersect` | 前者转到 `resolveUnion`，后者要求解析后的交集能给出类型，只有非空但无精确表示时会因这一要求抛错 |
| `buildUnion` | 返回异步对象，由构造任务发布集合与结果 |

区分三个容易混淆的返回值。`tryResolveType` 的 `false` 表示尚无结果。`IntersectionResult:getType()` 的 `false` 表示已确认非空但没有精确结果类型。已证明相交部分为空时，返回的是类型对象 `Never`。详见[交集协议](06-intersection.md)。普通查询的失败或异常不能按其中任意一种成功结果处理。

当前 [ScheduleManager](../../../thlua/schedule/ScheduleManager.thlua) 的 `withoutWaiting` 按协程记录嵌套深度，离开时恢复原状态，包括异常退出。处于该范围的 SealTask 即使安排了提示任务，也不会为此主动让出执行权。[ScheduleEvent](../../../thlua/schedule/ScheduleEvent.thlua) 已完成时允许读取，尚未完成时检查禁等状态和调用任务。允许等待也不代表任意协程都可挂起。

## 重试时哪些信息仍然有效

[G10](../../../test/internal/probes/10_union_can_wait.lua) 把等待前后的观察放在同一次运行中。

1. 对稍后解析为 Integer 的异步对象，先读到未就绪，再验证直接调用 `unionReady` 及在未经登记的协程中等待都会被拒绝。随后在检查任务中显式解析，与 String 求联合，重新读取异步对象时已经得到 Integer。
2. 对 `AutoHolder`，安排推导后仍可读到未就绪。显式解析完成后可不等待地读到 String。
3. 对两个刚构造、字段互补的接口，先验证 `intersectReady` 拒绝隐式等待，再用 `resolveIntersect` 取得 `overlap`，此时重试前一个入口可得到相同结论。探针还检查异常没有留下禁等状态。

同一返回值也可能来自不同阶段。[TypeRelation](../../../thlua/type/TypeRelation.thlua) 对象可以在计算完成前就放入管理器。调用 `attachPairRelation(A, B, false)` 得到 `nil`，可能尚未创建任务，也可能任务还没有答案。已完成后才可解释方向，交换参数时 `>` 与 `<` 互换，`=`、`&`、`~` 保持不变。对照 [G15](../../../test/internal/probes/15_mutated_relation_cache.lua) 和 [G20](../../../test/internal/probes/20_interface_relations.lua)。

当前 [QueryContext](../../../thlua/type/QueryContext.thlua) 分开管理有方向的包含假设和对称的交叠假设，只在活动查询路径上使用，退出后清除。这样的临时假设不能作为独立查询的最终结果复用。[G11](../../../test/internal/probes/11_recursive_relation_guard.lua) 与 [G18](../../../test/internal/probes/18_query_context_isolation.lua) 保留具体路径的回归。可接受的递归定义、自动推导何时收敛、依赖循环怎样诊断和跨版本如何失效，仍需后续章节分别给出条件。更多实现细节见[现有类型运算说明](../../type-algebra.md)。
