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

**实现观测**　[协变读取和原记录写入](../../test/cases/conformance/objects/readonly.thlua)成功，[扩大可写字段](../../test/cases/conformance/objects/mutable_variance.thlua)被拒绝。[Interface](../../thlua/type/object/Interface.thlua) 的 `native_rawset` 有只读错误，但当前[普通写入](../../test/cases/conformance/objects/readonly_write.thlua)和[别名写入](../../test/cases/conformance/objects/alias_write.thlua)均得到零诊断。二者按规范登记为反例。

### OBJ-03 宽索引与读取缺失

`Dict(String, Integer)` 允许任意字符串键出现，不保证每个键都存在。对于未证明存在的键，读取结果为 `OrNil(Integer)`。已写入的非空值必须是整数。`List(Integer)` 对整数键采用同样的读取约束，`ids[1]!` 是显式排除空值的断言，不证明列表非空。

**实现观测**　[字典读写](../../test/cases/conformance/objects/dictionary.thlua)与[列表尾部写入](../../test/cases/conformance/objects/list.thlua)通过。将未经处理的读取结果赋给整数、将字符串写入整数字典或用混合元素初始化整数列表均被拒绝。索引签名是否允许通过 `nil` 主动删除任意键另行裁定。

### OBJ-04 组合约束与是否存在共同对象

`ExtendInterface(A, B)` 在两个接口字段互补时要求同时满足两组字段。`Union(A, B)` 允许满足任一分支，两个分支可以重叠。普通对象能同时拥有 `id` 和 `name`，所以不能仅因一侧没有声明另一侧的字段就认定没有交集。见[组合成功](../../test/cases/conformance/objects/intersection.thlua)、[缺一字段](../../test/cases/conformance/objects/incomplete_extension.thlua)和[联合接收不同对象](../../test/cases/conformance/objects/interface_union_overlap.thlua)。

宽索引与具名字段相遇时，先找出必须出现的键，再核对作用于该键的所有约束。

| 左侧 | 右侧 | 公共对象 |
| --- | --- | --- |
| `Interface {[String]=Integer}` | `Interface {x=String}` | 不存在，必填 `x` 必须同时为整数与字符串 |
| 同上 | `Interface {x=Integer}` | 存在，例如 `{x=1}` |
| 同上 | `Interface {x=OrNil(String)}` | 存在，例如空表，两侧都允许缺键 |

**实现观测**　第一行固定比较 `a == b` 并要求返回 `False`。仅交换接口构造顺序，[先建宽索引](../../test/cases/conformance/objects/index_first.thlua)产生不可表示交集的诊断，[先建具名字段](../../test/cases/conformance/objects/field_first.thlua)通过。构造顺序不应改变结论。后两行给出推导依据，未把它们当作已验证的检查器行为。参见[交集规则](03-algebra.md)。
