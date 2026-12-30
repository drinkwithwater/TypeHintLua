# 任务、等待和取消

检查时有两种需要暂停的工作。一次编辑可能需要等待整轮检查，类型计算可能只需要等待某个成员集合。两者都使用 Lua 的有栈协程，恢复顺序分别由宿主队列和类型调度器决定。

## 从宿主进入 Lua

| 边界 | 做什么 | 在哪里等待 |
| --- | --- | --- |
| [CLI](../rust/check.lua) | 调用 `startCheck`，登记一次成功和失败回调，交回结果表 | Rust 排空回调队列后读取 `done` 和诊断 |
| [LSP](../thlua/server/ApiProvider.thlua) | `rerun` 启动业务任务，执行至首个挂起点，消息处理函数即可返回 | 业务任务在 `runtime:startCheck(uri):pwait()` 暂停。恢复后核对 `_busyRuntime`，仅当前检查可替换查询环境、发布诊断 |
| [PlayGround](../thlua/server/PlayGround.thlua) | 同步循环处理待执行的 tick，嵌套的 `send` 只置位 | 返回前检查结果必须就绪。遇到仍在等待的外部操作时先取消，再向调用方报错 |
| [类型计算](../thlua/schedule/ScheduleManager.thlua) | `startSchedule` 安排首轮工作，`lateSchedule` 在后续查询时同步推进 | 类型阶段用 `ScheduleEvent:wait()`。活跃检查也可等待外部 Future |

[宿主](../rust/host.rs) 的 `luv.new_async` 会合并相同句柄尚未处理的多次 `send()`。每个 VM 的 Future 队列保存实际通知，句柄只负责唤醒。分发前取走当前批次，回调中新增的工作留给下一批。即使结果早已完成，`callback` 也走队列。单个回调报错会记录错误，其余回调继续执行。业务入口不需要在回调中嵌套运行事件循环。

## 谁能挂起

[ManagedCoroutine](../thlua/schedule/ManagedCoroutine.thlua) 封装一条 Lua 协程。只有 `step()` 执行 `coroutine.resume`，并仅在执行期间登记当前线程对应的受管协程。`suspend(true)` 表示让位后仍可运行，`suspend(false)` 表示等待唤醒。直接调用 `coroutine.yield()` 缺少恢复协议，任务按失败处理。

[TypeTask](../thlua/schedule/TypeTask.thlua) 是 `HintTask` 和 `SealTask` 的基类。每个类型任务持有一个 `ManagedCoroutine`。在类型计算中，`ManagedCoroutine.current()` 返回正在执行的受管协程，`ScheduleManager:getTask()` 返回该协程所属的类型任务。

[Future](../thlua/utils/Future.thlua) 保存一次结果。`Future.new@<T>(fn)` 创建一个 `ManagedCoroutine` 并立即执行，`Future.new@<T>(nil)` 不创建协程，由生产者显式 `resolve` 或 `reject`。结果状态独立于载荷，成功值可以是 `nil` 或 `false`。后续完成请求不会改写终态。

- `wait()` 返回成功值，失败时在原等待点抛出原因。`pwait()` 返回 `true, value` 或 `false, reason`。
- 读已完成的结果不挂起。等待待定结果之前检查受管任务身份、当前上下文能否让位，以及任务能否等待这个对象。主线程、普通 Lua 协程和 Rust 回调可登记 `callback`。
- 普通任务收到通知后排回宿主队列。类型任务交回所属检查的 Hint 或 Seal 队列。当前检查的任务不能等待自己的主结果，`withoutWaiting@<T>` 中不能挂起。类型事件还要求等待者属于同一管理器，并在建立双向登记前检查角色限制与环路。
- `ScheduleManager` 先执行后进先出的 Hint，再推进 Seal 栈顶。Seal 在安排其他任务时可让位并保留原栈位。没有可运行工作但仍在等待外部 Future 时，检查暂停发送 tick，收到通知后再启动。
- 主检查只需完成当前工作。预构建完成的 `SealFunction` 可以等待显式启动后续阶段。同步查询能继续执行这些任务，但不能留下待定的外部 Future 等待。

## 顺序编写分阶段构造

[TypeManager](../thlua/type/TypeManager.thlua) 的 `deferType(node, build)` 创建组件并安排一次 Hint 任务。已有占位组件可以直接调用 `define(node, build)`。构造函数收到自己的组件，递归模板可在调用模板体前把它放入缓存。返回另一个组件时，先转发其成员，再等待它的最终类型。

下面用简化的 Lua 代码展示[返回元组](../thlua/tuple/RetTuples.thlua)的顺序。归并或校验需要等待时，局部变量和嵌套调用都留在同一条协程栈上。

```lua
first:define(node, function(out)
    local candidate = out:mergeMembersAwait(members)
    if not manager:typeCheckIndependent(inputs, candidate) then
        error(node:toExc("return tuples' first type must be independent"))
    end
    return candidate
end)
```

- [AsyncTypeCom](../thlua/space/AsyncTypeCom.thlua) 在归并前发布冻结的成员集合。`getSetAwait()` 允许递归读者先枚举成员。`getTypeAwait()` 等待构造函数成功返回，旧入口 `checkAtomUnion()` 保留相同行为。仅消费成员的 `buildUnion` 不会等待所有上游的最终校验。
- [TypedObject](../thlua/type/object/TypedObject.thlua) 用 `publishKeysAwait` 先交付键类型，允许自身的 `__Next` 通过 `KeyOf` 引用它。字段、元方法和关系比较需要对象描述，等到 `lateInit` 发布描述才能读取。描述发布后再检查 `__Next` 与键的关系。
- [SealFunction](../thlua/type/func/SealFunction.thlua) 的 `setBuilder` 登记一个构造函数。它在 `beginBodyAwait` 发布已知签名并等待函数体启动。`getFnAwait` 可直接读取完整签名，签名不全时会请求执行函数体并等待推导。`sealAwait` 只等完成，启动由 `startLateBuild` 负责。

## 禁止挂起的范围

类型阶段的直接等待点用 `Await` 标出，例如 `getComAwait`、`getSetAwait` 和 `getFnAwait`。普通方法可能间接调用它们。要求调用链同步完成时，使用 `ManagedCoroutine.withoutYield@<T>(fn)`，类型调度器的 `withoutWaiting@<T>` 委托给它。约束跟随当前 Lua 线程，嵌套退出或抛错后恢复先前状态。另一个线程独立执行。

已完成的事件和 Future 可以读取。待定事件在关联读者之前检查，待定 Future 在增加外部等待计数和登记读者之前检查。`suspend(true)` 和 `suspend(false)` 在切出前再次检查。Seal 任务在此范围内仍能安排工作，调度器会推迟自动让位。

## 失败交给谁

`TypeTask` 登记其生产的[阶段事件](../thlua/schedule/ScheduleEvent.thlua)。生产任务异常退出时，`ManagedCoroutine` 保留原始原因和栈，调度器将同一份失败记录写到所有未发布阶段，拆除等待双方的登记，优先恢复已有读者。晚到的读者立即收到原错。读者可以 `pcall` 捕获并产生有效结果，只有异常继续退出任务时才影响该任务的下游。

| 情形 | 结果 |
| --- | --- |
| 成员已发布，归并或返回前的校验失败 | `getSetAwait()` 仍返回集合，`getTypeAwait()` 抛出该次失败 |
| 结果发布后通知代码失败 | 成员和最终结果仍可读，通知自身的错误单独交给检查边界 |
| EasyMap 先读后写 | 写者确认键后接管原事件并检查依赖，写入失败也会通知先来的读者 |
| 同一错误到达多个任务 | 共用失败记录，每轮检查按记录身份单独去重。两轮检查共用一个失败的 Future 时各自报告一次。独立生产者即使报错文字相同也分别处理 |
| 错误到达检查边界 | Seal 保留源节点及关联节点。Hint 将首个错误交给主检查或同步查询边界 |

检查产生类型诊断时，主 Future 仍可成功结束。CLI 根据诊断级别确定退出码。取消使用独立的 [Cancelled](../thlua/schedule/Cancelled.thlua) 对象，避免经过类型错误包装和诊断路径。

## 取消顺序

1. LSP 先解除旧运行时的发布权限。`cancelSchedule()` 和取消主 Future 使用同一入口，标记取消并关闭 tick。
2. 清空可运行队列和失败投递队列，遍历本轮已登记的任务。事件的唤醒过程可能在第一个读者入队后让位，遍历任务表也能找到尚未入队的读者。
3. 未启动的协程直接关闭。已挂起的任务解除等待，在原暂停点抛出同一取消对象。已终止任务不再执行。在执行中请求取消时，管理器在本次恢复返回后完成收尾。
4. 清理只能同步进行。再次等待待定结果或重新安排本轮任务会立即失败。吞掉异常不能恢复正常调度，清理报错也不阻止其他任务收尾。外部共享 Future 本身仍归其生产者所有。
5. 最后才结束主 Future。观察者的 `pwait()` 收到 `false, Cancelled`，被取消任务自身则在挂起点抛错。Rust 在回复 `shutdown` 前调用 `onShutdown` 完成取消并投递 Future 通知。

协作式取消无法打断一直不返回也不让位的 Lua 代码。类型依赖查环依靠 ScheduleEvent 的生产者关系，普通外部 Future 没有完整的依赖图，生产者需要保证完成或提供取消路径。

## 验证入口

[Future 集成测试](../test/integration/fixtures/future.lua) 检查挂起资格、结果与回调、取消竞争及分阶段发布。[重检测试](../test/integration/fixtures/recheck.lua) 覆盖连续编辑、上次成功环境和已经排队的旧通知。[SPACE-18](../test/properties/space_schedule.lua) 覆盖唤醒中途取消、诊断与先读后写。共享失败和重试另见 [GRAPH-10](../test/properties/graph_recovery.lua)、[INST-16](../test/properties/inst_recovery.lua) 和 [SPACE-11](../test/properties/space_eval.lua)。

```sh
python test.py --filter integration.
python test.py --no-build --filter G10
python test.py --no-build --properties --spec-strict --filter GRAPH-10
python test.py --no-build --properties --spec-strict --filter INST-16
python test.py --no-build --properties --spec-strict --filter SPACE-11
python test.py --no-build --properties --spec-strict --filter SPACE-18
```

现行实现仅支持 Rust 宿主。Stage 0（`bootstrap/003`）和 Dev 均通过 `startCheck` 取得 Future。[顺序构造测试](../test/integration/fixtures/stackful.lua)在 Dev 验证禁挂起、分阶段读取、错误转发和签名提前可用。003 尚无这组入口。[内部探针](../test/internal/support.lua)和[自举观测](../bootstrap/scripts/observe.lua)仍保留 `promiseMain` 入口供历史版本复验。两代行为的差异见[兼容性记录](bootstrap/04-compatibility.md#已审查的版本差异)。
