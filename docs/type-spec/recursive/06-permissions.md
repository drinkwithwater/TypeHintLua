# 递归对象的共同读取与写入保证

设一张普通 Lua 表的 value 是 1，next 指回自身。把它交给一个只读数值视图，同时保留原来的可写整数引用，两个别名都可以读到整数。若把两端的权限交换，让数值一侧可写、整数一侧只读，原来的表仍能通过初始读取。此时写入 1.5 就会破坏另一端的整数保证。改变答案的是获准的操作。

## 同一张表上的四个判断

| 要判断什么 | 足以支持结论的证据 |
| --- | --- |
| 当前内容是否满足两个读取要求 | 从两边的根检查同一张表的当前字段和可达后继。每个“表、要求”对均须验证 |
| 可以从 S 取得 T 视图吗 | S 支持 T 的全部读取和允许的操作。T 能写时，S 也要授权，且 T 允许的每种写入都保护 S |
| 两种契约能够长期共存吗 | 存在一种合法的共同状态，允许任一侧按自身契约操作，仍维持双方保证。反驳时须排除所有可能的共同状态 |
| 两个 Lua 表引用可能相等吗 | 在没有元表的对照中，两者指向同一张表即可。另查到达该状态的程序是否通过静态检查 |

[REC-04、REC-05](../06-recursive.md) 与 [OBJ-02](../04-objects.md) 合用时，[Overlap](../operations/07-overlap.md) 中“同时符合”的要求包括获准的用法。能给出一张满足两个读约束的表，对两个纯只读链就足够了。涉及可写位置时还要检查第三行。未经证明的权限提升、被拒绝的程序以及 `@?` 都可能在擦除后生成同一张表，不能由它们的输出推出两个契约相容。也不能单凭没找到共同契约，给含不安全断言的 Lua 表比较断言恒假。

## 四种视图的有序对

沿用[组合规则](03-composition.md)中的可写整数链 Wᵢ、可写数值链 Wₙ。对应的只读链记为 Rᵢ、Rₙ。四种链的 next 均可缺失，存在时指向与自身相同的类型。下表**行是源，列是目标**。每格先给出能否从源取得目标，再给出它们能否作为同一张表的两份契约共存。

| 源到目标 | Wᵢ | Wₙ | Rᵢ | Rₙ |
| --- | --- | --- | --- | --- |
| Wᵢ | 可取、共存 | 不可取、冲突 | 可取、共存 | 可取、共存 |
| Wₙ | 不可取、冲突 | 可取、共存 | 不可取、冲突 | 可取、共存 |
| Rᵢ | 不可取、共存 | 不可取、冲突 | 可取、共存 | 可取、共存 |
| Rₙ | 不可取、共存 | 不可取、共存 | 不可取、共存 | 可取、共存 |

- 16 格都有初始读取见证。8 格可以取得目标视图。Rₙ 不能给出 Wᵢ 的写权限，反过来 Wᵢ 可以提供 Rₙ 的读取保证。两者可以从同一条 Wᵢ 链取得，故能共存。
- 12 格可共存。剩下四格都是 Wₙ 与 Wᵢ 或 Rᵢ 的两个排列。无论两边原先读到哪个整数，Wₙ 都有权在根写入 1.5，另一边随后读取就违反整数保证。Wₙ 与 Rᵢ 是混合权限下互不可比的反例，判定冲突有这一步允许的写入作证。
- [GRAPH-09](../../../test/properties/graph_permissions.py) 的编号如 `Wi-Rn` 按左、右排列。报告中的 `rl` 表示右侧包含左侧，正好对应表中该格的取视图方向。`lr` 表示转置格。`joint` 是共存结论，`readWitness` 是初始值图，`conflicts` 记下可破坏对方承诺的写者及受影响的读取路径。

## 什么时候可以从局部写入推出整体结论

限于两条已定型的普通链，每一侧各自全程只读或全程可写。每个节点有数值字段 value 和必填或可空的 next。value 为 Integer 或 Number。每一步的非空后继只有一种要求。没有元表、动态索引、节点身份要求或其他可写别名的额外约束。

1. 沿 next 同步走过双方的节点，直至同一对再次出现。某一侧可读出小数而对方只能读整数，或一侧允许缺少 next 而另一侧必填，就记录第一次这样的差别。两种差别分别有 1.5 和删除键作证。可空边即使能省略，也要考虑它实际存在的状态。
2. 判断能否取得视图时，先检查读出方向。目标可写还要核实来源有写权限，并对各个可写位置反向检查。目标允许把某段后继替换为源无法接受的链，就不能建立这种别名。
3. 判断能否共存时，先按两侧周期的最小公倍数建立一圈表，各 value 取 1。这个构造避免让同一个可写位置承担周期中两个不同的角色。对每一侧实际拥有的写权限，逐个位置检查它允许写入的值或后继都符合另一侧的读取保证。若双方均可写，对应位置就要满足两个方向的要求。只读一侧没有反向写义务。
4. 这些条件成立时，初始环提供共同状态。一次合法写入只改变对应位置。value 的新值同时满足两端，删除只能发生在两端都允许省略的位置，换入的合法后继继续满足前述后继要求。只要参与操作的别名本身均合法，这组保证可逐步保持。这里的论证不依赖某一次写入恰好安全。

**深处才有差别时如何证明冲突。** `replace-conflict` 的可写链按 Integer、Integer、Number 三层循环，对侧始终只读 Integer。即使初始两端都没有 next，写者也能在根换入一段全新的合法后继，让 `next.next.value` 为 1.5。该操作不依赖旧后继是否存在，也不需要从观察者取得权限。每个可能的起始表都无法阻止这次获准的写入，因而排除了共同契约。换成只读 Number 后，`replace-ok` 可共存。只换入全为 1 的链，在两例中都不会暴露这个差别。

**删除和替换分别验证。** `delete-conflict` 中可写方允许删除 next，只读方要求它存在。`delete-ok` 只放宽后者。`delete-forbidden` 让写者自己要求必填，擦除后虽然仍能删键，但该操作不获准，不能用它否证共存。`mutable-edge` 让两端都可写，保留一侧必填的冲突。

**互不包含也可能共存。** `read-cross` 的只读整数链允许 next 缺失，另一条只读数值链每层都要求 next。短表和小数分别反驳一个包含方向，整数环却能满足双方，因而可以确认交叠。对字段集合不同、授权随节点改变、后继可选多种类型等更广的情形，若上面两种依据都缺失，应保留未决。不能套用“互不包含就判空”的捷径。

## 表身份和获准操作的独立观测

[表操作脚本](../../../test/properties/graph_permissions.lua)对每条轨迹重新分配 Lua 表，记录写入前后的表编号、字段值、保存的旧后继、根是否相等以及实际接收写入的表。`same` 和 `copy` 只改变第二个引用指向的根。`child-identity` 的 `shared` 和 `separate` 都有两个不同的根，只改变两个根的 next 是否指向同一个子表。经左侧后继写入 1.5，只有共享的那一例使右侧 `next.value` 从整数变成浮点数。

`histories` 中的 `permitted` 只表示写者自己的契约是否准许这一步，`broken` 分别给出写后读到的第一个违规位置。即使此前静态检查已阻止建立别名，普通 Lua 仍可执行这项实验。成对观察能解释危险，不能由脚本运行成功推断检查器已实施权限保护。

[类型对象脚本](../../../test/properties/graphs.lua)独立核对双向包含、交叠、交集载荷和关系发布。当前 [Struct](../../../thlua/type/object/Struct.thlua) 会对照两个方向的字段要求。[TypeRelation](../../../thlua/type/TypeRelation.thlua) 在两向均不包含时只对两个接口另求交叠。GRAPH-09 对混合权限的否定答案用允许的写入独立论证。更宽的混合对象尚无通用结论。

## 从程序定位首次违规

| 对照程序 | 目标及当前观测 |
| --- | --- |
| [cycle_equal](../../../test/cases/conformance/recursive/cycle_equal.thlua) | 可写整数链赋给只读数值链合法，比较通过。运行时视图与原表相同，next 也指回自身 |
| [child_write](../../../test/cases/conformance/recursive/child_write.thlua)、[child_remove](../../../test/cases/conformance/recursive/child_remove.thlua)、[child_replace](../../../test/cases/conformance/recursive/child_replace.thlua) | 建立只读视图均合法。前两例通过后继操作，第三例直接替换根的 next。第 6 行的接收者只读，三次写入均应被拒，当前均漏报。执行后分别读到 1.5、缺失的 next 和含 1.5 的新后继。删除即使没有破坏可空性也缺少授权 |
| [children_shared](../../../test/cases/conformance/recursive/children_shared.thlua)、[children_copied](../../../test/cases/conformance/recursive/children_copied.thlua) | 外层接口只读，内部 Cell 可写，两个程序都通过。左边写入 2 后，共享子表的右边读到 2，独立副本仍读到 1 |
| [via_reverse](../../../test/cases/conformance/recursive/via_reverse.thlua)、[via_unchecked](../../../test/cases/conformance/recursive/via_unchecked.thlua) | `@>` 没有取得写权限的证明，应在第 5 行拒绝转换，当前漏报。`@?` 明确跳过检查，程序通过。两条运行路径都可令原整数引用读到浮点数 |
| [via_raw](../../../test/cases/conformance/recursive/via_raw.thlua) 与 [readonly_write](../../../test/cases/conformance/recursive/readonly_write.thlua) | `rawset` 已报只读错误，普通索引漏报。前者走 [Interface:native_rawset](../../../thlua/type/object/Interface.thlua)，后者走 [TypedObject:meta_set](../../../thlua/type/object/TypedObject.thlua)。擦除后都能改变原表 |
| [method_read](../../../test/cases/conformance/recursive/method_read.thlua)、[method_write](../../../test/cases/conformance/recursive/method_write.thlua) | 前者的源方法允许只读参数，可以服务传入可写链的目标。后者要求可写参数，目标却可传只读链，故应在第 6 行拒绝方法所在视图的赋值。检查结果均符合。两例实际调用都返回 1，不能由函数体恰好没写入来取消签名的要求 |

## 复核范围

```sh
python test.py --properties --filter GRAPH-09
python test.py --no-build --spec-strict --filter REC-05
python -m unittest discover -s test/properties -t test -p test_graph_permissions.py
```

两种构建的 GRAPH-09 都完成 1,048 项断言。16 个矩阵格和 8 个专项输入分别在八种环境核对一次构造与四次关系查询，合计 960 项。另有 88 条 Lua 表操作轨迹。许可和冲突的独立推导不重复计入实测数。程序诊断另在[语言清单](../../../test/cases/manifest.json)和[已知差异](../../../test/baselines/gaps.json)核对。

[自测](../../../test/properties/test_graph_permissions.py)篡改权限方向、子表身份、重复查询和输入路径。缩减只移除完整样本，保留同一对的全部操作、共享与复制的对照、双向查询及重复时才出现的失败。这里没有穷举任意可变堆、任意方法副作用，也没有验证跨语句的别名收窄失效。
