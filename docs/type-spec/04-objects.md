# 04 记录、接口与索引

本章限定在显式声明的普通表，暂不规定自动表的定型时机、元方法重载和类的名义身份。参照 [TypeScript 的只读与索引案例](references.md)，分别问三个问题。哪些键必须存在？读取一个键可得到哪些值？通过这个引用允许写入哪些值？

### OBJ-01 具名字段与初始化

`Struct {id=Integer, title=String}` 要求两个键均存在，每个值都必须满足对应声明。表字面量初次检查时逐字段匹配。缺少 `title` 与 `id` 的值是字符串均应拒绝。合法初始化后，写入 `id` 的值仍须是整数。

Lua 缺失键读取为 `nil`，写 `nil` 可以移除键。因此 `Struct {offset=OrNil(Integer)}` 可以从 `{}` 初始化，也可以先写整数再清除。不可借此删除一个非空必填字段。

**实现观测**　[完整记录](../../test/cases/conformance/objects/struct.thlua)和[可选字段](../../test/cases/conformance/objects/struct_optional_field.thlua)通过。缺字段和错字段在初始化处报告 `type cast fail`。验证的是不同输入触发同一种诊断。

### OBJ-02 只读视图与可写字段

具有 `x:Integer` 的记录可以作为要求读取 `x:Number` 的接口使用。只读字段允许协变。可写字段同时承担读和写的约束，已有可变记录互赋时对应字段类型须双向包含。不能把一个存整数的字段作为允许写入一般数值的字段交出去。

`Interface` 提供浅只读视图。通过接口直接写字段，即使值符合声明，也应在写入处产生 `interface is readonly` 错误。从其他可写别名修改底层记录仍合法。`const` 仅限制绑定，视图只读也不自动冻结嵌套对象。

```lua
(@let.Cell = Struct {x=Integer})
(@let.View = Interface {x=Union(Integer, String)})
local function write(v:View)
	v.x = "hello"
end
local a:Cell = {x=42}
write(a)
print(a.x + 1)
```

上例若允许写入，调用者按原声明做加法就会遇到字符串。应在第 4 行拒绝写入。不能通过拒绝 `write(a)` 来取消合法的读协变。

**从哪一条引用写入**　[赋值矩阵](operations/04-assignability.md)列出 Integer、Number 字段的记录与接口之间能否建立第二条引用。建立之后，写入取决于最后一次索引操作所用的接收者。下表的 a 为原记录，b 为同一张表的接口视图。擦除结果单独观察，即使静态检查应拒绝，Lua 仍可能执行写入。

| 操作和输入 | 目标判断 | 当前检查及擦除后的观察 |
| --- | --- | --- |
| [a 为常量绑定，通过 a 改 x](../../test/cases/conformance/objects/readonly.thlua) | 允许改字段，不能重绑 a | 通过，另一侧读到 2 |
| [给整数记录建立能写任意数值的引用](../../test/cases/conformance/objects/mutable_variance.thlua) | 拒绝，写入小数会破坏原声明 | 在建立可写引用处拒绝，同一输入中的只读引用通过 |
| [向 b 的整数字段写整数](../../test/cases/conformance/objects/readonly_write.thlua) | 拒绝，即使类型匹配 | 漏报。该例只声明函数，没有调用 |
| [通过 b 写入小数](../../test/cases/conformance/objects/view_widen_write.thlua)与[改用 rawset](../../test/cases/conformance/objects/view_widen_rawset.thlua) | 两种写法均应在写入处报 `interface is readonly` | 前者漏报，后者报错。擦除后均为同一张表，a 读出浮点数 |
| [b 允许读到 nil，通过 b 删除 x](../../test/cases/conformance/objects/view_delete.thlua) | 拒绝，读到 nil 的可能性不授予删除权 | 漏报，a 的必填字段消失 |
| [改 b.inner.x](../../test/cases/conformance/objects/view_nested_modify.thlua)与[替换 b.inner](../../test/cases/conformance/objects/view_nested_replace.thlua) | inner 声明为可写记录时，允许前者，拒绝后者，哪怕写回原引用 | 均零诊断。前者令 a 读到 2，后者仍为 1 |

**实现路径**　[InstStack](../../thlua/stack/InstStack.thlua) 的 `FAST_SET` 和 `META_SET` 均调用接收者的 `meta_set`。接口沿用 [TypedObject](../../thlua/type/object/TypedObject.thlua) 的实现，查找键后只用 `includeAndCast` 比较字段和值。[原生 rawset](../../thlua/type/native.thlua) 走的是 [Interface:native_rawset](../../thlua/type/object/Interface.thlua)，这里才显式拒绝。不能由后一入口的诊断推断普通写入也有保护。上面的[字符串别名写入](../../test/cases/conformance/objects/alias_write.thlua)也是普通写入漏报。

**浅只读的边界**　若把嵌套例的 b 改成 `Interface {inner=Interface {x=Number}}`，此时最后一次索引的接收者 `b.inner` 也是只读视图，不能写 `b.inner.x`。临时输入把它改成 1.5，当前未报错，原记录的整数字段读出了浮点数。视图只读与[守卫之后如何重读](operations/boundaries.md)应分开判断。

### OBJ-03 宽索引与读取缺失

`Dict(String, Integer)` 允许任意字符串键出现，不保证每个键都存在。对于未证明存在的键，读取结果为 `OrNil(Integer)`。已写入的非空值必须是整数。`List(Integer)` 对整数键采用同样的读取约束，`ids[1]!` 是显式排除空值的断言，不证明列表非空。

**实现观测**　[字典读写](../../test/cases/conformance/objects/dictionary.thlua)与[列表尾部写入](../../test/cases/conformance/objects/list.thlua)通过。将[未经处理的读取结果赋给整数](../../test/cases/conformance/objects/index_without_nil.thlua)、[将字符串写入整数字典](../../test/cases/conformance/objects/index_write.thlua)或用混合元素初始化整数列表均被拒绝。

**增加键是否改变视图**　令 `a:Struct {x=Integer, y=OrNil(Integer)}` 初值为 `{x=1}`，先将 a 交给视图 b，再执行 `a.y = 3`。以下是独立临时输入的观察。

| b 的声明 | 随后读取 `b.y` | 依据 |
| --- | --- | --- |
| `Interface {x=Integer}` | 检查报缺字段，擦除后为 3 | 底层表新增了键，视图没有声明它 |
| `Interface {x=Integer, y=OrNil(Integer)}` | 检查通过，擦除后为 3 | 声明允许读该键并处理缺失 |
| 另取 `a:Dict(String, Integer)`，`b:Interface {[String]=Integer}` | 同样的写入和读取通过，擦除后为 3 | 宽索引覆盖 y，读取仍须考虑 nil |

**可写字典的删除**　对 `Dict(K, V)`，键必须符合 K，普通写入的值必须符合 V，写入 nil 表示删除。其他别名不能继续假设键存在。只读视图不提供删除权，必填字段也不能借宽索引删除。连续列表的长度保证另行讨论。

令 `a:Dict(String, Integer)` 初值为 `{x=1}`，执行 `a.x = nil`。当前通过，另一条引用读到 nil。[构造宽索引](../../thlua/type/TypeManager.thlua)时已向非单值键的字段类型加入 Nil，普通读写共用这一类型。这一观察不能证明别名事实已正确更新。

### OBJ-04 组合约束与是否存在共同对象

`ExtendInterface(A, B)` 在两个接口字段互补时要求同时满足两组字段。`Union(A, B)` 允许满足任一分支，两个分支可以重叠。普通对象能同时拥有 `id` 和 `name`，所以不能仅因一侧没有声明另一侧的字段就认定没有交集。见[组合成功](../../test/cases/conformance/objects/intersection.thlua)、[缺一字段](../../test/cases/conformance/objects/incomplete_extension.thlua)和[联合接收不同对象](../../test/cases/conformance/objects/interface_union_overlap.thlua)。

宽索引与具名字段相遇时，先找出必须出现的键，再核对作用于该键的所有约束。

| 左侧 | 右侧 | 公共对象 |
| --- | --- | --- |
| `Interface {[String]=Integer}` | `Interface {x=String}` | 不存在，必填 `x` 必须同时为整数与字符串 |
| 同上 | `Interface {x=Integer}` | 存在，例如 `{x=1}` |
| 同上 | `Interface {x=OrNil(String)}` | 存在，例如空表，两侧都允许缺键 |

**实现观测**　第一行固定比较 `a == b` 并要求返回 `False`。仅交换接口构造顺序，[先建宽索引](../../test/cases/conformance/objects/index_first.thlua)产生不可表示交集的诊断，[先建具名字段](../../test/cases/conformance/objects/field_first.thlua)通过。构造顺序不应改变结论。后两行给出推导依据，未把它们当作已验证的检查器行为。参见[交集规则](03-algebra.md)。
