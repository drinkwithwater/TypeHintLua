# Union · 联合

**结果**　`Union(T₁, …, Tₙ)` 表示满足至少一个输入分支的所有值。空输入得到 Never。输入是同一环境下的类型，顺序、嵌套和重复不应改变最终值域。结果可以是原子，也可以保留多个分支。

## 如何判断答案恰好正确

联合 U 是所有输入的最小上界。必须同时满足两个方向。

- 每个输入 `Tᵢ <: U`，不能遗漏成员。
- 若某个类型 V 覆盖每个输入，则 `U <: V`，不能为了方便表示而任意扩大值域。

例如 `Union(Literal(1), Literal(2))` 接受 1 和 2，却不能接受 3。只检查两个正例会让错误的 Integer 结果也通过。反过来，`Union(Integer, Literal(1))` 可以化为 Integer，因为 Integer 本来就允许 1。

## 规范化与性质

对已定型、无额外副作用的输入，用[语义等价](02-equivalence.md)比较下列结果。用 `∪` 表示联合。

| 性质 | 约束 |
| --- | --- |
| 交换与结合 | `A ∪ B ≡ B ∪ A`，`(A ∪ B) ∪ C ≡ A ∪ (B ∪ C)` |
| 幂等与上下界 | `A ∪ A ≡ A`，`A ∪ Never ≡ A`，`A ∪ Any ≡ Any` |
| 吸收 | 若 `A <: B`，则 `A ∪ B ≡ B` |
| 单调 | 若 `A <: B`，则 `A ∪ C <: B ∪ C` |

重排已经得到的类型，与重排构造它们的任意 Lua 提示程序不同。后者可能依赖可变环境。比较构造顺序时要固定各分支定义和后续查询，避免同时改变查询方向或预热历史。

## 当前实现与反例

[FrozenTypeSet](../../../thlua/type/FrozenTypeSet.thlua) 保留身份成员，[TypeCollection](../../../thlua/type/TypeCollection.thlua) 做语义化简。两份不同的成员快照可以得到同一结果。两个接口即使能被同一张表满足，也可能互不包含。只凭有交叠不能删掉其中任一分支。见 [G04](../../../test/internal/probes/04_set_identity_vs_union.lua)、[G12](../../../test/internal/probes/12_union_laws_guard.lua)和[接口联合](../../../test/cases/conformance/objects/interface_union_overlap.thlua)。

已知 [ALG-02](../03-algebra.md) 展示了类别齐全却仍有遗漏的值域。数值只选 1，字符串只选 `"x"`，再加入其他真值类别和 False，不能据此接受 2 和 `"y"`。[两条非成员赋值](../../../test/cases/conformance/algebra/categories_false.thlua)当前都被误接收。删除 False 后，[另一输入](../../../test/cases/conformance/algebra/sparse_categories.thlua)会得到内部错误诊断。后一个故障不能作为前一个漏报的缩减结果。

## 等待与复用

成员集合已知时，可以读取稳定的身份信息。语义化简仍可能需要等待结构关系完成。此时应区分原始成员快照与最终联合。重复查询仅复用管理器内已发布且依赖稳定的结果。比较跨会话的答案看语义，不要求对象编号相同。参见[就绪与等待](09-resolution.md)。

对同一构造器继续添加成员，旧快照及其结果应保持不变，新快照须按新成员求值。参见[原子起步的 G01](../../../test/internal/probes/01_stale_atom_result.lua)、[联合起步的 G02](../../../test/internal/probes/02_stale_union_result.lua)和[快照隔离 G03](../../../test/internal/probes/03_frozen_members_escape.lua)。[G06](../../../test/internal/probes/06_intern_hit_allocation.lua) 还验证驻留命中时没有新建冻结快照。这是具体实现的分配约束，不能用来判断联合的值域是否正确。
