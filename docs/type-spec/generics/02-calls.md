# 泛型函数的显式实例化与方法接收者

给定 `id@<T>(value:T):Ret(T)`，写出 `id@<Integer>` 已经指定了普通签名 `Fn(Integer):Ret(Integer)`。此时还没有传入值。下面的[程序](../../../test/cases/conformance/generics/call_specialize.thlua)将得到的函数保存起来，再传入整数。

```lua
const function id@<T>(value:T):Ret(T)
	return value
end
const fn:Fn(Integer):Ret(Integer) = id@<Integer>
print(fn(7))
```

检查通过，擦除后输出 7。若省略类型实参，擦除后的调用仍可输出 7。故测试需要分别记录类型检查、编译加载和普通执行。提示空间中 `Box(Integer)` 构造类型，值空间中 `box@<Integer>(7)` 调用实例化的函数，两者可以在[同一行](../../../test/cases/conformance/generics/call_factory.thlua)出现。

## GEN-03　在哪一步判定函数调用

1. **绑定类型实参。** 普通泛型函数的用户形参须按顺序显式提供。不从值实参、预期返回类型或目标函数签名补足。存在 n 个固定形参时，固定列表须恰有 n 项，带类型变长尾的列表须至少有 n 项。前 n 项依次绑定，余项按原顺序保留。类型参数和函数普通参数分别计数。
2. **取得单个签名。** 在本实例中，形参出现的每个位置都使用同一绑定。类型变长尾在 `Ret(T, ...)` 里展开为确定的若干个结果位置。它和可接受任意多个值的 `RetDots` 有不同含义。若实例化本身不能成立，记录这个错误，不把未形成的签名当成已经检查的值调用。
3. **检查每个实际使用的实例。** 函数体须给出实例承诺的结果。无论先使用哪个实例，某个实例的通过都不能免除另一个实例的义务。一个实例的错误也不能使另一个实例的独立错误消失。允许复用已有证据，规范不指定函数体检查次数。
4. **按普通调用规则使用该实例。** 值实参要符合替换后的形参类型。函数作为回调时遵守[函数方向](../05-functions.md)。使用结果时，按[完整元组](../tuples/README.md)分别核对数量、各个位置和分支。已指定整数实例却传入字符串，与把其整数结果赋给字符串变量，应在各自的使用位置被拒绝。

### 类型参数、值参数和返回位置

| 对照 | 目标与实测 |
| --- | --- |
| [交换两个类型](../../../test/cases/hints/generic_multiple_parameters.thlua) | `swap@<A,B>(x:A, y:B):Ret(B,A)` 先后使用相反顺序的类型实参，值参数和结果位置都随之交换 |
| [少一项](../../../test/cases/conformance/generics/call_few.thlua)与[多一项](../../../test/cases/conformance/generics/call_many.thlua) | 两次都给足了值实参，类型实参数量不匹配仍报告 `template args num not match` |
| [普通表充当类型实参](../../../test/cases/conformance/generics/call_invalid_argument.thlua) | `id@<{}>(7)` 满足元数，仍在第 2 行第 7 列报告 `to type failed`。尚不能得到实例签名 |
| [类型尾部](../../../test/cases/conformance/generics/call_tail.thlua)与[只改尾项](../../../test/cases/conformance/generics/call_tail_wrong.thlua) | `extend@<Integer,String>` 返回整数和字符串。改为 `<Integer,Integer>` 后，函数体返回的第二项不匹配 |
| [类型正确但实参错误](../../../test/cases/regression/extensions/generic_argument_reject.thlua) | 绑定 Integer 后传入字符串，调用处拒绝 |
| [回调通过](../../../test/cases/conformance/generics/call_callback.thlua)与[回调结果冲突](../../../test/cases/conformance/generics/call_callback_wrong.thlua) | 参照 [withoutWaiting](../../../thlua/schedule/ScheduleManager.thlua) 的 `Fn():Ret(T)` 形参。给同一个整数回调分别指定 Integer 与 String。后者在回调声明处报告 `hint return not match when cast` |

类型形参表可含纯变长尾。例如在独立实验中，`take@<...>():Ret(...)` 的函数体返回 `5, "ok"`，以 `take@<Integer,String>()` 调用通过。显式实参列表至少需要一个表达式，[空列表](../../../test/cases/invalid/empty_generic_args.thlua)在解析阶段被拒绝。纯变长尾没有固定前缀时，当前语法没有显式写出零项的形式。本节不据此放开省略规则。对于有固定前缀的变长函数，仅提供前缀即可表示尾部零项。

### 只在返回位置出现的形参

```lua
const function fixed@<T>():Ret(T)
	return 1
end
```

[只用整数实例](../../../test/cases/conformance/generics/call_body_integer.thlua)时满足承诺。[再用字符串实例](../../../test/cases/conformance/generics/call_body_mixed.thlua)时，第 2 行的返回不成立。两次擦除后均返回整数 1。INST-03 除了分别检查两个实例，还用两种先后顺序问下面的问题。

```lua
const x0:String = fixed@<Integer>()
const x1:String = fixed@<String>()
```

整数实例的**函数体**正确，但**接收结果的赋值**失败。字符串实例的**赋值目标**和声明相符，但**函数体**不符合声明。因此两次检查都应找到函数体错误，另一个错误应跟着整数实例移动。用此方法可以区分“检查了两个实例”和“碰巧只报出同一个返回错误”。

未调用上述函数时，当前实现未报告函数体错误。按 String、Integer、String 的次序实际调用时，观察到一处返回错误。这两次补充实验只说明当前行为。本节没有规定必须在定义阶段证明所有可能的实例，也未规定未实例化的两个泛型函数何时可互相赋值。

### 省略与现有实现的差异

本轮把 `explicit type arguments required` 用作调用处缺少显式类型实参的测试消息。位置和文字供精确复核。下表列出首轮的三个[登记差异](../../../test/baselines/gaps.json)。[专项审查](07-universal.md)另覆盖六个省略输入。

| 程序 | 实测 | 应报告的位置 |
| --- | --- | --- |
| [call_omitted](../../../test/cases/conformance/generics/call_omitted.thlua) | `const n:Integer = id(7)` 零诊断 | 第 4 行第 19 列的调用 |
| [call_context_only](../../../test/cases/conformance/generics/call_context_only.thlua) | `const n:Integer = fixed()` 在定义第 1 行第 23 列报告 `type not setted` | 第 4 行第 19 列的调用 |
| [method_omitted](../../../test/cases/conformance/generics/method_omitted.thlua) | `a:echo(7)` 零诊断 | 第 5 行第 16 列的调用 |

补充实验去掉结果上下文。`print(id(7))` 仍然通过。若只写 `fixed()`，或用 `print(fixed())`，均在定义第 1 行第 23 列报告 `type not setted`。保留泛型函数别名 `const other = id` 再用 `other@<Integer>(7)` 则通过。这只验证同一声明可取别名，不能证明不同的泛型声明可以整体互换。

普通显式应用经 [InstStack:CAST_HINT](../../../thlua/stack/InstStack.thlua) 进入 [PolyFunction:noCtxCastPoly](../../../thlua/type/func/PolyFunction.thlua)，由 [TupleBuilder:argsMatch](../../../thlua/tuple/TupleBuilder.thlua) 核对数量。省略时 [SealPolyFunction:meta_call](../../../thlua/type/func/SealPolyFunction.thlua) 可进入 [FunctionBuilder](../../../thlua/stack/builder/FunctionBuilder.thlua) 给出的回调，[DeduceStack:PARAM_UNPACK](../../../thlua/stack/DeduceStack.thlua) 含直接形参为占位符时的处理。它能解释为什么要分别测试 T 出现在值形参和只出现在结果的情况。这些入口不构成自动推导的语言保证。另行将示例中 `fn` 直接初始化为 `id`，实测在赋值处报 `type not match`，不能以目标签名替代显式应用。

## GEN-04　接收者与用户参数各自绑定

```lua
const a = {tag=1}
function a:echo@<T>(x:T):Ret(Self, T)
	return self, x
end
const b = {tag="b", echo=a.echo}
```

[解析器](../../../thlua/code/ParseEnv.lua)为冒号定义在类型形参和普通形参的首位分别加入隐藏的 `Self`、`self`。[冒号调用](../../../thlua/stack/InstStack.thlua)要用实际接收者补入这两项。固定 a、b 为两个独立的普通表，让它们持有同一方法。以下对照中 `$b` 在提示中取得 b 的类型。

| 写法 | 类型实参 | 值实参 | 结果或首个失败 |
| --- | --- | --- | --- |
| `b:echo@<String>("hi")` | b 的类型、String | b、"hi" | b、"hi" |
| `a.echo@<$b,String>(b,"hi")` | b 的类型、String | b、"hi" | 同上。查找方法的表不决定显式传入的接收者 |
| `a:echo@<$a,Integer>(7)` | 自动补入 a 的类型后又传入它 | a、7 | [类型实参过多](../../../test/cases/conformance/generics/method_duplicate_self.thlua) |
| `a.echo@<Integer>(a,7)` | 只有 Integer | a、7 | [类型实参过少](../../../test/cases/conformance/generics/method_dot_short.thlua) |
| `a:echo(7)` | 缺少用户的 T | a、7 | 应拒绝，见上表 |

[普通方法](../../../test/cases/conformance/generics/method_plain.thlua)只有隐藏的接收者，冒号调用时没有用户类型形参需要填写。[两种调用写法](../../../test/cases/conformance/generics/method_binding.thlua)分别读回 b 和 a。另将第二次点调用改成 `b.echo@<$b,Integer>(a,7)`，该输入上的两个接收者类型不匹配，实测值调用处报错。这里不能推出所有同形的不同表都必须按身份拒绝。测试中使用表身份追踪选中了哪一个接收者。

[成功返回一对值](../../../test/cases/conformance/generics/method_found.thlua)参照 [binSearch](../../../thlua/code/SplitCode.thlua) 的 `Ret(False):Ret(Integer,T)`。成功时第二项为指定的 Integer，失败时只有 False。只把成功分支内的接收变量[改成 String](../../../test/cases/conformance/generics/method_payload.thlua)，第 8 行即报类型不匹配。该实验保留两个不同长度的完整分支，没有用可空元素表示缺位。

## 专用入口的边界

| 入口 | 持续验证的内容 | 单独观察到的行为 |
| --- | --- | --- |
| [Pfn](../../../test/cases/conformance/generics/call_pfn.thlua) | 用 `@?` 跳过取得泛型函数的证明，再由 `f@<Integer>("str")` 验证值实参仍须检查。本例没有证明原函数满足任意实例 | 改为 `f@<Integer>(1)` 和 `f(1)` 均通过。[TypedPolyFunction:meta_call](../../../thlua/type/func/TypedPolyFunction.thlua) 可直接使用值参数的类型元组构造实例。[原生比较](../../../thlua/type/native.thlua)也使用这种入口 |
| [function.open](../../../test/cases/conformance/generics/call_open.thlua) | 显式指定 Integer 后传入 1 通过 | 指定 String 后传 1 被拒绝。多给一个类型实参却通过。省略时在形参提示处报无法把 nil 转为类型。[OpenFunction](../../../thlua/type/func/OpenFunction.thlua) 的包装及 [OpenStack](../../../thlua/stack/OpenStack.thlua) 的绑定另有入口 |
| [类工厂](../../../test/cases/conformance/generics/call_factory.thlua) | 分别取得 `Box(Integer)` 和 `Box(String)`，按各自字段读出 7 和 b | `box@<String>(7)` 被拒绝。直接写 `box(7)` 报 `class factory must take poly args`。这里不推导不同类实例之间的名义关系 |

专用入口的额外行为与上文未使用实例、纯变长尾等补充实验，均在 debug、release 下独立核对，结果一致。它们不计入下列断言。不要据此为普通函数增加省略或多传类型实参的例外。open 的提示参数可以承载的值、类工厂与推导任务的完整契约仍须单独界定。

## 怎样复核两组性质

- **INST-03** 用[受限来源的程序](../../../test/properties/inst_calls.py)逐个调用独立的检查器。前 11 项由交换函数构成，分别核对两个顺序、固定参数数量、每个值参数、每个返回位置和三种变长前缀情况。另 4 项按上文的常量返回函数检查单独和混合实例。预期由输入位置与替换关系计算，实测比对完整诊断数组，包括行列、级别、消息及重复次数。共 **15 项**。每个样本独立缩减，保留该份程序的全部诊断。
- **INST-04** 用[固定观测脚本](../../../test/properties/inst_calls.lua)在新环境中检查真实方法源码。改变第一个接收者、第一个类型实参和首先使用的语法，共八种环境。每次按指定顺序遍历两个接收者与两种类型实参的四个组合，再换一种语法逆序重查四个组合。逐次记录返回项的类型。由提示空间另读 `Self`、`$self`、T 和普通参数的分析类型，再回读已经完成的函数实例的形参和结果元组，不为观察重新构造实例。
- 每个环境分别对照不同接收者共享同一方法、函数体绑定集合、完成的签名集合、诊断及八个结果对，共 `8 × (4 + 8) = 96` 项。报告中 `a/a/Integer/Integer` 在函数体集合中依次表示 Self、self、T、value 的类型，在签名集合中依次表示首参、首个结果、第二形参、第二个结果。集合去除重复，保留所有不同的观测。这个实验不要求某种缓存键、固定调度顺序或恰好执行四次函数体。缩减保留整段调用顺序和全部关联偏差。
- [九项自测](../../../test/properties/test_inst_calls.py)包括替换控制、额外诊断、漏读阶段、错误接收者和只在重查时发生的偏差。故障替身用于验证测试器。真实运行的两组性质在两种构建下均符合，首轮程序的三项省略差异仍按各自输入登记。

```sh
python test.py --filter GEN-03
python test.py --no-build --filter GEN-04
python test.py --no-build --properties --filter INST-03
python test.py --no-build --properties --filter INST-04
python test.py --release --spec-strict --filter GEN-04
python -m unittest discover -s test/properties -t test -p test_inst_calls.py
```

这两条规则首轮共 22 个输入，专项审查后共 44 个。每个输入各保留诊断、编译加载和擦除后运行三步。`GEN-03` 或 `GEN-04` 可能还关联其他性质，汇总时按测试 ID 去重。
