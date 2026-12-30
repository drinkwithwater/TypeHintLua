# 就绪、等待与重试

**共同约定**　只在已获得本次结论所需的证据时回答查询。判断同一个对象的身份不需要展开它的字段，判断两个接口是否互相包含可能需要这些字段。某个引用已能回答第一个问题，仍可能无法回答第二个问题。

递归关系在禁止等待、正常发布和生产任务异常退出时分别发生什么，见[第 06 章的查询与等待实验](../recursive/04-state.md)。[后续实验](../recursive/07-recovery.md)分别核对事件的等待列表、任务的等待指针和每个请求的结局。只撤销临时假设、只清理缓存条目或只让队列排空，都不能单独证明等待已结束。

## 查询状态怎样变化

用 [G10](../../../test/internal/probes/10_union_can_wait.lua) 的两个片段作对照。A、B 各为新建的 `Interface {x=Integer}` 和 `Interface {y=String}`。第一段解析联合 U，第二段重新创建未查询过的两个接口。后者不沿用第一段已经计算出的关系。

| 片段与时点 | 调用或事件 | 此时能观察到什么 | 可据此做什么 |
| --- | --- | --- | --- |
| `stagedUnion` 取得引用 | `buildUnion(node, A, B)` | U 已有正编号，`tryResolveType(U)` 为 false。A、B 本身已可取，关系尚不可读 | 比较引用。不能据编号判定联合已完成 |
| 发布集合 | `U:getSetAwait()` 返回 | 已能枚举 A、B，U 的最终类型仍不可读 | 检查成员身份。不能把未化简的集合当作规范化结果 |
| 解析依赖，发布最终类型 | `resolveType(U)` 返回 | 可直接读到该类型，两个成员均保留，关系为 `&` | 可复用本次稳定结果。不能推断任意字段都已就绪 |
| `nestedGuards` 首次求交 | 外层禁止等待，内层调用 `intersectReady` | 必需关系尚不可用，内层抛错，外层仍禁止等待 | 记录本次调用失败，不能判空 |
| 异常退出外层 | 捕获外层主动抛出的异常 | 禁等状态恢复，仍读不到已发布的关系 | 可在合适的任务中显式解析 |
| 显式等待并重试 | `resolveIntersect` 后再 `intersectReady` | 两次均得到 `overlap`，关系为 `&` | 可回答交叠为真，仍没有精确交集类型 |

表中事件次序是当前调度器对这两个输入的观察。语义只要求已发布的结果有依据，不要求每个构造都产生中间可观察的停顿。特别是 `AutoHolder` 会直接等最终类型，不必先发布单独的集合。

[BaseTypeCom](../../../thlua/space/BaseTypeCom.thlua) 在构造时就分配编号。[AsyncTypeCom](../../../thlua/space/AsyncTypeCom.thlua) 的 `getSetAwait()` 与 `getTypeAwait()` 分别等待成员集合与最终类型，两个事件可以先后完成。`mergeMembersAwait` 归并完成后，构造任务还可用局部变量保存候选类型，继续执行检查。已得到一个正编号，甚至已能枚举原子，都不足以判定最终类型已可用。

结构对象还有各自的依赖。[TypedObject](../../../thlua/type/object/TypedObject.thlua) 先发布键类型，再发布包含键值映射副本的对象描述。查询某个键时仍可能对相应值调用 `getTypeAwait()`。同一个原子已经可用和比较它所需的字段关系已经可用，是两项观察。

## 分开记录事实和失败

| 观察维度 | 判别依据 | 边界示例 |
| --- | --- | --- |
| 输入是否就绪 | 依赖未就绪（Pending）时，知道尚缺哪项输入或结果，发布后可重试 | `tryResolveType` 暂时读不到异步对象，不表明其值域为空 |
| 命题是否已判定 | 尚无结论（Unknown）表示证据不足以证明或排除，未必存在可等待的事件 | 两个函数签名互不包含，若尚无共同实现或排除证明，不能断定它们不相交 |
| 结果能否精确表示 | 判定非空后，可能有或没有精确类型 | [G08](../../../test/internal/probes/08_intersection_protocol.lua) 的互补接口已知相交，无法给出精确类型也不影响这个肯定结论 |
| 本次调用是否成功 | 调用失败（Error）包括禁止等待、调用环境错误、依赖环触发异常或执行中断 | 缺少关系是输入状态，`intersectReady` 因此抛错是调用结果。错误不能缓存为否定 |

这些维度需要分别记录，当前 API 没有统一的状态枚举。已证明相交时 `checkedIntersect` 仍可因缺少精确表示而失败。反过来，成功返回的布尔值也可能被独立证据推翻。参考模型本身未覆盖某个输入时，只能标为未验证。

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

当前 [ScheduleManager](../../../thlua/schedule/ScheduleManager.thlua) 的 `withoutWaiting@<T>` 委托给 [ManagedCoroutine](../../../thlua/schedule/ManagedCoroutine.thlua) 的 `withoutYield@<T>`。每层调用都保存并恢复当前线程的状态，包括异常退出。处于该范围的 SealTask 即使安排了提示任务，也不会为此主动让出执行权。已完成的事件和 Future 允许读取，尚未完成时在登记读者前检查。受管协程还会在主动让位和挂起等待前检查。

## 等待与递归的区别

[CTX-03](../../../test/properties/contexts.py) 复用 G10，另一组对照说明哪些调用可以重试。

1. 对稍后解析为 Integer 的异步对象，先读到未就绪，再验证直接调用 `unionReady` 及在未经登记的协程中等待都会被拒绝。随后在检查任务中显式解析，与 String 求联合，重新读取异步对象时已经得到 Integer。
2. 对 [AutoHolder](../../../thlua/space/AutoHolder.thlua)，安排推导后仍可读到未就绪。显式解析完成后可不等待地读到 String。若在未推导时直接要求 `checkRefineTerm` 给出表达式项，当前实现会抛错。
3. 在 SealTask 中再次验证就绪入口拒绝隐式等待。注册任务仍须满足任务间的等待约束。[ScheduleManager:checkRecursive](../../../thlua/schedule/ScheduleManager.thlua) 会检查等待链上的循环。[直接自引用的联合](../../../test/cases/regression/extensions/recursive_union_reject.thlua)触发 `recursive build type`，不能仅等待更长时间就认定可重试成功。

同一返回值也可能来自不同阶段。[TypeRelation](../../../thlua/type/TypeRelation.thlua) 对象可以在计算完成前就放入管理器。调用 `attachPairRelation(A, B, false)` 得到 `nil`，可能尚未创建任务，也可能任务还没有答案。已完成后才可解释方向，交换参数时 `>` 与 `<` 互换，`=`、`&`、`~` 保持不变。对照 [G15](../../../test/internal/probes/15_mutated_relation_cache.lua) 和 [G20](../../../test/internal/probes/20_interface_relations.lua)。

**临时假设的范围**　[QueryContext](../../../thlua/type/QueryContext.thlua) 在当前调用路径上记录正在核对的命题。对同一包含方向的递归访问可暂取真，反向仍须检查。交叠允许交换方向，不能借用包含假设。回调正常返回或抛错后均撤销标记。[G18](../../../test/internal/probes/18_query_context_isolation.lua) 在内层抛错后用同一上下文重新发问，两个返回假的回调都不再被跳过。

**最终关系的范围**　临时命中不能直接发布。[G11](../../../test/internal/probes/11_recursive_relation_guard.lua) 的两层环只改第二层字段，两个方向的包含都失败，独立的同形环仍等价。已完成的对象关系只限原管理器和稳定描述，跨会话出现相同编号也不能复用，见 [G13](../../../test/internal/probes/13_cross_manager_identity.lua)。[声明依赖](../recursive/01-model.md)规定哪些回路可以延后解析。[GRAPH-05](../recursive/04-state.md)核对关系生产任务失败时原请求与重试都能收到构造错误。跨编辑中断后是否复用旧任务，留给[第 10 章](boundaries.md)。更多实现细节见[现有类型运算说明](../../type-algebra.md)。
