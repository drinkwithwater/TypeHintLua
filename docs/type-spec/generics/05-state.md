# 泛型实例的复用、发布和失败传播

[第 07 章](../07-generics.md)中的同一次类型计算，可以涉及多个不同对象。以 `Pair(Integer, String)` 为例，模板有自己的定义，名字可能是别名，每次请求可产生新的异步组件，最后才得到可比较的记录。要证明同一实例的使用要求没有变，应读回字段或函数签名。只看组件是不是同一个对象，无法回答这个问题。

下文的[固定实验](../../../test/properties/inst_state.py)将两类数据分开。`facts` 中逐项比对独立判据，`trace` 只记录实际观察，例如模板回调运行了几次、是否复用同一包装。[Lua 探针](../../../test/properties/inst_state.lua)直接使用检查器创建的管理器、类型和任务，检查事件时只读取它们。下面的观测在 debug 和 release 中一致。新回放同时保存 `result.trace`。重放时单独比较观察值，旧回放沿用原断言。详见[复用专项](06-reuse.md)和[多键等待与撤销](09-recovery.md)。

## INST-08　哪些变化应保留结果

### 先做稳定的替换

令 A 和 B 是两个独立定义，它们都取两个参数 X、Y。A 产生只读字段 `first=X, second=Y`，B 则产生 `first=Y, second=X`。两份独立的名字引用都叫 Pair。给首次调用的模板另取一个别名，并让第三次调用通过这个别名发起。

| 创建次序 | 调用次序，均给 Integer、String | 依次读到的 first | 将第三次调用的实参交换后 |
| --- | --- | --- | --- |
| A 后 B 或 B 后 A | A、B、A 的别名 | Integer、String、Integer | first 为 String，second 为 Integer |
| A 后 B 或 B 后 A | B、A、B 的别名 | String、Integer、String | first 为 Integer，second 为 String |

每次都同时核对两个字段。判据仅使用参数位置和各自模板体的字段安排。另查别名绑定及首次与第三次结果的双向包含。四种历史都符合。第三次取得的组件与首次不同，最终的记录对象相同。两者分别见 `sameRequest` 和 `sameResult`。

当前 [NameReference:triggerCall](../../../thlua/space/NameReference.thlua) 根据绑定的组件决定怎样转发请求。[TemplateCom:cacheCall](../../../thlua/space/TemplateCom.thlua) 先检查实参数量，每次新建 AsyncTypeCom。在任务内计算实参键，未命中时先登记这个组件再执行回调。命中时从已有组件继续解析。键只在所属模板内有意义，记录已经登记也不能证明其结果已经发布。

### 两个等价实参能否替换

先分别新建两个只读接口 X、Y，二者都有且仅有 `item=Integer`。它们的对象身份不同。对于 `Wrap(T) = Interface {value=T}`，分别读回两层字段，核对结果与直接构造的接口等价，并核对两份结果双向包含。这里既没有观察 T 的身份，也不根据调用次数或可变捕获选取结果。这个对照允许在相同结构要求下替换实参。

再换成一个能观察对象身份的回调。以下是它在提示空间中的写法，内部实验直接对所给的两个接口对象使用 Lua 的 `rawequal`。

```lua
(@let.Choose = Template(function(A, B)
	if lua.rawequal(A, B) then return Integer end
	return String
end))
```

`Choose(X, X)` 实测给出 Integer，`Choose(X, Y)` 给出 String。即使回调没有修改外部状态，等价的输入也可能在这个回调中被区分。因此要把等价实参替换定为性质，须先限制模板可观察的内容，或对这个模板单独证明它尊重等价关系。这两个输出只作观察记录。

### 改变捕获值

用一个忽略实参、返回捕获值的 Lua 回调建立模板。初值为 Integer。先等第一次结果确实发布，再改变捕获值。下一步分别使用原模板同一实参、原模板不同实参和**同一回调新建的模板**。这样可以区分模板对象与 Lua 闭包的作用。只按源码先后排列两次调用不能保证第一次计算已经完成。

| 路径 | 第一次 | 同一实参重查 | 换一个实参 | 换模板，恢复初始实参 | 重读第一次结果 |
| --- | --- | --- | --- | --- | --- |
| 捕获保持不变 | Integer | Integer | Integer | Integer | Integer |
| 发布后改为 String | Integer | Integer | String | String | Integer |

稳定对照逐项检查表中结论。改变捕获的实验只要求四个应用各自完成并能读到已发布的结果。表中第二行的具体类型都是实测。在两组中，完成同一实参重查时回调共运行一次，最后累计三次。当前观测不能推出语言承诺冻结闭包、追踪捕获变化或每次重新执行。涉及这些选择时，单凭模板和实参相同不足以证明复用正确。

### 同一延迟实参怎样进入模板与泛型函数

设 D 是未发布的组件，即将给出 Integer。先安排 D 的生产任务，再将 D 分别交给恒等模板和声明为 `Pfn` 的泛型函数构造器。函数体生成 `Fn(T):Ret(T)`。通过 [PolyFunction:noCtxCastPoly](../../../thlua/type/func/PolyFunction.thlua) 显式提供类型实参。这里不经过值实参推导。

| 观察点 | 模板 | 已声明的泛型函数 |
| --- | --- | --- |
| D 的生产任务即将发布 | 已进入回调，收到 D，返回 D 后等待其成员集合 | 当前请求等待 D 的最终类型，尚未运行函数构造器 |
| D 发布 Integer | 得到 Integer | 形参与返回均为 Integer |
| 直接给 Integer，再给 D | 两次结果都为 Integer。当前保留两项登记 | 两次均得整数签名，实测复用原函数对象 |
| 另给 String | 本例没有该步 | 形参与返回均为 String |

[TupleBuilder](../../../thlua/tuple/TupleBuilder.thlua) 的 `calcNowaitPolyArgHash` 用实参组件的有序局部编号。转换名字引用时，[spaceToMustType](../../../thlua/space/SpaceManager.thlua) 仍可能等待名字绑定，不能由方法名推断绝无等待。[TypedPolyFunction:makeFn](../../../thlua/type/func/TypedPolyFunction.thlua) 使用 `calcPolyArgHash`，取键前先解析实参。[SealPolyFunction](../../../thlua/type/func/SealPolyFunction.thlua) 也使用后一入口，本组仅实测 TypedPolyFunction。构造时机和键的形式是实现观察。分开核对实参就绪前不能提前取得答案、就绪后的字段与完整单项签名，才能判断本例的语义。

### 环境隔离和输入限制

正式对照在两个独立环境中用相同模板代码和各自的 Integer 作实参。第一个环境捕获 Integer，第二个捕获 String。两次结果都属于本地管理器，`arg` 均为 Integer，`localType` 分别为 Integer 和 String。实参局部编号恰好相同，不能由此共用管理器中的对象或任务。

**额外的内部越界实验。** 在两个管理器中分别新建 `{item=String}` 和 `{item=Integer}` 的同号接口。第二个管理器先对本地接口执行恒等模板并等待发布，再手动把第一个管理器的接口塞进第二个管理器的 TupleBuilder。当前实现接受了这个调用，并取回本地整数接口，回调累计只运行一次。实验先核对编号相同且所属管理器不同。它揭示直接调用内部 API 时混用参数的风险。没有证据表明普通源程序能提供这样的实参。这个输入不属于正式实例域，不计入差异，也不通过回放入口执行。

## INST-09　谁在等失败的实例

[第 06 章的等待判据](../recursive/07-recovery.md)同样适用于实例化。一次禁等调用可以因缺少必要依赖而失败，退出后恢复原有禁等范围。已经开始等待的请求需要得到结果、受控错误或明确的撤销。只报告某个生产任务失败，不能代表每个请求都已结束。此处没有主动取消，也不假定调度器提供逐请求撤销通知。因此受控失败样本要求各个依赖者收到对应的构造错误。

### 固定进入顺序

1. 模板 F 收到 Integer 时先等延迟类型 D，其他实参则直接返回。首先让 `F(String)` 发布，作为稳定对照。
2. 对 `F(Integer)` 分别直接发起和经别名发起请求。先在禁止等待的范围读取尚未就绪的组件，核对本次调用被拒绝、禁等范围恢复、未留下该调用者的等待。
3. 在 D 的任务内、发布前检查两名请求者各自等待本次调用返回的组件。首个组件等 D 的最终类型，同时到达的同键组件等首个组件的成员集合。核对任务指针、事件等待列表和未发布条件。若未形成这条链，探针不能声称已测同键等待。
4. 让 D 给出 Integer。仅改变 F 随后的动作。正常样本直接返回，另三种样本分别抛出受控 Lua 错误、返回普通空表、立即返回 `F(Integer)` 自身。最后一例没有可先交付的外层结构，见[递归实例](04-recursion.md)。
5. 推进调度，分别重读首个组件、直接重新调用、经别名重新调用。另建一个模板，让它依赖首个组件。再检查先前已发布的 `F(String)`、首次使用的 `F(Number)`、独立恒等模板以及新环境中的恒等模板。

调度利用[当前提示任务的出队次序](../../../thlua/schedule/ScheduleManager.thlua)安排观察点，每个重试都有独立的任务。首次尝试和重试都不靠休眠。每次排空调度至多处理八轮相同类别的预期异常。Integer 这一路的模板回调也限八次。超限、未进入实验、缺少观察字段和非预期异常都按实验错误处理。

### 观察到的终态

[统一调度后](../README.md#统一调度后的性质基准)，四种样本均符合预期。抛错、非法结果和同键环分别沿等待关系返回对应错误。首个请求、同键并发请求、重读、重试和共享结果的新模板均已结束，事件两端登记一致。下表与随后的路径分析保留迁移前的观察。

每个请求单独记录是否启动、返回或抛错。收到结果后还必须退出等待且协程结束。若没有结果，就沿仍未唤醒的事件追踪生产任务。`dead@k` 表示沿 k 条边到达本次失败的那个已退出任务。若到达另一个已退出任务，使用 `other@k`。等待形成回路、任务已退出但没有答案、任务仍未结束也各自有独立记录。

| F 等到 D 后的动作 | 首次生产结果 | 首个请求与重读首个组件 | 同键并发、直接与别名重试、共享结果的新模板 | 事件端多余登记 |
| --- | --- | --- | --- | ---: |
| 返回 Integer | 已发布 | Integer | Integer | 0 |
| 抛出 Lua 错误 | `deliberate template failure` | `dead@1` | `dead@2` | 0 |
| 返回普通空表 | `to type failed` | `dead@1` | `dead@2` | 0 |
| 立即返回同键请求 | `recursive build type` | `dead@2` | `dead@3` | 1 |

前两种错误中，首个组件的任务已经退出。经新组件读取时，多等了一层。构造环中，首个组件还在等待回调返回的内层组件，内层任务已退出。首个组件的成员事件还登记着这个内层任务。旧版先登记再查环，能解释为何出现单侧登记。现在的[事件等待实现](../../../thlua/schedule/ScheduleEvent.thlua)先查环。前两种错误没有这种登记，等待仍然没有结束。

所有失败样本均未错误发布成员集合或最终结果。原稳定键、独立新键和独立模板仍能给出对应类型，新环境也能单独求值。这些事实不能证明失败条目已经恢复。主动在同一个管理器中捕获异常后继续调度，不能推断实际编辑器会挂起。[INST-16](09-recovery.md)已在等待建立之后单独观察撤销。跨编辑环境失效仍需另验。

## 计数和复核

- INST-08 共 9 个样本。四种调用历史各 6 项，同形接口 4 项，稳定和变化捕获分别 5 项和 4 项，延迟实参 8 项，独立管理器 5 项，共 50 项通过。
- INST-09 共 4 个样本，每个 11 项，现已全部通过。迁移前三个失败样本的 `initial`、`retry`、`shared` 均有差异。构造环另有一项 `links`，共 44 项中 10 项不符，按一个性质组登记。`publication` 分别核对五份组件的成员事件、最终事件及非等待读取结果。
- 成组缩减保留单个样本的全部请求、对照和阶段，不能通过删掉重试来保留首次失败。迁移前的 release 以预算 64 实际尝试 4 个候选，得到三个子例。在独立 debug 进程回放各 11 项，分别重现 3、3、4 个不符阶段。[八项自测](../../../test/properties/test_inst_state.py)另注入别名串用、提前发布、缺少终态和不完整轨迹等故障。

```sh
python test.py --properties --filter INST-08
python test.py --no-build --properties --filter INST-09 --spec-strict
python test.py --release --properties --filter INST-09 --shrink --shrink-budget 64
python -m unittest discover -s test/properties -t test -p test_inst_state.py
```

从仓库根运行下列命令可另查实际轨迹，不会改动规范判据。第二条只运行上面的内部越界实验。默认使用现有 debug 构建。

```sh
python -c "import sys, json; sys.path.insert(0, 'test'); from properties import inst_state as s; print(json.dumps({k:s.inspect(v) for k,v in s.fixed().items()}, indent=2))"
python -c "import sys; sys.path.insert(0, 'test'); from properties import inst_state as s; print(s.observe_foreign())"
```
