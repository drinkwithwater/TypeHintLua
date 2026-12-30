# 第 06 至 10 章与基础运算的衔接

[第 06 章](../06-recursive.md)已规定有限声明图的合法条件、循环表见证和稳定结构的比较依据。[就绪协议](09-resolution.md)区分未完成的输入、查询路径上的临时假设与可复用的最终关系。以下记录哪些结论可复用，哪些仍需在后续章节中确定。

| 章节 | 需要先确定什么 | 当前依据 | 对普通递归的影响 |
| --- | --- | --- | --- |
| 06 递归与未就绪类型 | 未就绪和等待失败不能推出关系为假，临时命中不进入最终缓存 | [状态转换](09-resolution.md)和[异常重试](../recursive/04-state.md) | 接受有结构约束的回路。失败后的等待仍有差异 |
| 07 泛型与显式实例化 | 区分模板、调用、实参顺序和替换环境 | [第 07 章](../07-generics.md)与[实例图](../generics/04-recursion.md) | 稳定有限图沿用第 06 章义务，持续增长另议 |
| 08 控制流收窄 | 区分同一次调用的返回关联、已保存的值和后来重读的字段 | 已有规则足够，副作用后的事实传播留至该章 | 不阻塞稳定描述的结构比较 |
| 09 自动推导 | 区分待推导、已有签名和函数体检查完成 | 需先修订基础规范，已补[依赖与重试](09-resolution.md)。推导顺序留至该章 | 涉及未定型参数的递归推导需另行处理 |
| 10 类型计算环境 | 名称要在所属环境解析，局部编号不能跨管理器比较 | 已有规则足够，跨编辑复用留至该章 | 不阻塞同一环境内的递归关系 |

下文的回归输入以[正式清单](../../../test/cases/manifest.json)和[探针登记](../../../test/internal/cases.json)为准。另标为“临时对照”的输入在本次 debug 和 release 构建中各自独立检查并擦除执行，未计入正式覆盖。

## 06　递归比较和循环等待

**支持与反例**　[G11](../../../test/internal/probes/11_recursive_relation_guard.lua) 从不同对象开始，两个同形链表环能双向包含。仅把两层环第二层的 Integer 换成 String，两向包含都失败。由于 `next` 允许缺失，根节点仍可只含一个整数。深层冲突能推翻包含，不能据此推翻根节点的交叠。语言层[可空的递归记录](../../../test/cases/regression/extensions/recursive_struct.thlua)通过，[直接展开自身的联合](../../../test/cases/regression/extensions/recursive_union_reject.thlua)报 `recursive build type`。

**必须保留**　[QueryContext](../../../thlua/type/QueryContext.thlua) 的假设带有操作、对象对、方向和当前路径。[G18](../../../test/internal/probes/18_query_context_isolation.lua)验证反向包含不能借用正向假设，异常后的独立查询也不能借用。与此不同，[G10](../../../test/internal/probes/10_union_can_wait.lua) 的重试发生在依赖已经发布之后。[等待链检查](../../../thlua/schedule/ScheduleManager.thlua)发现自身依赖时不会给出子类型结论。

**已确定**　允许满足所有字段要求的有限循环表。每条声明回路都必须经过可延后的位置，直接递归联合应拒绝。[GRAPH-02 和 GRAPH-06](../recursive/README.md)补测一环与二环相互比较。[GRAPH-05](../recursive/04-state.md)与 [GRAPH-10](../recursive/07-recovery.md)实测构造环异常后，同一管理器内的重试与间接共享该依赖的对象对均收到构造错误。新管理器能独立重建。跨编辑中断和失败实例的原地重建尚待验证。

## 07　模板构造和泛型调用

**支持与反例**　[泛型恒等函数](../../../test/cases/hints/generic_identity.thlua) 显式重复传 Integer，换用 String 后结果也随之改变。[绑定 Integer 后传字符串](../../../test/cases/regression/extensions/generic_argument_reject.thlua)报类型不匹配。[交换模板实参](../../../test/cases/hints/template_pair.thlua)会交换记录字段类型，[交换泛型实参](../../../test/cases/hints/generic_multiple_parameters.thlua)影响调用和返回位置。调用继续显式填写 `@<...>`。

**[GEN-02 的对照程序](../../../test/cases/conformance/generics/binding_distinct.thlua)**　以下两个模板的形参都叫 T，实参也相同。再次使用 A 可以初始化 b，换成 B 后第 5 行报告类型不匹配。擦除后 a、b、c 仍为同一张表。

```lua
(@let.A = Template(function(T) return Struct {value=T} end))
(@let.B = Template(function(T) return Struct {value=String} end))
const a:A(Integer) = {value=1}
const b:A(Integer) = a
const c:B(Integer) = b
print(a == b, b == c)
```

**复用条件**　[TemplateCom](../../../thlua/space/TemplateCom.thlua) 按模板保存异步结果，[SealPolyFunction](../../../thlua/type/func/SealPolyFunction.thlua) 按函数保存实例。[TupleBuilder](../../../thlua/tuple/TupleBuilder.thlua) 按位置组合局部编号，前者可取未解析实参，后者使用解析后的类型。区分模板所属环境、实参顺序及解析阶段。两次结果满足相同字段要求不能证明返回了同一对象。

**复用边界**　[捕获实验](../generics/05-state.md)中，第一次发布后将捕获从 Integer 改为 String，同键重查仍读到 Integer，换实参或新建模板则得到 String。这项观测不规定跨版本失效。[递归实例](../generics/04-recursion.md)只在已证明有限、稳定的图内复用原判据。 [第 07 章专项审查](../generics/review.md)给出了捕获读取点、实例检查时机、非根回边与失败传播的分项证据。

[第 06 章专项审查](../recursive/review.md)给出显式实例可沿用的前提。实例化后要按实际参数和结果重新核对有向义务，按全部可写路径核对权限，按实际依赖处理等待和失败。稳定的有限实例可对照这些要求。参数不断增长、捕获值变化或依赖身份改变的实例需要另证。

## 08　分支事实属于哪一次取值

**支持与反例**　[FN-05 的同次返回](../../../test/cases/conformance/functions/correlation.thlua)及 [CTX-02](../../../test/properties/contexts.py) 允许用标志判断同次调用的第二项。临时对照保留该例的 `lookup`，改用 `const ok = lookup(true)` 与 `const _, result = lookup(false)`。在 `if ok then` 中把 result 赋给 Integer 会报错，擦除后打印的是 `missing`。第一次调用的事实不能证明第二次的载荷类型。 [泛型交接实验](../generics/review.md)复查相同显式实例的两次调用。

**别名对照**　下例只对保存的数值做一次判断。删除字段后，copy 仍可赋给 Integer，current 的初始化收到类型不匹配，擦除后输出 1 和 `nil`。

```lua
const a:Struct {x=OrNil(Integer)} = {x=1}
const b:Interface {x=OrNil(Integer)} = a
const old = b.x
if old then
	a.x = nil
	const copy:Integer = old
	const current:Integer = b.x
	print(copy, type(current))
end
```

**复用条件与待决**　[MorePushContext](../../../thlua/stack/context/MorePushContext.thlua) 按返回分支保存其他位置的变量事实，[Branch:mutSet](../../../thlua/stack/Branch.thlua) 为重绑后的局部值记录新变量。若改成直接守卫 `if b.x then`，当前即使删掉 `a.x = nil`，重新读取 `b.x` 仍不能赋给 Integer。因此上例不足以证明实现能精确追踪别名失效。[闭包读上值](../../../test/cases/regression/extensions/upvalue_narrowing.thlua)也只覆盖没有中途改写的情况。是否允许重复取字段沿用守卫结果，取决于能否排除中途写入，影响别名、闭包和循环。

## 09　待推导、已知签名与检查完成

**支持与反例**　[G10](../../../test/internal/probes/10_union_can_wait.lua) 的 Auto 占位在安排推导之后仍读不到结果，显式解析后可反复读到 String。[经 open 传递回调约束](../../../test/cases/regression/auto_through_open.thlua)时，整数调用通过，字符串调用报错。[未使用形参](../../../test/cases/regression/auto_unused_parameter.thlua)即使收到 42，仍有两条推导失败诊断。另见[同一个 open 函数](../../../test/cases/hints/open_function.thlua)依次接收不同种类的值，第一次的结果不能直接替代后两次。

**复用条件**　[AssignContext](../../../thlua/stack/context/AssignContext.thlua) 遇到未定型项时可安排推导。[OpenFunction](../../../thlua/type/func/OpenFunction.thlua) 为调用建立新的栈。[SealFunction](../../../thlua/type/func/SealFunction.thlua) 在参数和返回已知时可先发布签名，`getFnAwait` 能取得签名并不保证 `waitSeal` 已完成。使用已知调用契约和重用整个函数体的检查结论所需的条件不同。

**留至该章**　同一占位若先后受不同调用约束，交换处理顺序会不会改变推导结果，需要单独裁定。当前 G10 不观察同一函数在封闭前后的两次签名和诊断。不能据此承诺提前读取签名已足以复用后续诊断。

## 10　提示环境、模块与检查会话

**支持与反例**　[嵌套作用域](../../../test/cases/hints/nested_scope.thlua)能读取外层别名，[未绑定名称](../../../test/cases/regression/extensions/unknown_hint_name.thlua)报错。临时对照在两个 `namespace()` 中分别设 `first.T = Integer` 与 `second.T = String`，各自初始化 1 和 `"x"` 通过。将后者赋给 `first.T` 报错，擦除后仍是字符串。由 [LetSpace](../../../thlua/space/LetSpace.thlua) 定位 [NameReference](../../../thlua/space/NameReference.thlua)，再取得组件和最终类型，名称拼写相同不能替代这几步。

**分阶段观察**　[导入类型](../../../test/cases/projects/import_types/main.thlua)分别用模块路径和 `$types` 访问提示空间。[重复 require](../../../test/cases/projects/simple_require/main.thlua)的运行结果是同一张表，[模块初始化成环](../../../test/cases/projects/cyclic_require/b.thlua)则报告递归加载。[CodeRuntime](../../../thlua/runtime/CodeRuntime.thlua) 在模块加载期间区分文件记录、返回项和栈。[提示擦除](../../../test/cases/hints/space_erasure.thlua)在检查时产生信息诊断，运行只输出 `ok`。

**留至该章**　[G13](../../../test/internal/probes/13_cross_manager_identity.lua) 中两个管理器的 Integer 编号相同，混用仍被拒绝。若模块路径相同而导出的字段从 Integer 改成 String，哪些依赖旧字段的查询必须重算，需结合模块版本、导入环境及依赖规则决定。单个会话中重复加载成功没有验证跨编辑复用。
