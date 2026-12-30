# 规范与当前实现的差异

前七章用 264 个规范输入核验 32 条规则。以下 54 个输入未达到目标。独立的 [Hint Space 审查](hint-space/review.md)另列 45 份输入中的 12 项语言差异，以及名字、等待、发布和程序点性质的偏差。一个问题可能同时引起误报和漏报。表中的“通过”指零诊断。点击用例可查看完整源码，`--filter` 可直接接文件名去掉扩展名后的部分。

| 规则 | 复现输入 | 目标 | 当前结果 |
| --- | --- | --- | --- |
| [BASIC-01](01-basic.md) | [numeric_equality](../../test/cases/conformance/basic/numeric_equality.thlua)、[numeric_inequality](../../test/cases/conformance/basic/numeric_inequality.thlua) | `1 == 1.0` 可赋给 True，赋给 False 时报错 | 两个判断恰好反向，实际运行打印 true |
| [ALG-02](03-algebra.md) | [sparse_categories](../../test/cases/conformance/algebra/sparse_categories.thlua) | 构造联合并赋入已有单值应通过 | 检查器以 JSON 诊断报告 `next` 收到 nil |
| [ALG-02](03-algebra.md) | [categories_false](../../test/cases/conformance/algebra/categories_false.thlua) | 加入 False 后仍须拒绝 `2` 和 `"y"`，共两条错误 | 零诊断。去掉一个类别的[对照](../../test/cases/conformance/algebra/categories_control.thlua)能正确拒绝 |
| [ALG-03](03-algebra.md) | [common_value](../../test/cases/conformance/algebra/common_value.thlua)、[common_value_reverse](../../test/cases/conformance/algebra/common_value_reverse.thlua) | 比较可指向同一表的接口应通过 | 正反方向都报告 `non-representable overlap`，擦除后均打印 true |
| [ALG-03](03-algebra.md) | [function_witness](../../test/cases/conformance/algebra/function_witness.thlua)、[function_disjoint_inputs](../../test/cases/conformance/algebra/function_disjoint_inputs.thlua) | 同一函数能满足两个签名，即使形参域不交，相等比较也不能保证恒假 | 两例均无诊断，运行时比较均为 true。STR-04 复核第一组。[可比对照](../../test/cases/conformance/algebra/function_comparable.thlua)能正确拒绝 |
| [OBJ-02](04-objects.md) | [readonly_write](../../test/cases/conformance/objects/readonly_write.thlua)、[alias_write](../../test/cases/conformance/objects/alias_write.thlua)、[写入小数](../../test/cases/conformance/objects/view_widen_write.thlua)、[删除字段](../../test/cases/conformance/objects/view_delete.thlua)、[替换子记录](../../test/cases/conformance/objects/view_nested_replace.thlua) | 五种直接写入均须报只读错误 | 均零诊断。原整数别名会读到小数或 nil。[rawset 对照](../../test/cases/conformance/objects/view_widen_rawset.thlua)能拒绝写入，[修改可写子记录](../../test/cases/conformance/objects/view_nested_modify.thlua)能通过 |
| [OBJ-04](04-objects.md) | [index_first](../../test/cases/conformance/objects/index_first.thlua) | 必填键类型冲突，比较恒假，与构造先后无关 | 先建宽索引时报告不可表示交叠，[交换构造顺序](../../test/cases/conformance/objects/field_first.thlua)后通过 |
| [FN-02](05-functions.md) | [signature_empty_as_nil](../../test/cases/conformance/functions/signature_empty_as_nil.thlua)、[signature_missing_nil](../../test/cases/conformance/functions/signature_missing_nil.thlua) | 返回数量不足的签名不能赋给要求显式可空位置的目标 | 两例均通过。[源有一个 nil 而目标为空](../../test/cases/conformance/functions/signature_nil_as_empty.thlua)则正确拒绝 |
| [FN-02](05-functions.md) | [signature_split_boolean](../../test/cases/conformance/functions/signature_split_boolean.thlua) | 目标的 True 和 False 两支可共同覆盖 Boolean | 误拒绝签名赋值。[反方向](../../test/cases/conformance/functions/signature_join_boolean.thlua)与[直接返回](../../test/cases/conformance/functions/coarse_boolean.thlua)通过 |
| [FN-03](05-functions.md) | [optional_result](../../test/cases/conformance/functions/optional_result.thlua)、[extra_nil_result](../../test/cases/conformance/functions/extra_nil_result.thlua)、[nil_as_empty](../../test/cases/conformance/functions/nil_as_empty.thlua) | 分别拒绝少一个可空位置、多一个 nil、零项声明返回一个 nil | 三例均通过，缺位读成 nil 后无法区分长度 |
| [FN-03](05-functions.md) | [parenthesized_receive](../../test/cases/conformance/functions/parenthesized_receive.thlua) | 括号调用在单值语境先取一项，第二个接收位置补 nil | 误报右值不足 |
| [FN-04](05-functions.md) | [forward_wrong_pack](../../test/cases/conformance/functions/forward_wrong_pack.thlua)、[return_nil](../../test/cases/conformance/functions/return_nil.thlua) | 拒绝字符串包传给整数包，拒绝显式 nil 作为整型返回包成员 | 均零诊断。两处约束分别发生在调用和返回 |
| [FN-05](05-functions.md) | [identical_tags](../../test/cases/conformance/functions/identical_tags.thlua)、[empty_or_nil](../../test/cases/conformance/functions/empty_or_nil.thlua)、[same_head_lengths](../../test/cases/conformance/functions/same_head_lengths.thlua)、[same_head_trace](../../test/cases/conformance/functions/same_head_trace.thlua) | 同一首项可对应多种长度或后续元素。空序列与单 nil 也可共存 | 首项独立性检查拒绝构造，后续判断无法由这些检查证实。擦除运行另测 |
| [FN-05](05-functions.md) | [repack_branches](../../test/cases/conformance/functions/repack_branches.thlua) | 短分支经两个变量重组后额外的 nil 应导致不匹配 | 漏报。运行实测短分支变成两项，[直接转发](../../test/cases/conformance/functions/forward_branches.thlua)仍为一项 |
| [REC-02](06-recursive.md) | [independent_after](../../test/cases/conformance/recursive/independent_after.thlua) | 递归联合错误与无关的赋值错误都要报告 | 只报构造环。把赋值[放在前面](../../test/cases/conformance/recursive/independent_before.thlua)就能收到两条诊断 |
| [REC-04](06-recursive.md) | [short_witness](../../test/cases/conformance/recursive/short_witness.thlua) | 两种链共享同一张没有 next 的表，比较应通过 | 误报 `non-representable overlap`。实际比较为真 |
| [REC-05](06-recursive.md) | [readonly_write](../../test/cases/conformance/recursive/readonly_write.thlua) | 拒绝经只读数值链写入小数 | 零诊断。整数别名读到浮点数 |
| [REC-05](06-recursive.md) | [cycle_neg_false](../../test/cases/conformance/recursive/cycle_neg_false.thlua) | 共同实现可以让两边为同一张表，不能承诺比较恒为 False | 零诊断，实际返回 true |
| [REC-05](06-recursive.md) | [via_reverse](../../test/cases/conformance/recursive/via_reverse.thlua) | 拒绝经 `@>` 无证明取得数值链的写权限 | 零诊断。原整数引用可读到小数 |
| [REC-05](06-recursive.md) | [child_write](../../test/cases/conformance/recursive/child_write.thlua) | 拒绝写只读后继的 value | 零诊断。写后读到 1.5 |
| [REC-05](06-recursive.md) | [child_remove](../../test/cases/conformance/recursive/child_remove.thlua) | 拒绝经只读后继删除可空的 next | 零诊断。原 next 已删除 |
| [REC-05](06-recursive.md) | [child_replace](../../test/cases/conformance/recursive/child_replace.thlua) | 拒绝替换只读视图的后继 | 零诊断。新后继含小数 |
| [REC-06](06-recursive.md) | [same_head](../../test/cases/conformance/recursive/same_head.thlua) | 允许整数首项后有零个或一个递归对象 | 首项独立性检查拒绝构造，尚未比较递归元素 |
| [REC-06](06-recursive.md) | [nullable_tail](../../test/cases/conformance/recursive/nullable_tail.thlua) | 两项中的第二项即使允许 nil，也不能缺位 | 零诊断。短分支实际只返回一项 |
| [REC-06](06-recursive.md) | [split_coverage](../../test/cases/conformance/recursive/split_coverage.thlua) | 递归尾项一致时，True 与 False 两分支可共同覆盖 Boolean | 签名赋值误报类型不匹配 |
| [GEN-03](07-generics.md) | [call_omitted](../../test/cases/conformance/generics/call_omitted.thlua) | 普通函数须显式指定用户的 T | 漏报。接受 `id(7)` |
| [GEN-03](07-generics.md) | [call_context_only](../../test/cases/conformance/generics/call_context_only.thlua) | 仅有结果上下文时也应在调用处报告缺少类型实参 | 在定义处报 `type not setted` |
| [GEN-03](07-generics.md) | [universal_alias_omit](../../test/cases/conformance/generics/universal_alias_omit.thlua) | 泛型别名仍须显式填写类型实参 | 漏报，别名调用通过 |
| [GEN-03](07-generics.md) | [use_nested_omit](../../test/cases/conformance/generics/use_nested_omit.thlua) | T 位于记录内，仍须在调用处拒绝省略 | 定义处报告 `type not setted` |
| [GEN-03](07-generics.md) | [use_callback_omit](../../test/cases/conformance/generics/use_callback_omit.thlua) | T 位于回调结果内，仍须在调用处拒绝省略 | 定义处报告 `type not setted` |
| [GEN-03](07-generics.md) | [use_repeat_omit](../../test/cases/conformance/generics/use_repeat_omit.thlua) | 两个值实参共用 T 时须先拒绝省略 | AutoHolder 第 43 行报告 `async type has setted` |
| [GEN-03](07-generics.md) | [use_empty](../../test/cases/conformance/generics/use_empty.thlua) | 无值实参和结果提示时在调用处拒绝省略 | 定义处报告 `type not setted` |
| [GEN-04](07-generics.md) | [use_method_omit](../../test/cases/conformance/generics/use_method_omit.thlua) | 取出方法后仍要指定接收者类型和用户实参 | 漏报，省略调用通过 |
| [GEN-04](07-generics.md) | [method_omitted](../../test/cases/conformance/generics/method_omitted.thlua) | 冒号调用只补接收者，用户形参仍要显式绑定 | 漏报。接受 `a:echo(7)` |
| [GEN-05](07-generics.md) | [view_remove](../../test/cases/conformance/generics/view_remove.thlua) | 可空的只读字段不允许删除 | 零诊断，字段实际被删除 |
| [GEN-05](07-generics.md) | [view_replace](../../test/cases/conformance/generics/view_replace.thlua) | 可写子对象不授予替换只读父字段的权限 | 零诊断，替换成功 |
| [GEN-05](07-generics.md) | [view_cast](../../test/cases/conformance/generics/view_cast.thlua) | 未经证明不得用 `@>` 从只读实例取得写权限 | 零诊断，原整数引用读到 1.5 |
| [GEN-06](07-generics.md) | [result_missing](../../test/cases/conformance/generics/result_missing.thlua) | 固定可空尾项不能省略 | 零诊断，实际只返回一个值 |
| [GEN-06](07-generics.md) | [result_merge](../../test/cases/conformance/generics/result_merge.thlua) | 代入 Integer 后同首项的两种长度均合法 | 构造签名时误报首项必须独立 |
| [GEN-06](07-generics.md) | [result_split](../../test/cases/conformance/generics/result_split.thlua) | 代入相同载荷后 True、False 两支共同覆盖 Boolean | 赋值处误报类型不匹配 |

## 跨章性质复核

[性质索引](operations/10-algebraic-laws.md)中的 SRC-01、SRC-02、STR-04 分别复核稀疏联合扩大、宽索引构造顺序和函数共同值。[元组性质](tuples/README.md)中的 TUP-01、02 暴露固定长度和分支共同覆盖问题，TUP-03、04 记录构造失败和受阻查询。[GRAPH-05](recursive/04-state.md) 在捕获构造环错误后继续使用同一管理器，观察到等待未结束且生产任务已退出。[GRAPH-08](recursive/05-signatures.md) 的三个签名样本有共同函数与共同表，交叠却被判假。[GRAPH-10](recursive/07-recovery.md) 在两种创建顺序下都观察到等待未结束和事件残留登记。

[INST-05 和 INST-06](generics/03-relations.md)分别复现共同函数被判空、固定尾项缺失、完整覆盖被拒和首项合并时构造失败。后者有 4 项比较受阻。[INST-09](generics/05-state.md)发现回调抛错、结果非法和即时递归后都有请求未结束。另见[泛型验收记录](generics/audit.md)。

[INST-16](generics/09-recovery.md) 在两种入队顺序下复现不同键等待同一失败依赖后请求未结束，两个键互等时还有一处事件残留。撤销后的内部状态作为单独观察。详见[泛型专项审查](generics/review.md)。

严格模式合计 68 个失败项，按 54 个语言输入和 14 个性质组统计，同一原因可影响多项。原先要求拒绝的 [overlap_tags](../../test/cases/conformance/functions/overlap_tags.thlua) 现符合新规则，见[迁移记录](tuples/audit.md)。完整观测见[语言差异](../../test/baselines/gaps.json)和[性质差异](../../test/properties/gaps.json)。

## 复核与修复顺序

```sh
python test.py --spec-strict --filter alias_write
python test.py --no-build --filter OBJ-02
```

首次命令应在 `check` 失败，报告同时保留目标错误和实际空列表。第二次应列出五项已知差异并通过。详见[目标清单](../../test/cases/manifest.json)、[已审阅观测](../../test/baselines/gaps.json)和[报告说明](../../test/README.md)。

建议后续优先处理能让不合法的值流入程序的漏报，如接口别名写入、联合扩大和变参转发。然后检查数值表达式折叠、交集查询与返回分支判定。修改一处后要同时跑该规则和全部回归，尤其检查构造顺序、已有合法调用与诊断数量。若结果已符合目标，复核后删除对应观测。任何新的错误文本、位置、级别或数量均需要单独调查。

这里的内部错误均由检查器捕获并返回结构化诊断。进程崩溃、超时、非预期退出状态或无效 JSON 不允许登记为类型差异。四项编译或运行问题与一项 LSP 版本混入现象另见[测试指南](../../test/README.md)。
