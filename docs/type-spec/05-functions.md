# 05 函数、参数与返回值

本章讨论签名已知的函数。一个签名给出可接受的实参序列，以及可能返回的若干组值。每组值按位置排列，称为元组。元组可以有固定前缀和一个重复零次或多次的尾部。下文用 `(Integer, String*)` 表示一个整数后接零个或多个字符串，星号只用于说明。

每节分别列出目标规则与实现观测。目标规定检查器应接受哪些程序。观测来自当前检查器、回归用例和文中给出的最小输入。未定型参数的推导顺序、`function.open` 的执行和显式泛型实例化另行处理。调用泛型函数仍须写出 `@<...>`。

## 从 TypeScript 案例取舍

[对照索引](references.md) 中的两个调用签名案例分别改变必填参数、可选参数、剩余参数和返回值。这里沿用逐项改变条件的测试方法。Lua 缺参会补 `nil`，多返回值会随表达式位置展开或截断，因此要分别考察调用、函数赋值、函数体返回和调用者取值。TypeScript 允许返回值被目标 `void` 签名忽略的做法不用于解释 `Ret()`。

## 规则

### FN-01 调用、必填参数与可省略参数

**目标规则**　按位置将实参与形参配对。实参值必须符合对应形参的类型。缺少固定实参时按 `nil` 检查，因而只有接受 `Nil` 的位置才可缺省。没有变参尾部的签名拒绝多余的实参，即使运行时 Lua 函数可以丢弃它们。

形参为 `(Integer, OrNil(String))` 时，`f(1)`、`f(1, nil)` 和 `f(1, "row")` 都合法。`f()` 缺少整数，`f(1, "row", 3)` 多出一项。若顺序改成 `(OrNil(String), Integer)`，调用者应写 `f(nil, 3)`。写成 `f(3)` 会把整数传给首项，第二项仍然缺失。

**实现观测**　[TermTuple:get](../../thlua/tuple/TermTuple.thlua) 为无尾部的缺位构造 `Nil`。[AssignContext](../../thlua/stack/context/AssignContext.thlua) 逐项检查后还会检查多余项。上例的三个实参会同时触发 `parameters is not enough` 和 `type not match`。这两条消息来自一次多传参数。回归见 [固定参数](../../test/cases/regression/call_fixed_parameters.thlua) 和 [open 转发不同参数个数](../../test/cases/regression/call_open_arity.thlua)。

### FN-02 函数赋值、参数逆变、返回协变与成员方法

**目标规则**　把源函数赋给目标函数类型时，源函数必须接受目标允许的每一种调用。源函数的每一种返回结果也必须符合目标承诺。前一项称为参数逆变，后一项称为返回协变。

| 源签名 | 目标签名 | 结论与依据 |
| --- | --- | --- |
| `Fn(Number):Ret(Integer)` | `Fn(Integer):Ret(Number)` | 允许。源能接收所有整数，结果也是数值 |
| `Fn(Integer):Ret(Number)` | `Fn(Number):Ret(Integer)` | 拒绝。调用者可以传入小数，还要求得到整数 |
| `Fn(OrNil(String)):Ret(String)` | `Fn():Ret(String)` | 允许。缺省首项可按 nil 处理 |
| `Fn():Ret(String)` | `Fn(OrNil(String)):Ret(String)` | 拒绝。目标允许显式传入字符串 |

**交叠与赋值**　[回显函数](../../test/cases/conformance/functions/signature_result.thlua)被声明为接收和返回 Number。仅凭该声明，不能保证整数输入一定返回整数。反过来，两个函数签名即使互不可赋值，也可能由[同一个函数](../../test/cases/conformance/algebra/function_witness.thlua)实现。详见[函数交集审查](operations/function-intersections.md)。

方法还须检查接收者。把具有 `run=Fn(Save)` 的结构作为要求 `run=Mfn()` 的接口使用时，要验证该结构自身能传给 `run`。另一个结构即便有同名方法，若只接受 `Save` 而不能接受自身，也不满足接口。

**实现观测**　[TypedFunction:assumeIncludeFn](../../thlua/type/func/TypedFunction.thlua) 反向比较参数元组，正向比较返回分支。[TypedMemberFunction:toTypeFn](../../thlua/type/func/TypedMemberFunction.thlua) 把接收者加在首项。见 [G19](../../test/internal/probes/19_function_union_relations.lua) 对两种变型的独立验证、[函数与成员双向赋值](../../test/cases/regression/function_variance.thlua) 和 [方法接收者](../../test/cases/regression/method_receiver.thlua)。

### FN-03 返回声明、个数与元组调整

**目标规则**　`Ret(Integer, String)` 要求依次返回整数、字符串。只返回整数会缺少必填项。若尾项声明为 `OrNil(String)`，缺失该项可按 `nil` 匹配。固定签名不接受多出的非 nil 值。`Ret()` 表示空返回序列，不能靠调用者丢弃结果来使 `return 1` 通过检查。

表达式列表中，只有末尾的未加括号的调用或 `...` 能展开多个结果。其余位置只取首项，单值位置没有结果时取 `nil`。例如 `pair()` 返回 `1, "a"`，则 `return pair()` 可实现上述二元签名，`return (pair())` 只能返回整数。调用者只取一个值也不会改变被调用函数的返回声明。

**实现观测**　[返回个数回归](../../test/cases/regression/return_tuple_shape.thlua) 检查固定返回值过多、过少及可变尾部。[表达式列表回归](../../test/cases/syntax/varargs_adjustment.thlua) 检查生成 Lua 的实际取值。两种检查需要分开。对于 `const x, y = (pair())`，Lua 会给 `y` 补 nil，当前 [EXPRLIST_UNPACK](../../thlua/stack/InstStack.thlua) 还报告 `exprlist_unpack but right value not enough`。

**待决边界**　显式多返回一个 nil 与缺失一个值有不同的运行时个数。当前 `const function f():Ret(Integer) return 1, nil end` 通过检查，已有类型 `Fn():Ret(Integer, Nil)` 的函数却不能赋给 `Fn():Ret(Integer)`。[返回体检查](../../thlua/stack/context/ReturnContext.thlua) 按位置读取，越界得到 `Nil`，[签名比较](../../thlua/tuple/BaseTypeTuple.thlua) 会检查源元组是否过长。这里记录差异，暂不将任一做法规定为额外 nil 的统一规则。

### FN-04 变参和变长返回

**目标规则**　`...:Integer` 允许零个或多个整数。显式传入的每一项都必须是整数。将另一组变参整体转发时，也要检查其元素类型。任意长度的字符串序列不能交给只接收整数序列的函数。

`RetDots(Integer, String)` 的最后一个类型是重复元素，表示 `(Integer, String*)`。`return 1` 和 `return 1, "a", "b"` 都满足它。`RetDots(String)` 只有可变尾部，允许空返回，但不允许返回整数。读取不保证存在的尾项得到 `OrNil(String)`。这种读取上的可空性不应放宽对已提供元素的要求。

**实现观测**　[TupleBuilder:setRetDots](../../thlua/tuple/TupleBuilder.thlua) 把末项移到尾部，[DotsTail:getMore](../../thlua/tuple/DotsTail.thlua) 为读取结果加入 nil。直接调用 `f(...:Integer)` 时，传入 `nil` 或 `1, nil` 都会报错。当前还有两处检查不足。

- 给定 `const function f(...:Integer) end`，`const function g(...:String) f(...) end` 得到零诊断。[matchArgsToTypeDots](../../thlua/stack/context/AssignContext.thlua) 检查显式项并处理待推导的尾部，未比较这两个已知尾部的元素类型。
- `const function f():RetDots(Integer) return nil end` 得到零诊断。[TypeTupleDots:get](../../thlua/tuple/TypeTupleDots.thlua) 读取尾项时已经加入 nil，返回体检查沿用了这个读取类型。

回归见 [固定前缀与可变参数](../../test/cases/regression/call_typed_varargs.thlua) 以及 [参数包在不同位置转发](../../test/cases/regression/auto_pack_position.thlua)。

### FN-05 多个 Ret 分支与返回值关联

**目标规则**　同一签名中的多个 `Ret` 表示可选的完整返回元组。首项应能区分分支，任意两个分支的首项类型必须不相交。每个返回路径都要匹配一个完整分支，不能分别从不同分支选择每个位置的类型。

```lua
const function fetch(found:Boolean):Ret(True, Integer):Ret(False, String)
	if found then return true, 1 end
	return false, "missing"
end
const ok, payload = fetch(false)
if ok then
	const count:Integer = payload
else
	const message:String = payload
end
```

上例的 `return true, "missing"` 会把成功标志和失败消息配在一起，应被拒绝。调用者拆开同一次调用的结果后，判断 `ok` 可以确定 `payload` 的类型。这个关联不能直接套到两次独立调用所得的变量上。

**实现观测**　上述程序通过检查，错配返回值报告 `return match failed`。[MorePushContext:mergeReturn](../../thlua/stack/context/MorePushContext.thlua) 为首项的每个候选保存其余位置的条件，[拆开再转发](../../test/cases/regression/return_correlated_tuple.thlua) 验证一项和两项返回并存时的关联。

[RetTuples](../../thlua/tuple/RetTuples.thlua) 用 [typeCheckIndependent](../../thlua/type/TypeManager.thlua) 对比规范化前后的原子数量。`Ret(True, String):Ret(True, Integer)` 会报首项不独立。计数相同却不能证明不相交。令 `A = Interface {x=Integer}`、`B = Interface {y=String}`，同一对象可同时满足两者。当前 `const function f(a:A):Ret(A, String):Ret(B, Integer) return a, "ok" end` 仍得到零诊断。
