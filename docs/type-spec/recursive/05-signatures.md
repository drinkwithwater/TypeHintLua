# 经过函数签名的递归比较

设 X 和 Y 都是只读接口。X 的 value 要求 Integer，Y 的 value 要求 Number。给两者各加一个 apply 字段，让签名指回所属接口。**只把回边从返回值移到形参，就会改变整张记录能否赋值。**

下表用 T 表示字段所属的 X 或 Y。`X <: Y` 表示 X 可以提供 Y 要求的全部读取和调用。

| apply 的类型 | `X <: Y` | `Y <: X` | 决定方向的条件与程序 |
| --- | --- | --- | --- |
| `Fn():Ret(T)` | 是 | 否 | 返回位置保持方向。继续读取返回的 X 仍可得到整数。[正向调用](../../../test/cases/conformance/recursive/cycle_pos.thlua) |
| `Fn(T):Ret()` | 否 | 否 | Y 的调用者可以给 apply 传入 value 为 1.5 的 Y，接受 X 的函数没有承诺能处理它。[负位置](../../../test/cases/conformance/recursive/cycle_neg.thlua) |
| `Fn(T):Ret(T)` | 否 | 否 | 参数要求反向，结果要求正向。两项都要满足。[混合位置](../../../test/cases/conformance/recursive/cycle_mixed.thlua) |
| `Fn(Fn(T):Ret()):Ret()` | 是 | 否 | 调用者向 apply 提供回调，apply 又向回调提供 T，两次反向恢复原方向。[双重逆变](../../../test/cases/conformance/recursive/cycle_double.thlua) |

四行的反向都可由 value 为 1.5 的 Y 反驳。若 Y 的 value 也要求 Integer，[同载荷的混合位置](../../../test/cases/conformance/recursive/cycle_same.thlua)能双向赋值。负位置本身不能作为拒绝声明或拒绝包含的理由。

## 哪些结论可以使用最大不动点

[原模型](02-relations.md)比较的后继都是只读字段。GRAPH-04、07 还会把已经查过关系的记录 A 包在 `Fn(A):Ret()` 一类签名里。此时可以先算 A 与 B 的关系，再比较包裹它们的函数。上表的记录内部直接包含签名，比较记录的过程中就要比较函数，比较函数的过程中又回到记录。

这里把[签名方向](03-composition.md)具体化为一组可验证的**结构包含义务**。采用以下前提。

- 同一环境中的有限、稳定、已就绪的只读具名记录。每个节点有 value 和 apply 两个必填字段。每对图只用表中同一种签名，T 可指向图内任一节点。混合位置的参数与结果指向同一节点。
- 固定参数、固定结果、单一返回分支、相同错误契约。参数和返回位置实际都有已知类型，没有可省略的位置、重载选择、推导变量或额外写权限。
- 每个节点都有成员。可为每个节点分配一张表，给 value 选择允许的值。需要返回 T 时让闭包返回已经分配的后继表，其他情况忽略实参并返回零项。构造闭包不需要先沿环执行调用。

令 `(s,t)` 表示源记录 s 满足目标记录 t。初始候选集 U 包含两图之间的**两个方向**，节点数为 m、n 时共有 `2mn` 项。令 s′、t′ 分别为两个 apply 指向的后继记录。

| 形状 | 保留 `(s,t)` 时，除 value 的有向包含外，还要求候选关系 R 支持 |
| --- | --- |
| ret | `(s′,t′) ∈ R` |
| param | `(t′,s′) ∈ R` |
| mixed | `(t′,s′) ∈ R` 且 `(s′,t′) ∈ R` |
| double | 先交换回调方向，再交换回调参数方向，最终要求 `(s′,t′) ∈ R` |

定义 F(R) 为 U 中满足本地读取和上表全部条件的对。若 `R ⊆ Q`，R 支持的每一项在 Q 中仍成立，所以 `F(R) ⊆ F(Q)`。这里的关键是，**交换源和目标只会产生另一个待证明的有向命题**。`(t′,s′) ∈ R` 与 `(s′,t′) ∉ R` 含义不同。

从 U 开始，同步应用 F 即得到递减序列。每个有变化的轮次至少剔除一项，至多 `2mn` 轮有删除。任何能支持自身的关系 P 满足 `P ⊆ F(P)`，由单调性它始终包含于每一轮的候选中。稳定结果本身满足所有条件，所以是这组结构规则的最大解。

这个证明解决的是已给定签名之间的有向包含。它没有把含负位置的类型定义直接当成对值集合单调的方程，也没有证明任意递归程序的终止性、函数效果、函数交集或混合可写字段的完整语义。若必须先判断某个子命题不成立才能得到上层结论，应重新论证单调性。缺少必要的依赖时按[等待协议](04-state.md)处理。

## 怎样定位反例

对于单节点 mixed，第一次剔除 `Y <: X`，因为 Number 不满足 Integer。下一次剔除 `X <: Y`，因为形参要求上一步已经失败的 `Y <: X`。结果位置再次访问 `X <: Y` 也不能挽救这个失败。

报告中的 `lr` 表示左包含右，左为 X、右为 Y 时等同于 `Y <: X`。`rl` 表示 `X <: Y`。因此 `mixed.rl.path` 是 `rl → apply → param → lr → value`。`path` 从接口开始，`fnPath` 只问根的函数签名。若两个根的 value 分别为 Integer、Number，函数却都返回等价的整数记录，两个函数可以互相包含，两个根仍只在一个方向成立。这是 `shared-result` 对照。

另外三组控制输入防止实现依赖表示或展开深度。

- `odd-equal`、`mixed-equal` 在相同载荷下改变周期。一环与二环可以等价。
- `alternating` 让两边的两节点环分别按 Integer、Number 和 Number、Integer 排列。走过一条参数边，两侧载荷大小和比较方向同时交换，正向成立。丢掉这次交换将错误拒绝。
- `deep`、`deep-negative` 的右侧第 12 个节点才出现 Number。前者走返回边，后者走参数边且最后一个节点指向自身。后者从两个方向各走 12 次和 11 次参数边才遇到相同方向的 value 冲突。不能按固定深度或只按无向节点对提前成功。

## 有共同函数仍可互不包含

GRAPH-08 的固定输入只使用 Integer 与 Number。给一张表设 `value=1`，并按形状选择下列一种函数。闭包忽略所有传入的值，从不尝试按其中某一侧独有的约束读取实参。

```lua
local common = {value=1}
common.apply = function(_) end                 -- param 或 double
-- mixed 时改成 function(_) return common end
-- ret 时改成 function() return common end
```

把这张表同时对应到两图的每个记录节点。所有 value 都接受 1。无返回的两种形状对任意合法实参都返回零项，有返回时返回同一张表，继续满足指向的节点要求。这样得到了具体的共同表和共同函数。只证明交叠，无需构造全部共同函数的精确表示。

**实现差异。** `param`、`mixed` 和 `deep-negative` 中，两向包含都正确地返回假。两侧函数与两侧记录的 `intersectSome` 却也都返回假，最终发布 `~`。在上述见证下，两种交叠均应为真，记录关系应为 `&`。[共同表比较](../../../test/cases/conformance/recursive/cycle_neg_witness.thlua)把同一张表交给两个形参，擦除后得到 true。[只把声明改为 False](../../../test/cases/conformance/recursive/cycle_neg_false.thlua)仍被检查器接受，实际结果仍为 true。后者暴露了把交叠误判为空对程序的影响。

[实现中的对象比较](../../../thlua/type/TypeRelation.thlua)在两个包含方向都失败后还会查询接口交叠。[接口](../../../thlua/type/object/Interface.thlua)逐个检查共同字段。[原子类型的默认交集](../../../thlua/type/basic/BaseAtomType.thlua)优先按身份和双向包含处理。测试分别核对包含、交叠和发布，不能从一次互不包含直接推得互斥。

## 验证范围和复现

```sh
python test.py --properties --filter GRAPH-08
python test.py --no-build --properties --spec-strict --filter GRAPH-08
python test.py --no-build --filter cycle_neg
python -m unittest discover -s test/properties -p test_graph_signatures.py -t test
```

1. [参考模型](../../../test/properties/graph_signatures.py)对 10 个固定样本共从 80 个有向候选开始，最多剔除 13 轮。[独立自测](../../../test/properties/test_graph_signatures.py)另取一至两个节点，按首次访问编号，得到 10 张图。四种形状共 400 个有序图对，逐个枚举两方向候选关系的全部子集，共 67,648 个。取所有能支持自身的子集之并，核对根的两向结论及支持对总数。这些是模型交叉检查，不计入检查器断言。
2. [Lua 观测器](../../../test/properties/graph_signatures.lua)从真实对象读回字段、固定形参、返回分支、回调和回边目标，核对错误契约。交叉改变创建次序、首查函数或记录、首次包含方向。每个样本有八种独立环境，每个环境交替查询两向各两次。记录入口先用独立的 [QueryContext](../../../thlua/type/QueryContext.thlua) 询问包含，再经公开入口核对。已有关系可被后续查询读取，只有首次查询前确认尚无已发布答案。
3. 单节点 mixed 另用新对象进入 `X <: Y` 的假设，显式交换参数与返回元组的检查次序，保留两个结果。返回边临时通过，参数失败，根仍应失败，未发布最终关系。这是受控回调，不假设 Lua 表的字段迭代顺序。
4. 每个样本每个环境核对一次构造和四次查询。构造对照包含普通 Lua 见证的返回数量和身份，适用时还核对上面的兄弟检查。每个样本再有一次交叠与发布的整体对照，共 `10 × (8 × 5 + 1) = 410` 项。交叠观测中的 32 个位置按照会话及查询顺序排列，1 表示相交，0 表示不相交，发布保留实际方向符号。三个样本的完整偏差合计为一个性质组的已知差异。
5. [函数签名](../../../thlua/type/func/TypedFunction.thlua)中的逆变与[成员接收者](../../../thlua/type/func/TypedMemberFunction.thlua)的绑定另有不同条件。对照[可满足首参的接收者](../../../test/cases/conformance/recursive/receiver.thlua)与[接收者可能提供小数](../../../test/cases/conformance/recursive/receiver_reject.thlua)，后者虽可去掉首参得到相同的调用外观，实际接收者仍须满足整数链。成员绑定由语言用例验证，不计入上述四种固定签名模型。

[GRAPH-12 生成器](../../../test/properties/graph_generated.py)还允许 String 载荷，同时改变编号和载荷，比较同一套结构包含义务。这时不同节点未必能共享整数 1，上一节的共同表证明不再普遍适用。生成组只对照包含和构造，不能由该组通过推断交叠已经正确。
