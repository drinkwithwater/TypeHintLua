# Intersection · 交集

**问题与结果**　`Intersection(A, B)` 取同时满足 A 和 B 的值。在[确定的解释环境](00-foundations.md)中，精确结果 I 必须满足 `I <: A` 和 `I <: B`，并且每个同时满足两边的类型也必须是 I 的子类型。在能表达全部所需约束的域中，这就是最大下界。检查几个可命名下界只能验证它们没有被漏掉。若存在共同实现无法用单独的签名描述，还需逐值说明 I 为何覆盖它们。参见[函数交集与共同函数](function-intersections.md)。

## 结果协议

| 已完成的结果 | 含义 | 当前 `getType()` |
| --- | --- | --- |
| `empty` | 已证明没有共同成员 | `Never` |
| `exact` | 已证明非空且有精确结果类型 | 该类型 |
| `overlap` | 已证明非空，但没有得到可表示的精确结果 | `false` |

数学上的空集也有精确表示，这里的 `exact` 专指非空。尚未确定是否存在共同值时，三项都不能填写。若依赖未就绪，按[解析协议](09-resolution.md)处理。若只是测试模型缺少独立答案，则报告验证范围不足。

## 推导与反例

整数和字符串没有共同成员。Integer 与数值单值 `Literal(1)` 的交集精确等于该单值。令 X 为 `Interface {x=Integer}`，Y 为 `Interface {y=String}`。一张同时含两个字段的表满足两边，因此不能返回空。当前通用交集查询对这两个接口给出 `overlap`。若将来能够给出精确类型并证明其覆盖全部共同值，语义上可以接受更精确的结果。当前 API 的具体回归预期需要相应复核。

再看 `Union(X, Nil)` 和 `Union(Y, Nil)`。两个 nil 分支有精确交集，两个接口还可能指向同一张表。只返回 Nil 会漏掉后者。一般地，对两个联合求交需要涵盖每一对分支的贡献。只有证明剩余贡献为空或已被准确覆盖，才可省略这些贡献。任一尚未覆盖的非空部分无法精确表达时，整体仍然没有精确结果。

## 性质与依赖

数学交集对称、结合、幂等，对联合满足分配律。若 `A <: B`，则 `A ∩ B ≡ A`。与 Never 求交得到 Never，与 Any 求交保留原类型。检验两条表达式返回的**具体类型**时，每条路径所需的中间结果都必须有精确表示，包括可用 Never 表示的空集。涉及 `overlap` 时可以继续检查[存在性](07-overlap.md)，不能把 `false` 作为下一步的类型实参。

[IntersectionResult](../../../thlua/type/IntersectionResult.thlua) 维护三种已完成结果。[BaseReadyType:intersectResult](../../../thlua/type/basic/BaseReadyType.thlua) 先做包含化简，再聚合原子对。`safeIntersect` 在 `overlap` 时返回 false，`checkedIntersect` 则抛错。见 [G08](../../../test/internal/probes/08_intersection_protocol.lua)、[G09](../../../test/internal/probes/09_union_intersection_drops_overlap.lua)、[G17](../../../test/internal/probes/17_intersection_algebra.lua)。

复用时要保留结果类别。已知相交可以回答存在性问题，不能复原精确类型。类型相互包含时，两种查询顺序可能选中不同的等价代表。交换操作数只要求结果值域一致。当前没有为任意两个函数签名、递归结构或元表约束提供通用精确交集构造。
