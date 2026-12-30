# 递归泛型实例与有界观察

[GEN-07](../07-generics.md) 先问递归引用是否能落到一组有限的实例上，再问每个实例是否可以先给出外层结构。两者缺一不可。下面两个模板的实参在第一次递归时都没有变化。

```lua
(@let.Node = Template(function(T)
	return Interface {value=T, next=OrNil(let.Node(T))}
end))
(@let.Bad = Template(function(T) return let.Bad(T) end))
```

Node 可以先给出有两个字段的只读接口，稍后再确定非空 next 所指的类型。Bad 为了交付结果，要求同一个尚未完成的实例先交付结果。即使已为它登记了任务，也没有可交付的外层结构。按[即时构造依赖](../recursive/01-model.md)应拒绝这一循环。next 可空使空后继成为合法的值，**可延后检查字段**才是声明能够成立的依据。

## 从有序实参得到有限结构

为每个实例记录所属模板、稳定环境和有序的实参列表。在这里，实参均为同一管理器内的已知基础类型。沿引用边用当前实参替换对应形参，得到下一份列表。再次遇到同一要求时连回已有节点，同时保留其他字段和调用义务。不能只凭模板名相同就停止。

```lua
(@let.Flip = Template(function(A, B)
	return Interface {value=A, next=OrNil(let.Flip(B, A))}
end))
```

| 起始实例 | 非空 next 对应的实例 | 首次重复和展开对照 |
| --- | --- | --- |
| Node(Integer) | Node(Integer) | 一步回根。[与手写整数链双向赋值](../../../test/cases/conformance/generics/rec_node.thlua) |
| Flip(Integer, Integer) | Flip(Integer, Integer) | 一步回根。[同样可以按整数链使用](../../../test/cases/conformance/generics/rec_flip_same.thlua) |
| Flip(Integer, String) | Flip(String, Integer) | 再走一步回到根。[沿三张表读出 1、two、3](../../../test/cases/conformance/generics/rec_flip.thlua) |

最后一行与纯整数链的根字段相同，但 `next.value` 可以是字符串。把[这条交替链交给整数链视图](../../../test/cases/conformance/generics/rec_flip_conflict.thlua)应在赋值处失败。双方仍可共用一张只有整数 value 的短表。否定包含不能直接否定交叠。

比较规则只要求展开后的使用条件得到满足。实际使用几个中间对象、如何给实例编号及是否复用某个包装都属于实现观测。特别地，以上对有序实参的判据限定在稳定、无额外可变捕获的样本。不能把任意两个语义等价实参直接折叠为同一个任务。

## 展开后沿用第 06 章

[INST-07 的参考模型](../../../test/properties/inst_recursive.py)沿有序实参生成实例图，另由输入指定手写展开图。只读或可写链用[记录模型](../../../test/properties/graph_model.py)核对两个方向。若签名指回记录，改用[有向签名模型](../../../test/properties/graph_signatures.py)联立正反向义务。每个样本的 `forward` 表示模板实例满足手写展开的要求，`reverse` 表示反向。下表只改变回边经过的位置，模板一侧的 value 要求 Integer，手写一侧要求 Number。Self 是所属记录的简写。

| 字段与权限 | forward | reverse | 决定条件 |
| --- | --- | --- | --- |
| 只读链，可空 next | 是 | 否 | 读到的整数满足数值要求，小数却不满足整数要求 |
| 可写链，可空 next | 否 | 否 | 正向会放宽写入，反向可能读到小数 |
| 只读 apply 为 `Fn():Ret(Self)` | 是 | 否 | 结果保持方向 |
| 只读 apply 为 `Fn(Self):Ret()` | 否 | 否 | 形参要求反向包含，较宽一侧允许带小数的输入 |
| 只读 apply 为 `Fn(Self):Ret(Self)` | 否 | 否 | 结果再次命中原方向，仍需证明形参引出的反向要求 |

[合法写入](../../../test/cases/conformance/generics/rec_cell.thlua)通过整数链的自指后继把值改为 2。[换成可写数值链](../../../test/cases/conformance/generics/rec_cell_conflict.thlua)应在建立别名处被拒绝。擦除后的同一写入路径可以让整数引用读到 1.5，解释了[写权限](../recursive/06-permissions.md)要求的必要性。

再把实例放进 `Fn(Boolean):Ret(True, T):Ret(False, String)` 的第二个返回位置。两个分支的数量相同，标签互斥，失败分支固定，因此两向比较各自取决于成功分支的完整载荷。[检查通过的程序](../../../test/cases/conformance/generics/rec_tag.thlua)使用混合方向的 Loop(Integer)。[只改变目标的成功载荷](../../../test/cases/conformance/generics/rec_tag_conflict.thlua)为 Loop(Number) 就应被拒绝。两例擦除后都执行成功和失败两条分支。它们不能验证被首项重叠检查提前阻止的那些比较，详见[元组规则](../tuples/02-operations.md)。

## 不能把新的包装当成新的结构

[TemplateCom](../../../thlua/space/TemplateCom.thlua) 为请求先分配异步类型组件，按 [TupleBuilder](../../../thlua/tuple/TupleBuilder.thlua) 提供的未等待实参标识查找先前登记的结果。相同的最终类型可能经不同的组件传入下一层。以下实验将包装身份与实际字段深度分开观察。为避免无界展开，直接在[固定 Lua 探针](../../../test/properties/inst_recursive.lua)里限制递归请求，没有提交不设上限的程序。

设 Id(T) 为返回原实参的模板，Box(T) 为返回只读 `{item=T}` 的模板。从 Integer 开始，记录每一层的 value，非空 next 在前一种实验中递归请求 Node(Id(T))，后一种请求 Grow(Box(T))。每个节点只请求一个后继，第四次外层回调省略 next。这里的 Node 是加上实参变换和停止条件的对照模板。

| 实验 | 外层回调 / 辅助回调 | 外层实参身份数 / 辅助结果包装数 | 沿 value.item 到达 Integer 所需步数 |
| --- | ---: | ---: | --- |
| `wrapped` · Id | 4 / 3 | 4 / 3 | 0、0、0、0 |
| `growing` · Box | 4 / 3 | 4 / 3 | 0、1、2、3 |

两种构建下，两条路径都读回 4 个不同的外层记录。前者虽然不断收到新包装，观察到的载荷始终是 Integer。后者每次确实增加一层必填 item。只数创建的对象无法区分这两种情形。只比较模板名又会漏掉后一种变化。

**实验边界**　每条前缀最多构造 4 个外层记录和 3 个辅助记录，向下读取最多 4 个外层位置和 3 层 item。遇到已有回边可沿它继续读取剩余位置。`trace.stop` 记录本次是到达人工边界还是已见回边，`depths` 单独核对实际结构。`limit` 只表示探针主动结束这一段构造。它不能推出未加保护的模板必然发散、应当报错、等价于 Never 或已经求得完整实例。若以后优化包装复用，应重新审查轨迹预期，保留独立的载荷判据。这里不规定一般模板增长的终止算法。

## 观测、计数与复现

- 12 个有限实例样本各 7 项。分别回读模板图和不用模板构造的手写图，再查正向包含、反向包含、两向带标签返回、重复实例化后的两向关系，以及回调数与已解析根对象身份。图回读包括字段、可空性或参数和返回位置及回边目标。`reuse` 按当前实现精确核对回调次数与根对象复用。它属于实现回归，语义等价的展开可以有不同身份。
- [Bad(Integer)](../../../test/cases/conformance/generics/rec_immediate.thlua) 在源程序的第 2 行报告 `recursive build type`，擦除后仍可输出 1。内部 `immediate` 单列循环错误、回调次数和未发布状态，共 3 项。当前观察到一次回调，成员集合与最终类型均未发布。未发布本身不能证明原请求已经恢复，见[失败传播](../recursive/07-recovery.md)。
- 两个前缀各核对载荷深度和独立轨迹，共 4 项。每次探针调用的子进程限时 30 秒，回放数据不能提高固定上限。超时、回调越界、缺少观察或读取到悬空边属于实验错误，不能按构造环登记。[专项审查](08-orbits.md)将十二项 `reuse`、一次即时环回调计数和两项前缀轨迹共十五项单独标记，继续检查原始结果。
- debug 与 release 各完成 `12 × 7 + 3 + 2 × 2 = 91` 项，均符合预期。9 份源程序另核对完整诊断、加载与运行，其中 5 份应通过、4 份应拒绝。`evidence.proofs` 给出有限样本的两向判据与失败路径，`evidence.stages` 列出每个样本应观察的阶段。
- [测试器自测](../../../test/properties/test_inst_recursive.py)注入方向反转、回边错误、漏读第二项、伪造发布、前缀截断和重复查询故障。每次只缩掉其他完整样本，保留同一样本的有序实参、展开、全部查询和失败组合。

```sh
python test.py --filter GEN-07
python test.py --no-build --properties --filter INST-07
python test.py --release --properties --filter INST-07 --spec-strict
python -m unittest discover -s test/properties -t test -p test_inst_recursive.py
```
