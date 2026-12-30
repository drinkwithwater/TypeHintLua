# 泛型函数的整体承诺与实例检查时机

[GEN-03 和 GEN-04](../07-generics.md)要求普通用户函数显式提供类型实参，每个实际使用的实例都必须满足自己的承诺。这里把三个问题分开。能否保存同一声明的别名，两个不同声明能否整体互赋，何时需要检查函数体，各自需要证据。

## GA4　从一个单态实例到全部实例

[别名](../../../test/cases/conformance/generics/universal_alias.thlua)保留原声明。先写 `const alias = id`，再分别调用 `alias@<Integer>(7)` 和 `alias@<String>("ok")`，两个调用均可成立。若目标只有 `Fn(Integer):Ret(Integer)`，应该[显式取出整数实例](../../../test/cases/conformance/generics/call_specialize.thlua)。[直接赋给这个签名](../../../test/cases/conformance/generics/universal_context.thlua)在第 4 行第 7 列报 `type not match`。两份程序擦除后都可以打印 7。

### 整体赋值的候选判据

先限制在同一稳定环境、相同固定元数、结果完全由结构决定的声明。若未来允许按结构把泛型值 L 作为 R 使用，至少应满足如下义务。

1. 对 R 接受的每个有序类型实参组 A，L 也能接受同一组 A。形参改名不能改变引用。不能为不同结果擅自更换实参次序。
2. 将两侧分别实例化。L(A) 须能服务 R(A) 允许的每个调用。普通参数逆向、正常返回正向检查，返回分支按[完整序列](../tuples/README.md)保留。可写结果同时带有读写义务。接收者、错误及其他承诺也须满足。下面实验仅处理无接收者、相同默认错误类型的固定签名。
3. 若 L(A) 的构造已确定失败，且 R 允许该组实参，就不能保证替换。仅在等待、超过观察预算或未能判定结构关系时，保留待决状态。签名族的逐点关系还不能替代函数体满足签名的证明。

一个反例足以否定相应方向。穷举有限集合只能证明该集合内的全部点。特别是，Lua 回调可以在未枚举的类型上检查身份或改变行为。即使本轮所有实例都成功，也没有据此确定语言必须允许独立声明按结构整体赋值。名义要求、不同元数或变长参数的赋值、自动实例化、任意 Lua 回调的全称证明都未在这里引入。

### INST-13 的两个层次

[独立模型](../../../test/properties/inst_universal.py)以 `Integer`、`Number`、`String` 为域，分别列举一元 3 点和二元 9 点。下表中 `I`、`N` 代表前两种类型。`toRight` 表示源为左、目标为右，即右包含左。`toLeft` 相反。各格统计该方向成立的点数。

| 样本 | L 与 R 的签名 | 左到右 | 右到左 | 实际整体赋值 |
| --- | --- | ---: | ---: | --- |
| alias | 同一个 `Pfn` 的两个名字，`Fn(T):Ret(T)` | 3/3 | 3/3 | 双向通过 |
| distinct | 分别声明相同的 `Fn(T):Ret(T)` | 3/3 | 3/3 | 双向拒绝 |
| rename | 右侧形参及其引用全部改为 U | 3/3 | 3/3 | 双向拒绝 |
| input | `Fn(N,T):Ret(T)` 与 `Fn(I,T):Ret(T)` | 3/3 | 0/3 | 双向拒绝 |
| read | 参数均为 T，返回 `Interface {item=I}` 与 `Interface {item=N}` | 3/3 | 0/3 | 双向拒绝 |
| write | 将 read 的两个接口改成 Struct | 0/3 | 0/3 | 双向拒绝 |
| swapped | 参数均为 A、B，返回 A 与返回 B | 4/9 | 4/9 | 双向拒绝 |

input 可用始终返回第二个参数的函数检验。接受 N 的调用方可以传入 1.5，接受 I 的实现无须处理它。read 的读者能把整数当数值。write 的写者可能写入 1.5，反方向的读者又要求整数。最后一行若只测 A=B 会漏掉所有冲突。A=I、B=N 时可以将返回 A 的函数用于承诺返回 B 的位置，反过来不成立。A=I、B=String 时两向都不成立。参见[具体实例](../../../test/cases/conformance/generics/universal_point.thlua)和[只改接收签名](../../../test/cases/conformance/generics/universal_point_bad.thlua)。

[探针](../../../test/properties/inst_universal.lua)为每对声明创建独立的真实程序，先通过形参取得两个 `Pfn` 并在函数内尝试整体互赋。下例对应 input。

```lua
(@let.L = Pfn(function(T) return Fn(Number,T):Ret(T) end))
(@let.R = Pfn(function(T) return Fn(Integer,T):Ret(T) end))
const function compare(x:L, y:R)
	(@do lua.left, lua.right = $x, $y end)
	const a:R = x
	const b:L = y
end
```

整体赋值拒绝时，两处诊断分别在第 5 行和第 6 行第 8 列。随后用实际读到的两个对象逐点调用 `noCtxCastPoly`，读取参数、返回及两向包含。每点四项，合计 `(6 × 3 + 9) × 4 = 108` 项。模型给出各方向的具体反例，位于 `evidence.candidates`。整体诊断、是否同一对象、逐点测试前后整个泛型对象的两向包含仅记录在 `trace`，不作为差异放行依据。当前整体包含在两次观察中相同，只有别名组为真。

这与[基础原子对象](../../../thlua/type/basic/BaseAtomType.thlua)默认只认可同一对象的包含行为一致。[PolyFunction](../../../thlua/type/func/PolyFunction.thlua)和两个子类没有在此定义逐点的全称比较。[赋值上下文](../../../thlua/stack/context/AssignContext.thlua)对 AutoFunction 等另有处理，不能据此推出普通泛型也会自动匹配任何目标。

### 补充验证与专用入口

下列输入均在 debug 和 release 做了单独实验，未计入上述 108 项。给 `compare` 的两侧分别声明泛型参数。对恒等实例，先把 `x@<A>` 与 `y@<A>` 各赋给 `Fn(A):Ret(A)`。对 swapped，写 `const a = x@<A,Integer>` 与 `const b = y@<A,Integer>`。然后分别写 `const f:$b = a`、`const g:$a = b`。两种实验均未通过 `@?` 跳过赋值检查。

| A | 改名恒等实例 | swapped 左到右 | swapped 右到左 |
| --- | --- | --- | --- |
| Nil | 双向通过 | 否 | 否 |
| 字面量 7 | 双向通过 | 是 | 否 |
| `Union(Integer,String)` | 双向通过 | 否 | 是 |
| `Interface {item=Integer}` | 双向通过 | 否 | 否 |

字面量直接写 `@<7>`、`@<7,Integer>`。试图用 `(@let.Arg = 7)` 预先保存它会触发 `namespace assign an illegal value`，这个失败在名称绑定阶段，不能当作具体签名不兼容的证据。

- **泛型值作为 Pfn。** 设 `F=Pfn(function(T) return Fn(T):Ret(T) end)`。把普通 `id@<T>` 声明的函数值直接赋给 F，或把整数单态函数赋给 F，均在赋值处报 `type not match`。现有 [call_pfn](../../../test/cases/conformance/generics/call_pfn.thlua)使用 `@?`，只验证取得 F 之后的值实参检查。另给 Pfn 的回调加入类型变长尾，当前 [buildPfn](../../../thlua/type/TypeManager.thlua) 拒绝 `poly function can't be vararg`。普通泛型函数的[变长尾](../../../test/cases/conformance/generics/call_tail.thlua)仍有自己的协议。
- **元方法。** 声明 `const function length@<T>(x:T):Ret(Integer) return 1 end`，再写 `const obj = setmetatable({}, {__len=length})` 与 `print(#obj)`，检查通过并打印 1。只把声明和返回改为 String 和 `"s"`，定义处报 `hint return not match when cast`，擦除后打印 s。[MetaEventCom](../../../thlua/type/object/MetaEventCom.thlua)为长度元方法提供预期签名，调用 [SealPolyFunction:castToTypedFn](../../../thlua/type/func/SealPolyFunction.thlua)。这个入口不能推广为普通调用时的自动类型实参推导。另见 [open 和类工厂](02-calls.md)。

## GA5　签名已可用时，函数体可能还没有检查

[整数实例](../../../test/cases/conformance/generics/use_integer.thlua)和[字符串实例](../../../test/cases/conformance/generics/use_string.thlua)都先保存 `fixed@<T>`，然后调用。`fixed` 承诺 `Ret(T)` 却固定返回 1。保存后实际调用的字符串实例应在返回处报错。

### INST-14 的观测点

[SealFunction](../../../thlua/type/func/SealFunction.thlua)在完整签名已知时可以先发布签名，再运行函数体。探针在最后一条调用或取值的提示位置统计已有实例、可见签名、已进入函数体及已结束的数量。分析完成后分别读取真实实例的参数及返回类型、体内出现过的 T、完成事件和完整诊断。观察不额外调用实例构造器。

| 独立程序中的动作 | 当时已有签名 / 已进入函数体 | 最终读到的 T | 最终诊断 |
| --- | --- | --- | --- |
| 未应用类型实参，或仅保留原声明的别名 | 0 / 0 | 无 | 无 |
| 只取得 `fixed@<String>`，不调用 | 1 / 0 | String | 返回错误 |
| 调用整数实例 | 1 / 0 | Integer | 无 |
| 直接调用字符串实例、经别名调用或传给会调用它的回调接收者 | 1 / 0 | String | 返回错误 |
| Integer、String、Integer 及反序的重复使用 | 2 / 0 | Integer、String | 一处字符串实例的返回错误 |

前两行和中间时刻的数据仅作观察。未应用对照仍有测试器为读取登记表而取得声明本身的步骤。只取不调时，若选择取得实例就检查，字符串实例应报错，若选择仅在实际调用时检查，该处可以无诊断。是否对未调用体要求全称验证也留待决定。当前结果不能作为这两项决策的依据。对真正调用的实例，要求签名、体内绑定集合、完成及诊断四项均符合。相同实例重复使用时不规定回调次数。

为排除两个实例碰巧都触发同一行错误，另设独立的两个返回位置。

```lua
const function choose@<T>(ok:Boolean):Ret(T)
	if ok then
		return 1
	end
	return "word"
end
```

`choose@<Integer>` 违反第二个返回承诺，`choose@<String>` 违反第一个。即使调用点传入 true，函数体仍须满足整个 Boolean 形参的签名。真实[同时调用](../../../test/cases/conformance/generics/use_both.thlua)和[改变顺序](../../../test/cases/conformance/generics/use_both_rev.thlua)应在第 3、5 行各报一次。探针额外插入一行体内记录，故相应位置为第 4 行第 3 列和第 6 行第 2 列。单用、混用、反序与重复都独立核对。

INST-14 共 11 组使用历史，另含 4 个独立的未使用或仅取值对照。实际检查 `11 × 4 = 44` 项。完整诊断保留每一项的文件、位置、级别、消息和重复次数。空历史不提供任何已用实例的证明。

### 不能从省略实参的当前行为推导语言规则

以下负例均要求在调用位置报告缺少显式类型实参。当前六个差异已按完整输入和诊断登记。省略实验与显式对照使用相同的运行参数。

| 显式或独立对照 | 省略负例 | 当前检查器表现 |
| --- | --- | --- |
| [保存别名](../../../test/cases/conformance/generics/universal_alias.thlua) | [别名调用](../../../test/cases/conformance/generics/universal_alias_omit.thlua) | 零诊断 |
| [记录内部的 T](../../../test/cases/conformance/generics/use_nested.thlua) | [嵌套位置](../../../test/cases/conformance/generics/use_nested_omit.thlua) | 定义处 `type not setted` |
| [回调结果的 T](../../../test/cases/conformance/generics/use_callback.thlua) | [回调位置](../../../test/cases/conformance/generics/use_callback_omit.thlua) | 定义处 `type not setted` |
| [显式后值冲突](../../../test/cases/conformance/generics/use_repeat.thlua) | [同一 T 出现两次](../../../test/cases/conformance/generics/use_repeat_omit.thlua) | 在 AutoHolder 第 43 行报 `async type has setted` |
| [只给结果上下文](../../../test/cases/conformance/generics/call_context_only.thlua) | [值和结果都无提示](../../../test/cases/conformance/generics/use_empty.thlua) | 定义处 `type not setted` |
| [取出方法后点调用](../../../test/cases/conformance/generics/use_method.thlua) | [省略接收者和用户类型](../../../test/cases/conformance/generics/use_method_omit.thlua) | 零诊断 |

[DeduceStack:PARAM_UNPACK](../../../thlua/stack/DeduceStack.thlua)可以为直接出现的占位符提交类型。重复出现的同一个 T 与嵌套在记录中的 T 分别暴露了不同现象。这里维持显式规则，未引入推导优先级、冲突合并或目标类型反推。

## 复核

```sh
python test.py --properties --filter INST-13
python test.py --no-build --properties --filter INST-14
python test.py --no-build --filter GEN-03
python test.py --no-build --spec-strict --filter GEN-04
python -m unittest discover -s test/properties -t test -p test_inst_universal.py
```

两组在 debug 和 release 下共 152 项检查，均符合当前可裁定的目标。新增 18 个语言程序共 54 个步骤，6 个检查存在已知差异。[十一项自测](../../../test/properties/test_inst_universal.py)注入方向错误、只检查相同实参、丢失位置、错报签名完成、漏诊及重复诊断等故障。成组缩减保留一对声明的全部实参组合，或单个调用历史及对应未使用对照。调整仅供观察的整体赋值或检查时机轨迹，不会改变独立判据。
