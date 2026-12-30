# 实例的结构关系、权限与完整元组

GEN-05 与 GEN-06 都从已代入的结构出发。先确定本次具体字段或签名，再问是否满足某种使用要求。未解析的实参和构造失败的实例不能当作空集参与这些运算。

## GEN-05　替换后逐位置检查

取 `I=Integer`、`N=Number`、`S=String`。记 `C(A) → C(B)` 为源实例满足目标实例的普通结构要求。这里的箭头只讨论下列已定型单槽结构。表中末列按三种实参的九个有序对统计成立数。

| 上下文 C(T) | 判断 A → B 时的要求 | I → N | N → I | 成立 |
| --- | --- | --- | --- | ---: |
| `Interface {value=T}` | 从源读到的值都能按 B 使用 | 是 | 否 | 4 |
| `Struct {value=T}` | 读出 A 满足 B，写入 B 满足 A | 否 | 否 | 3 |
| `Fn(T):Ret()` | 每个允许传入的 B 都满足 A | 否 | 是 | 4 |
| `Fn():Ret(T)` | 每个结果 A 都满足 B | 是 | 否 | 4 |
| `Fn(T):Ret(T)` | 形参和结果两项同时成立 | 否 | 否 | 3 |
| `Interface {value=String}` | 模板忽略 T，两个字段要求相同 | 是 | 是 | 9 |

`1.5` 是 N 到 I 读取失败、I 到 N 写入或传参失败的见证。`"ok"` 与 `1` 分别区分字符串和整数。双向成立给出该范围内的语义等价。对象身份另由 [INST-08](05-state.md) 记录。是否允许赋值还取决于语境、授权和显式转换，见[赋值规则](../operations/04-assignability.md)。

### 权限的三个问题

1. **当前值能否读出。** [只读扩大](../../../test/cases/conformance/generics/view_read.thlua)可以把整数字段当数值读。直接[扩大可写字段](../../../test/cases/conformance/generics/view_write.thlua)会允许写入小数，当前检查器拒绝。
2. **本次写入由谁授权。** 持有 `Read(Cell)` 可以[修改 Cell 的可写内容](../../../test/cases/conformance/generics/view_child.thlua)。不能据此[替换父对象的字段](../../../test/cases/conformance/generics/view_replace.thlua)，可空也不授予[删除权](../../../test/cases/conformance/generics/view_remove.thlua)。后两例检查器均未报告错误。
3. **所有允许的操作能否共存。** 两个可写视图即使都能读取初值 1，若一边允许写 1.5，另一边承诺读到整数，便不能同时保证两者。经[反向转换](../../../test/cases/conformance/generics/view_cast.thlua)从只读视图取回写权限仍需证明。实测零诊断，整数别名读到 1.5。[显式跳过](../../../test/cases/conformance/generics/view_unchecked.thlua)可绕过证明，不能据其运行结果宣称转换安全。

### 为什么不包含也可能有交叠

`Fn(Integer):Ret()` 和 `Fn(String):Ret()` 都允许忽略参数、正常返回零项的同一函数。`Fn(Integer):Ret(Integer)` 和 `Fn(Number):Ret(Number)` 都允许原样返回参数的同一函数，即使二者不互相包含。两个见证都不依赖异常或无限循环。证明存在共同值后，仍不能用其中一个见证代表整个交集。

[INST-05 模型](../../../test/properties/inst_relations.py)用三种类型的独立集合及上述位置义务推导两个方向。报告的 `lr` 表示左边包含右边，即右实例可满足左实例。`rl` 反之。[探针](../../../test/properties/inst_relations.lua)读取左右实例及直接构造的字段或签名，再查两向的包含、联合及适用时的交集，最后重查包含。54 个候选各五项，共 270 项。

- 若一方包含另一方，联合按较宽一方核对，交集按较窄一方核对。互不包含时核对联合保留两项。只读的不相交值域没有共同读值。两种不等价的可写槽在这个有限域中无法维持双方保证。
- 50 对有交集判据。只依赖参数的四个不可比有序对和混合位置的六个不等价有序对，各在两个方向上均有共同函数。实测共 20 项把交叠判假、返回空交集 Never。当前表示下，预期记录 `overlap` 和无精确载荷。若将来能构造精确交集，须先核实它恰好覆盖全部共同成员，再更新表示断言。参照非泛型 [STR-04](../operations/10-algebraic-laws.md) 与递归 [GRAPH-08](../recursive/05-signatures.md)。
- 对零参数、正常结果互斥的四个有序对，若允许永不正常返回，两个承诺可能同时成立。若另有保证正常返回的要求，才可据结果冲突排除共同实现。效果语义待定，本组仍检查构造、包含、联合和重复查询。这四对不属于执行受阻。

## GEN-06　先代入每一支，再比较完整序列

[INST-06](../../../test/properties/inst_tuples.py)用 `$` 作为固定数据中的局部位置标记。Python 先按左右各自的实参替换，再交给[元组模型](../../../test/properties/tuple_model.py)。[Lua 观测](../../../test/properties/tuples.lua)接收替换前的数据，有标记的一侧经 `Pfn` 和 `noCtxCastPoly` 显式实例化，另一侧可直接写出具体签名。所有样本的普通形参均为空。读取完整分支后分别查询形参、返回和整个函数。表中多个完整序列择一，`S*` 表示零至多个字符串。

| 样本 | 左、右实例代入后的对照 | 预期与实测 |
| --- | --- | --- |
| lookup | 左为 `(False)` 或 `(I,S)`，右次序相反 | 两向均成立。两支项数不同 |
| label | 左为 `(True,I)` 或 `(False,S)`，右将成功载荷改为 S | 两向均不成立。不能把失败分支的 S 挪到成功分支 |
| variable | 左 `(I,S*)`，右 `(I,S,S)` | 仅左包含右 |
| explicit | 左 `(I,OrNil(S))`，右 `(I,Nil)` | 仅左包含右。尾项确实存在 |
| missing | 与上一行相同的左边，右 `(I)` | 应双向均否。实测左错误地包含右 |
| cover | 左 `(True,I)` 或 `(False,I)`，右 `(Boolean,I)` | 两向均应成立。实测左未能共同覆盖右 |
| before | 左 `(I)` 或 `(True,S)`，右 `(I)` | 仅左包含右。构造成功 |
| merge | 将 before 的 True 实参改为 I | 首项相同但长度不同，应可构造。左侧构造失败 |
| shared | 左 `(Boolean)` 或 `(True,I)`，右 `(False)` | 首项部分重合，应可构造。左侧构造失败 |

每份计划左右构造各一次和两次有向比较。最后两份各少两个查询，合计计划 36 项、执行 32 项，其中 4 项不符、另有 4 项受阻。回放必须核对相应构造的预期形状及具体错误，每份失败样本只能扣除这两个查询。把受阻查询记成一次返回 False 或直接补足执行数都会被拒绝。

[缺位](../../../test/cases/conformance/generics/result_missing.thlua)、[共同覆盖](../../../test/cases/conformance/generics/result_split.thlua)、[首项合并](../../../test/cases/conformance/generics/result_merge.thlua)在真实程序中重现。这三种表现也见于[普通元组](../tuples/README.md)及[递归载荷](../recursive/08-composition-tests.md)。这组证据能定位失败阶段，尚不能归因于泛型替换算法。
