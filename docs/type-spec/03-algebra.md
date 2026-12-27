# 03 联合与交集

本章的 `A ∪ B`、`A ∩ B` 表示值域上的运算。写进 Hint Space 时可用 `Union(A, B)`，目前没有对任意两个类型都能给出精确交集的通用语法。`Equal` 可检验等价，赋值反例负责检查具体值是否混入结果。TypeScript 的[联合规范化案例](references.md)启发了重排和吸收测试。交集部分单独检验 TypeHintLua 实际可表达的类型。

### ALG-01 联合恰好包含各分支的值

`A ∪ B` 是同时包含 A、B 的最小类型。判断一个值属于联合只需命中一个分支。要证明联合可赋给目标，必须覆盖其**每个**分支。由此得到以下可检查性质。

| 输入变换 | 必须保持的结论 |
| --- | --- |
| 交换、重新分组、重复分支 | 新旧结果双向包含 |
| 增加 `Never` | 结果不变 |
| 增加 `Any` | 结果等价于 `Any` |
| `B` 包含 `A` | `Union(A, B)` 等价于 `B` |
| 首次构造、复用缓存、换序重建 | 值域相同。不同检查会话不要求对象地址或局部编号相同 |

例如 `Union(Integer, Literal(4))` 可化为 `Integer`，`Union(Integer, False)` 不可化为 `Integer`。见[重排与重复查询](../../test/cases/conformance/algebra/permutation.thlua)及[删除有效分支的反例](../../test/cases/conformance/algebra/retained_members.thlua)。

**实现观测**　存有两个不同成员的集合与它构造出的类型可能有不同的成员数。[G04](../../test/internal/probes/04_set_identity_vs_union.lua) 对照集合身份和类型结果。G01–G06、G12、G13、G16 还核对快照、哈希碰撞、重复构造、管理器隔离与有限集合运算。缓存命中本身不能证明语义等价。

### ALG-02 类别出现不能替代成员检查

当某类别的成员仅覆盖部分值时，加入其他类别的分支必须保留原约束。位图可以用来排除不可能出现的类别，不能凭某一位存在推出该类别的所有值都被接纳。

```lua
(@let.U = Union(True, Literal(1), Literal("x"), Interface {}, AnyFunction, Thread, LightUserdata, False))
local value:U = 2
local text:U = "y"
```

此处只有 `1` 与 `"x"` 分别来自数值和字符串类别。两次赋值都应在变量名处报错。去掉 `False` 后仍可构造联合，赋入 `1` 应成功。只有集合确实覆盖全部真值时，才允许化成 `Truth`。

**实现观测**　[TypeCollection](../../thlua/type/TypeCollection.thlua) 以类别掩码选择快速路径。去掉 `False` 后，各真值类别均有成员，但没有以组合掩码为键的单独成员桶，查询产生 `next` 的内部错误诊断。加上 `False` 后，真值部分被扩大，示例零诊断。去掉 `LightUserdata` 则得到预期的两条错误。对照 [sparse_categories](../../test/cases/conformance/algebra/sparse_categories.thlua)、[categories_false](../../test/cases/conformance/algebra/categories_false.thlua)、[categories_control](../../test/cases/conformance/algebra/categories_control.thlua) 和[已列成员](../../test/cases/conformance/algebra/category_members.thlua)。

### ALG-03 区分空集、非空交集与可表示性

交集取两个类型共同允许的值。`A ∩ Never` 为空，若 `B` 包含 `A` 则 `A ∩ B` 等价于 `A`。交换顺序不影响交叠结论。处理联合时必须检查全部候选对，不能因已有一个可表达分支就丢掉另一处交叠。

| 查询结果 | 可以断定什么 | 使用限制 |
| --- | --- | --- |
| 空 | 没有共同成员 | 可用 `Never` 表示 |
| 可精确表示的非空交集 | 存在公共值，且有精确结果类型 | 可供后续类型运算使用 |
| 已知有交叠，当前无法精确表示 | 存在公共值 | 可回答是否交叠，不应静默返回空集或声称某个子集即为完整结果 |

这里的对象比较限于没有自定义相等运算的普通表。判断两张表是否可能是同一个对象，知道它们有公共值就够了。`Interface {x=Integer}` 与 `Interface {y=String}` 可以同时指向 `{x=1, y="a"}`，因此比较可返回布尔值。`Integer` 与 `String` 的相等比较恒假。数值之间还要服从 [Lua 数值相等](01-basic.md)，不能仅靠类型身份折叠。

**实现观测**　内部 G08、G09、G17 已验证三种交集结果和联合分支聚合。[表达式检查](../../thlua/stack/InstStack.thlua) 的 `META_EQ_NE` 仍请求精确交集，两个方向都产生内部诊断，擦除后执行均打印 `true`。详见[比较正序](../../test/cases/conformance/algebra/common_value.thlua)、[反序](../../test/cases/conformance/algebra/common_value_reverse.thlua)与[不相交反例](../../test/cases/conformance/algebra/disjoint_reject.thlua)。

**函数反例**　[共同函数](../../test/cases/conformance/algebra/function_witness.thlua)接受任意数值并始终返回整数 1，因而既满足 `Fn(Integer):Ret(Integer)`，也满足 `Fn(Number):Ret(Number)`。分别按这两个签名接收同一个函数再判断相等，当前检查器允许将结果声明为恒假，运行时却打印 `true`。[STR-04](operations/10-algebraic-laws.md#str-04-互不可比签名的共同函数)直接核验两个方向的交集与交叠。[另一组签名](../../test/cases/conformance/algebra/function_disjoint_inputs.thlua)分别接收整数和字符串，接受两者联合的函数依然能满足两侧。参见[共同值与精确交集的区别](operations/function-intersections.md)。

**留待后续**　递归求解尚未得到结果与已经证明存在交叠是不同情形。递归假设、等待和增量缓存何时失效，暂不由本章规定。
