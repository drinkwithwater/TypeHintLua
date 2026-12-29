# Assignable · 赋值兼容

**判断**　`Assignable(S, T, C)` 问在上下文 C 中能否把源表达式交给要求 T 的位置。S 是该位置的源类型。C 至少区分初始化和再次写入、绑定或字段的写权限、是否存在显式转换，以及调用或返回时的元组位置。若需要接收者或分支事实，也须一并保留。

一次判断要记录写入是否许可、类型要求是否满足和相应诊断。带警告继续检查与无诊断通过应可区分。未能完成判定时，保留缺少的依赖。检查器为了继续报告其他问题而给出的恢复类型，不能充当本次赋值合法的凭据。

## 已定型普通值的判定

1. 确认目标位置允许本次操作。常量可以初始化，不能再次绑定。接口视图的目标约定是浅只读，不能从该视图直接写字段。
2. 没有显式提示转换时，要求 `S <: T`。在函数调用与返回位置，先按 Lua 规则进行元组调整，再检查对应的参数或返回契约。
3. 有显式转换时，先检查转换本身，再以转换后的静态类型检查目标。对写入值作断言不能让常量重新绑定或让接口字段变得可写。对接收者本身作断言是另一个问题，见下文。

下面从声明为 Integer 的参数 i 取值，目标类型也为 Integer，只改变写入位置。

| 位置 | 目标判断 | 依据 |
| --- | --- | --- |
| `const n:Integer = i` 的初始化 | 允许 | 初次绑定可接受整数 |
| 已初始化的常量 n，再写入整数 | 拒绝 | 名字不可重绑 |
| `local n:Integer` 再写入整数 | 允许 | 可写且满足声明 |
| `Struct {x=Integer}` 的字段 x | 允许 | 对应字段可写 |
| `Interface {x=Integer}` 的字段 x | 拒绝 | 当前引用只有读权限 |

固定一个目标为 Integer 的可写位置，写入字符串也要拒绝。只看绑定权限或只做子类型查询都会漏掉一类错误。

## 记录和视图的双向矩阵

固定一个已声明的字段 x，不考虑元表、可选键、推导和转换。行是已定型的源 a，列是新绑定 b 的目标类型。格中“可”表示 `a` 的类型满足该列的要求，可以初始化 b。使用 b 时须按列标题里的类型读写。

| 源 a ／ 目标 b | `Struct {x=Integer}` | `Struct {x=Number}` | `Interface {x=Integer}` | `Interface {x=Number}` |
| --- | --- | --- | --- | --- |
| `Struct {x=Integer}` | 可 | 拒，能写入小数 | 可 | 可 |
| `Struct {x=Number}` | 拒，读出可能是小数 | 可 | 拒，读出可能是小数 | 可 |
| `Interface {x=Integer}` | 拒，缺写权限 | 拒，缺写权限 | 可 | 可 |
| `Interface {x=Number}` | 拒，缺写权限且读出可能是小数 | 拒，缺写权限 | 拒，读出可能是小数 | 可 |

**判据**　[OBJ-02](../04-objects.md) 要求读出时源字段满足目标，允许写入时目标可写的每个值也须满足源字段。第一行第二列若放行，`b.x = 1.5` 会破坏 a 的整数保证。第一行第四列之所以能放行，是因为 b 只提供读取。若再允许通过 b 写 1.5，问题仍会重现。第三、四行即使眼前的表恰好有合适的值，也缺少把写权限交给 b 的依据。

**复核方法和观测**　逐格把下例的两个类型替换为行、列声明。源字段为 Integer 时以 1 初始化，为 Number 时用 1.5。分别执行 `thlua check main.thlua --json` 和 `thlua run main.thlua`。

```lua
const a:Struct {x=Integer} = {x=1}
const b:Interface {x=Number} = a
print(a == b, math.type(b.x))
```

本次独立输入在 debug、release 下均与矩阵一致。拒绝格均在第 2 行第 7 列报一级 `type not match`，其余零诊断。擦除后每格都输出 `true` 和源值的 `integer` 或 `float`，包括静态拒绝的组合。普通 Lua 表没有复制，也不会自动转换字段。

内部另用 [H.withTypes](../../../test/internal/support.lua) 分别调用 `buildStruct` 或 `buildInterface` 新建行、列描述，`b:includeAll(a)` 与矩阵同向，交换两者即查转置格。所有格的两个新描述均非同一对象。区分运行时同表、类型对象身份、双向包含以及某次写入是否合法。永久对照见 [STR-01](../../../test/properties/structures.py) 的 `read-mutable`、`write`、`write-copy` 和 [G20](../../../test/internal/probes/20_interface_relations.lua)，其范围小于这组临时输入。

**同表写入对照**　第二轮逐格保留一条可写引用 owner，声明为与行相同字段类型的 Struct，初值 `{x=1}`，再依次绑定 `a = owner`、`b = a`。从 Number 交给 Integer 的各格用 `owner.x = 1.5` 后按 b 的声明读取。其余格通过 b 写入列所允许的值，Integer 写 2，Number 写 1.5，再按 a 的声明读取。

两种构建中拒绝格都在绑定 b 处报错，写入后再读的普通索引操作没有另报权限错误。擦除后，字段类型不同的各格都能让声明为 Integer 的一侧读到浮点数。尤其是第一、三行交给第四列时，绑定本来合法，唯一应拒绝的操作是通过 b 写入。对应的[常规写入和原生写入对照](../04-objects.md)能单独暴露这一点。

## 显式转换与普通赋值

设转换目标为 U。对已定型的源，`S @ U` 所表示的检查要求 `S <: U`，不满足时报告警告。`@>` 要求 `S <: U` 或 `U <: S` 至少一个方向成立，否则报告错误。`@!` 先排除 nil 再检查，`@?` 跳过对应的包含证明。这里的 S 代表表达式类型，实际写法及示例见 [REL-03](../02-relationships.md)。

例如 `Integer` 经 `@>` 可断言为 `Number`，`Number` 经 `@>` 又可断言为某个浮点单值。不能因此推断 Integer 与这个浮点单值也能直接按 `@>` 转换。对不同转换、权限或推导状态组合起来的赋值关系，不能无条件使用传递律。

**写权限的证明**　`@`、`@!` 和 `@>` 都要求额外证明目标的每种写入符合原有保证。沿用矩阵示例的前两行，改用下面的代码。可写记录满足只读视图，因而已有的双向可比条件能通过。该条件没有证明原表允许任意数值写入，下面的权限提升应被拒绝。

```lua
const c = b @> Struct {x=Number}
c.x = 1.5
const i:Integer = a.x
print(a == c, math.type(i))
```

临时输入在两种构建下均零诊断，擦除后输出 `true` 和 `float`。把 `@>` 换成 `@` 则在第 3 行第 11 列产生二级警告，擦除结果相同。该手工观察记录了实现偏差，不计入元组套件。要显式跳过检查可用 `@?`。通过元组返回、拆分或重组也不能增加写权限。

同一权限问题现有[递归链对照](../recursive/06-permissions.md)。[via_reverse](../../../test/cases/conformance/recursive/via_reverse.thlua) 从只读链经 `@>` 取得可写数值链。转换应被拒绝，当前漏报。换成 [`@?`](../../../test/cases/conformance/recursive/via_unchecked.thlua) 才由作者承担跳过检查的后果。两份程序都实际写入了小数。

## 当前实现与验证边界

[SymbolVisitor](../../../thlua/code/SymbolVisitor.thlua) 检查常量重绑，[AssignContext](../../../thlua/stack/context/AssignContext.thlua) 处理类型约束与待定型函数和表的匹配，[InstStack](../../../thlua/stack/InstStack.thlua) 解释转换。比较[普通局部变量](../../../test/cases/conformance/relationships/mutable_local.thlua)、[常量重绑](../../../test/cases/conformance/relationships/const_reassignment.thlua)和[数值转换](../../../test/cases/conformance/relationships/cast_directions.thlua)时应保留警告与错误的级别。接口[直接写入](../../../test/cases/conformance/objects/readonly_write.thlua)和[别名写入](../../../test/cases/conformance/objects/alias_write.thlua)目前仍有漏报，见[已知差异](../differences.md)。

只有在权限、操作方式和全部相关类型都稳定时，才可复用相应判断。不能仅凭一对 TypeId 缓存整次赋值。需要目标类型来推导形参或表字段时，按[就绪协议](09-resolution.md)区分继续推导与确定的拒绝。完整的自动推导顺序留待后续章节。
