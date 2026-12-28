# 05 函数、参数与返回值

本章讨论签名已知的函数。一个签名给出可接受的实参序列，以及可能返回的若干组值。每组值按位置排列，称为元组。元组可以有固定前缀和一个重复零次或多次的尾部。下文用 `(Integer, String*)` 表示一个整数后接零个或多个字符串，星号只用于说明。序列成员、长度、联合与交集的精确定义见[元组运算规范](tuples/README.md)。参数、接收者或返回位置含有递归引用时，见[第 06 章的方向和分支对照](recursive/03-composition.md)。

每节分别列出目标规则与实现观测。目标规定检查器应接受哪些程序。观测来自当前检查器、回归用例和文中给出的最小输入。未定型参数的推导顺序、`function.open` 的执行和显式泛型实例化另行处理。调用泛型函数仍须写出 `@<...>`。

## 从 TypeScript 案例取舍

[对照索引](references.md) 中的两个调用签名案例分别改变必填参数、可选参数、剩余参数和返回值。这里沿用逐项改变条件的测试方法。Lua 缺参会补 `nil`，多返回值会随表达式位置展开或截断，因此要分别考察调用、函数赋值、函数体返回和调用者取值。TypeScript 允许返回值被目标 `void` 签名忽略的做法不用于解释 `Ret()`。

## 规则

### FN-01 调用、必填参数与可省略参数

**目标规则**　按位置将实参与形参配对。实参值必须符合对应形参的类型。缺少固定实参时按 `nil` 检查，因而只有接受 `Nil` 的位置才可缺省。没有变参尾部的签名拒绝多余的实参，即使运行时 Lua 函数可以丢弃它们。

形参为 `(Integer, OrNil(String))` 时，`f(1)`、`f(1, nil)` 和 `f(1, "row")` 都合法。`f()` 缺少整数，`f(1, "row", 3)` 多出一项。若顺序改成 `(OrNil(String), Integer)`，调用者应写 `f(nil, 3)`。写成 `f(3)` 会把整数传给首项，第二项仍然缺失。

实参列表先按 FN-03 调整，再与形参匹配。若 `pair()` 返回 `1, "tea"`，[三个调用](../../test/cases/conformance/functions/adjust_arguments.thlua)中的 `f(pair())` 传两项，`f((pair()))` 只传首项，`f(pair(), "water")` 使用新的第二项。允许省略可空尾部形参的规则只在接收实参时生效。

**实现观测**　[TermTuple:get](../../thlua/tuple/TermTuple.thlua) 为无尾部的缺位构造 `Nil`。[AssignContext](../../thlua/stack/context/AssignContext.thlua) 逐项检查后还会检查多余项。调用 `f(1, "row", 3)`会同时触发 `parameters is not enough` 和 `type not match`。这两条消息来自一次多传参数。回归见 [固定参数](../../test/cases/regression/call_fixed_parameters.thlua) 和 [open 转发不同参数个数](../../test/cases/regression/call_open_arity.thlua)。

### FN-02 函数赋值、参数逆变、返回协变与成员方法

**目标规则**　把源函数赋给目标函数类型时，源函数必须接受目标允许的每一种调用。源函数的每一种返回结果也必须符合目标承诺。前一项称为参数逆变，后一项称为返回协变。

| 源签名 | 目标签名 | 结论与依据 |
| --- | --- | --- |
| `Fn(Number):Ret(Integer)` | `Fn(Integer):Ret(Number)` | 允许。源能接收所有整数，结果也是数值 |
| `Fn(Integer):Ret(Number)` | `Fn(Number):Ret(Integer)` | 拒绝。调用者可以传入小数，还要求得到整数 |
| `Fn(OrNil(String)):Ret(String)` | `Fn():Ret(String)` | 允许。缺省首项可按 nil 处理 |
| `Fn():Ret(String)` | `Fn(OrNil(String)):Ret(String)` | 拒绝。目标允许显式传入字符串 |
| `Fn():Ret(Integer)` | `Fn():Ret(Integer, OrNil(String))` | 拒绝。调用者要求每次都返回两项 |
| `Fn():Ret(Integer, Nil)` | `Fn():Ret(Integer)` | 拒绝。调用者只允许返回一项 |
| `Fn():Ret(Boolean)` | `Fn():Ret(True):Ret(False)` | 允许。两个分支共同覆盖全部布尔结果，反向也成立 |

**交叠与赋值**　[回显函数](../../test/cases/conformance/functions/signature_result.thlua)被声明为接收和返回 Number。仅凭该声明，不能保证整数输入一定返回整数。反过来，两个函数签名即使互不可赋值，也可能由[同一个函数](../../test/cases/conformance/algebra/function_witness.thlua)实现。详见[函数交集审查](operations/function-intersections.md)。

方法还须检查接收者。把具有 `run=Fn(Save)` 的结构作为要求 `run=Mfn()` 的接口使用时，要验证该结构自身能传给 `run`。另一个结构即便有同名方法，若只接受 `Save` 而不能接受自身，也不满足接口。

**实现观测**　[TypedFunction:assumeIncludeFn](../../thlua/type/func/TypedFunction.thlua) 反向比较参数元组，正向比较返回分支。[TypedMemberFunction:toTypeFn](../../thlua/type/func/TypedMemberFunction.thlua) 把接收者加在首项。见 [G19](../../test/internal/probes/19_function_union_relations.lua) 对两种变型的独立验证、[函数与成员双向赋值](../../test/cases/regression/function_variance.thlua) 和 [方法接收者](../../test/cases/regression/method_receiver.thlua)。

签名比较会[拒绝多出的 nil](../../test/cases/conformance/functions/signature_extra_nil.thlua)，却[接受缺失的可空尾项](../../test/cases/conformance/functions/signature_missing_nil.thlua)。[BaseTypeTuple:assumeIncludeTuple](../../thlua/tuple/BaseTypeTuple.thlua) 对短元组逐项检查剩余位置是否可空，未区分参数与返回的数量要求。[布尔拆分](../../test/cases/conformance/functions/signature_split_boolean.thlua)被拒绝，[反向合并](../../test/cases/conformance/functions/signature_join_boolean.thlua)通过。前一项暴露 FN-05 所述的联合覆盖问题。

[零项赋给单 nil](../../test/cases/conformance/functions/signature_empty_as_nil.thlua)也被误接纳，[单 nil 赋给零项](../../test/cases/conformance/functions/signature_nil_as_empty.thlua)则正确拒绝。

### FN-03 返回声明、个数与元组调整

**目标规则**　每次正常返回都必须满足声明允许的完整序列。固定 `Ret` 要求数量严格相同，每项依次满足相应类型。显式的 nil 也占一项。正常结束而没有返回表达式时产生零项。函数没有正常返回路径的情形见[函数交集审查](operations/function-intersections.md)。

| 声明 | 允许的示例 | 拒绝的示例 |
| --- | --- | --- |
| `Ret()` | `return` | `return nil` |
| `Ret(Nil)` | `return nil` | `return` |
| `Ret(Integer)` | `return 1` | `return 1, nil` |
| `Ret(Integer, OrNil(String))` | `return 1, nil` 或 `return 1, "tea"` | `return 1` |
| `Ret(Integer):Ret(Integer, String)` | `return 1` 或 `return 1, "tea"` | `return 1, nil` |

**表达式调整**　只有末尾未加括号的调用或 `...` 能展开为零项、一项或多项。其余位置只取首项，单值位置没有结果时取 nil。设 `pair()` 返回 `1, "tea"`，`empty()` 返回零项。`return pair(), pair()` [产生三项](../../test/cases/conformance/functions/adjust_return_list.thlua)，`return (pair())` 产生一项。`return empty(), 1` [产生 nil 和整数](../../test/cases/conformance/functions/empty_and_nil.thlua)，`return 1, empty()` 只产生整数。局部变量接收时还会按变量数补 nil 或截断，不能据此放宽被调用者的返回声明。

**实现观测**　[返回个数回归](../../test/cases/regression/return_tuple_shape.thlua) 中，缺少必填字符串和多出一个整数都会报错。[可空位显式返回 nil](../../test/cases/conformance/functions/explicit_nil_result.thlua) 通过，但[省略该位](../../test/cases/conformance/functions/optional_result.thlua)与[多返回一个 nil](../../test/cases/conformance/functions/extra_nil_result.thlua)也得到零诊断。[返回体检查](../../thlua/stack/context/ReturnContext.thlua) 对较短一方调用 `get`，越界得到 `Nil`，因此未能区分缺位和显式 nil。[声明零项却返回 nil](../../test/cases/conformance/functions/nil_as_empty.thlua)也未被拒绝。[声明一个 nil 却直接返回](../../test/cases/conformance/functions/empty_as_nil.thlua)则在函数声明处报错。另见 FN-02 的签名比较对照。

[括号调用接收](../../test/cases/conformance/functions/parenthesized_receive.thlua)中，Lua 为第二个变量补 nil，当前 [EXPRLIST_UNPACK](../../thlua/stack/InstStack.thlua) 还报告 `exprlist_unpack but right value not enough`。测试分别执行原程序与擦除后的 Lua，需要区分长度时用 `select("#", ...)` 核对原始数量。相关语法另见[表达式列表回归](../../test/cases/syntax/varargs_adjustment.thlua)。

### FN-04 变参和变长返回

**目标规则**　`...:Integer` 允许零个或多个整数。显式传入的每一项都必须是整数。将另一组变参整体转发时，也要检查其元素类型。任意长度的字符串序列不能交给只接收整数序列的函数。

`RetDots(Integer, String)` 的最后一个类型是重复元素，表示 `(Integer, String*)`。`return 1` 和 `return 1, "a", "b"` 都满足它。`RetDots(String)` 只有可变尾部，允许空返回，但不允许返回整数。读取不保证存在的尾项得到 `OrNil(String)`。这种读取上的可空性不应放宽对已提供元素的要求。

按 FN-03 调整变参时，[末项直接转发](../../test/cases/conformance/functions/repeat_prefix.thlua)保留实际重复次数。[可空变参](../../test/cases/conformance/functions/tail_adjustment.thlua)中，`return ...` 保留尾随 nil，`return (...)` 固定返回一项，即使没有实参也会得到一个 nil。

**实现观测**　[TupleBuilder:setRetDots](../../thlua/tuple/TupleBuilder.thlua) 把末项移到尾部，[DotsTail:getMore](../../thlua/tuple/DotsTail.thlua) 为读取结果加入 nil。直接调用 `f(...:Integer)` 时，传入 `nil` 或 `1, nil` 都会报错。当前还有两处检查不足。

- 给定 `const function f(...:Integer) end`，`const function g(...:String) f(...) end` 得到零诊断。[matchArgsToTypeDots](../../thlua/stack/context/AssignContext.thlua) 检查显式项并处理待推导的尾部，未比较这两个已知尾部的元素类型。
- `const function f():RetDots(Integer) return nil end` 得到零诊断。[TypeTupleDots:get](../../thlua/tuple/TypeTupleDots.thlua) 读取尾项时已经加入 nil，返回体检查沿用了这个读取类型。

回归见 [固定前缀与可变参数](../../test/cases/regression/call_typed_varargs.thlua) 以及 [参数包在不同位置转发](../../test/cases/regression/auto_pack_position.thlua)。

### FN-05 多个 Ret 分支与返回值关联

**目标规则**　同一签名中的多个 `Ret` 表示完整返回元组的联合。任一具体返回序列都必须被至少一个完整分支接纳。不同序列可由不同的目标分支接纳，即使这些序列来自同一个源分支。首项可以相同、相交或缺失。分支顺序不影响结果，多个 `Ret` 不建立输入与某条返回分支的对应关系。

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

上例的 [`return true, "missing"`](../../test/cases/conformance/functions/crossed_pair.thlua) 会把成功标志和失败消息配在一起，应被拒绝。拆开[同一次调用](../../test/cases/conformance/functions/correlation.thlua)后，判断 `ok` 可以排除一个分支，进而确定 `payload` 的类型。[两次独立调用](../../test/cases/conformance/functions/independent_calls.thlua)不能共享这样的结论。若首项同时满足多条分支，必须保留所有仍有可能的结果。

**转发与重组**　若 `read(short)` 的两个可能结果为 `(false)` 与 `(true, "tea")`，[直接转发](../../test/cases/conformance/functions/forward_branches.thlua) `return read(short)` 保留两种长度。[拆开再返回](../../test/cases/conformance/functions/repack_branches.thlua) `const ok, text = read(short)` 后执行 `return ok, text`，短分支变成 `(false, nil)`。按 FN-03，这个序列不再满足原声明。

**实现观测**　[MorePushContext:mergeReturn](../../thlua/stack/context/MorePushContext.thlua) 为首项的每个候选保存其余位置的条件。当前检查器能拒绝跨分支拼接和跨调用误用，却未拒绝上述重组。旧[关联回归](../../test/cases/regression/return_correlated_tuple.thlua)仅记录检查器接受其写法，`read` 的实现只产生长分支。新增两条转发对照分别执行长短路径。

[RetTuples](../../thlua/tuple/RetTuples.thlua) 按首项类型索引，用 [typeCheckIndependent](../../thlua/type/TypeManager.thlua) 比较规范化前后的原子数量。[相同首项不同次项](../../test/cases/conformance/functions/identical_tags.thlua)、[相同首项不同长度](../../test/cases/conformance/functions/same_head_lengths.thlua)以及[空序列与单个 nil](../../test/cases/conformance/functions/empty_or_nil.thlua) 都触发首项独立性诊断。[两个接口的首项可能相交](../../test/cases/conformance/functions/overlap_tags.thlua)，当前零诊断符合新的声明规则。这里只证明该输入被接纳，无法证明对重叠分支的收窄正确。

[从声明到转发、签名与接收](../../test/cases/conformance/functions/same_head_trace.thlua)的同首项程序在静态检查时也被首项要求挡住。擦除后短分支返回一个整数，双变量接收补 nil，长分支返回整数和字符串。对于能构造的布尔分支，[函数体直接返回布尔值](../../test/cases/conformance/functions/coarse_boolean.thlua)通过，FN-02 的签名赋值却被拒绝。`RetTuples:assumeIncludeTuple` 要求单个目标分支覆盖整个源元组。
