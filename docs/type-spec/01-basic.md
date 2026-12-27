# 01 基础类型、字面量与真假

本章从一个问题开始。给变量写下类型后，哪些 Lua 值可以赋给它？下文把一种类型允许的值称为它的值域。对数值还要区分整数和浮点表示，因为 Lua 能用 `math.type` 观察这种区别。提示空间里的 `Integer` 是描述整数的类型对象，普通程序里的 `1` 是一个值。两种空间的交互见[核心设计](../core-design.md)。

## 从 TypeScript 案例取舍

[对照索引](references.md)中的 `literalTypes1.ts` 用有限个单值观察分支，`neverUnionIntersection.ts` 逐项组合空类型和其他类型。本章沿用这种测试方法。具体结果按 Lua 的数值表示、条件判断和 `nil` 推导。特别是，不能把 JavaScript 中对零和空字符串的判断搬到 Lua，也不能凭名称把 TypeScript 的 `any` 规则套给本项目的 `Any`。

## 规则

### BASIC-01 基础值域与数值表示

**目标规则**　`Integer` 接受 Lua 整数。`Number` 接受整数和浮点数，因此每个整数都能用作数值。即使小数部分为零，浮点表示仍不能直接赋给 `Integer`。`String` 接受字符串，`Boolean` 接受 `true` 和 `false`，`Nil` 只接受 `nil`。赋值检查不把数字文本自动解析为数值。

| 表达式 | 可以直接赋给 | 不能直接赋给 |
| --- | --- | --- |
| `1` | `Literal(1)`、`Integer`、`Number` | `Literal(1.0)`、`String` |
| `1.0` | `Literal(1.0)`、`Number` | `Literal(1)`、`Integer` |
| `"42"` | `Literal("42")`、`String` | `Integer`、`Number` |
| `false` | `False`、`Boolean`、`OrFalse(String)` | `Nil`、`String` |
| `nil` | `Nil`、`OrNil(Integer)` | `False`、`Integer` |

`OrNil(T)` 允许 `T` 或 `nil`，`OrFalse(T)` 允许 `T` 或 `false`。选择哪一个取决于实际约定的缺省值。

**数值相等与类型相等**　下面两项可以同时成立。前者询问两种单值类型能否互相替代，后者比较普通 Lua 数值。

```lua
const distinct:Equal(Literal(1), Literal(1.0)) = false
const expected:True = 1 == 1.0
```

**实现观测**　[基础赋值](../../test/cases/conformance/basic/primitives.thlua)通过，[数字文本](../../test/cases/conformance/basic/wrong_primitive.thlua)和[整数值的浮点数](../../test/cases/conformance/basic/float_to_integer.thlua)各报一条 `type not match`。[TypeManager:Literal](../../thlua/type/TypeManager.thlua) 按数值表示分别驻留整数和浮点单值。[G21](../../test/internal/probes/21_literal_kinds.lua) 核对类型身份、重复构造、包含关系和取出的 Lua 数值。[数值种类](../../test/cases/conformance/basic/numeric_kinds.thlua)通过检查，运行时打印 `true`。

**已知差异**　把 `1 == 1.0` 赋给 [True](../../test/cases/conformance/basic/numeric_equality.thlua) 应通过，当前却报告 `type not match`，擦除提示后运行仍打印 `true`。将同一表达式赋给 [False](../../test/cases/conformance/basic/numeric_inequality.thlua) 应报错，当前却得到零诊断。[InstStack:META_EQ_NE](../../thlua/stack/InstStack.thlua) 对两个单值直接比较类型对象身份，因此在这里推得 `False`。检查器应保留两种类型的区别，同时让数值比较符合 Lua 语义。

### BASIC-02 单值类型与有限联合

**目标规则**　`Literal(v)` 只允许相应的单值。多个单值可以组成有限联合。字符串常量作为 `Union` 的参数时也可以直接写出。变量声明为联合后，各次赋值分别检查成员资格。前一次选中了哪个成员，不限制下一次改用其他合法成员。

```lua
local state:Union("open", "closed") = "open"
state = "closed"
const label:String = state
```

两个成员都属于 `String`，所以可以把状态作为字符串读取。若允许任意字符串写回，调用者就可能写入不在约定中的 `"pending"`。

**实现观测**　[合法状态切换](../../test/cases/conformance/basic/literal_union.thlua)零诊断，[未列出的初值](../../test/cases/conformance/basic/literal_union_reject.thlua)报一条类型不匹配。[G04](../../test/internal/probes/04_set_identity_vs_union.lua)还验证了把 `String` 和一个字符串单值放到同一联合时，较宽的类型会吸收单值。此时原始成员列表和规范化后的值域是两个不同的观察对象。

### BASIC-03 真值、假值与布尔值

**目标规则**　Lua 在条件位置只把 `false` 和 `nil` 当作假。`Truth` 表示会进入真分支的值，包含 `0`、`""` 和 `true`。`True` 只表示布尔真。`False` 和 `Nil` 在分支选择上相同，在赋值时仍须分开。

| 类型 | 进入真分支的部分 | 进入假分支的部分 |
| --- | --- | --- |
| `Boolean` | `True` | `False` |
| `OrNil(Integer)` | `Integer`，含零 | `Nil` |
| `OrFalse(String)` | `String`，含空串 | `False` |
| `Union(String, False, Nil)` | `String` | `Union(False, Nil)` |

**实现观测**　[零和空串](../../test/cases/conformance/basic/truth.thlua)在 `if` 中与 `true` 一起通过，运行输出 `truth`。[假值反例](../../test/cases/conformance/basic/not_truth.thlua)分别把两个假值赋给 `Truth`，再互换 `Nil` 和 `False`，共四条错误。[G12](../../test/internal/probes/12_union_laws_guard.lua)检查联合的真、假、非空投影，[G21](../../test/internal/probes/21_literal_kinds.lua)逐一检查原子。去除 `nil` 仍可留下 `false`，这与取真分支有区别。

### BASIC-04 全部值与空类型

**目标规则**　`Any` 覆盖全部值，等价于 `Union(Truth, False, Nil)`。任意值都可以交给接受 `Any` 的位置。反过来，只知道一个值属于 `Any`，还不足以承诺它是字符串。`Never` 没有成员，连 `nil` 都不能赋给它。对任意类型 T，加入空集不改变 T，与空集求交得到空集。

```lua
const top:Equal(Union(Truth, False, Nil), Any) = true
const empty:Equal(Union(Never, String), String) = true
```

**实现观测**　[上下界正例](../../test/cases/conformance/basic/extremes.thlua)允许同一个 `Any` 变量先后保存 `false`、`nil` 和字符串。[反例](../../test/cases/conformance/basic/not_bottom.thlua)共四条错误。第一行把 `nil` 赋给 `Never`，得到一条 `type not match`。第三行从声明返回 `String` 的函数直接返回 `Any`，在同一位置得到三条 `return match failed`。[AssignContext:unfoldTermTuple](../../thlua/stack/context/AssignContext.thlua) 展开返回首项的三个分支，[SealStack](../../thlua/stack/SealStack.thlua) 逐个检查，三个分支都不能保证为字符串。回归清单保留这三条诊断及其重复次数。

**边界与待决**　`Never` 是已经确定的空类型。待推导的类型、尚未解析的名字和无法精确表示的非空交集不能当作空类型处理，详见[类型运算契约](../type-algebra.md)。是否让编辑器合并同位置的多条返回错误属于诊断呈现问题，本章保留当前可观察结果。
