# 规范与当前实现的差异

在同一检查器上用 88 个规范输入核验 19 条规则。以下 17 个输入未达到目标，按九组现象列出。一个问题可能同时引起误报和漏报。表中的“通过”指零诊断。点击用例可查看完整源码，`--filter` 可直接接文件名去掉扩展名后的部分。

| 规则 | 复现输入 | 目标 | 当前结果 |
| --- | --- | --- | --- |
| [BASIC-01](01-basic.md) | [numeric_equality](../../test/cases/conformance/basic/numeric_equality.thlua)、[numeric_inequality](../../test/cases/conformance/basic/numeric_inequality.thlua) | `1 == 1.0` 可赋给 True，赋给 False 时报错 | 两个判断恰好反向，实际运行打印 true |
| [ALG-02](03-algebra.md) | [sparse_categories](../../test/cases/conformance/algebra/sparse_categories.thlua) | 构造联合并赋入已有单值应通过 | 检查器以 JSON 诊断报告 `next` 收到 nil |
| [ALG-02](03-algebra.md) | [categories_false](../../test/cases/conformance/algebra/categories_false.thlua) | 加入 False 后仍须拒绝 `2` 和 `"y"`，共两条错误 | 零诊断。去掉一个类别的[对照](../../test/cases/conformance/algebra/categories_control.thlua)能正确拒绝 |
| [ALG-03](03-algebra.md) | [common_value](../../test/cases/conformance/algebra/common_value.thlua)、[common_value_reverse](../../test/cases/conformance/algebra/common_value_reverse.thlua) | 比较可指向同一表的接口应通过 | 正反方向都报告 `non-representable overlap`，擦除后均打印 true |
| [ALG-03](03-algebra.md) | [function_witness](../../test/cases/conformance/algebra/function_witness.thlua)、[function_disjoint_inputs](../../test/cases/conformance/algebra/function_disjoint_inputs.thlua) | 同一函数能满足两个签名，即使形参域不交，相等比较也不能保证恒假 | 两例均无诊断，运行时比较均为 true。STR-04 复核第一组。[可比对照](../../test/cases/conformance/algebra/function_comparable.thlua)能正确拒绝 |
| [OBJ-02](04-objects.md) | [readonly_write](../../test/cases/conformance/objects/readonly_write.thlua)、[alias_write](../../test/cases/conformance/objects/alias_write.thlua)、[写入小数](../../test/cases/conformance/objects/view_widen_write.thlua)、[删除字段](../../test/cases/conformance/objects/view_delete.thlua)、[替换子记录](../../test/cases/conformance/objects/view_nested_replace.thlua) | 五种直接写入均须报只读错误 | 均零诊断。原整数别名会读到小数或 nil。[rawset 对照](../../test/cases/conformance/objects/view_widen_rawset.thlua)能拒绝写入，[修改可写子记录](../../test/cases/conformance/objects/view_nested_modify.thlua)能通过 |
| [OBJ-04](04-objects.md) | [index_first](../../test/cases/conformance/objects/index_first.thlua) | 必填键类型冲突，比较恒假，与构造先后无关 | 先建宽索引时报告不可表示交叠，[交换构造顺序](../../test/cases/conformance/objects/field_first.thlua)后通过 |
| [FN-04](05-functions.md) | [forward_wrong_pack](../../test/cases/conformance/functions/forward_wrong_pack.thlua)、[return_nil](../../test/cases/conformance/functions/return_nil.thlua) | 拒绝字符串包传给整数包，拒绝显式 nil 作为整型返回包成员 | 均零诊断。两处约束分别发生在调用和返回 |
| [FN-05](05-functions.md) | [overlap_tags](../../test/cases/conformance/functions/overlap_tags.thlua) | 返回分支首项存在交叠，声明应被拒绝 | 零诊断。首项完全相同时[已有错误](../../test/cases/conformance/functions/identical_tags.thlua) |

## 跨章性质复核

[性质索引](operations/10-algebraic-laws.md)中的 SRC-01、SRC-02、STR-04 分别复核稀疏联合扩大、宽索引构造顺序和函数共同值。这三个检查与表中的语言反例有关联，严格模式分别报告语言与性质失败。合计 20 个失败项，按输入或性质组计数。四个新增输入均属于已有现象，见[审查记录](operations/audit.md)。输入与实测记录分别见[语言差异](../../test/baselines/gaps.json)和[性质差异](../../test/properties/gaps.json)。

## 复核与修复顺序

```sh
python test.py --spec-strict --filter alias_write
python test.py --no-build --filter OBJ-02
```

首次命令应在 `check` 失败，报告同时保留目标错误和实际空列表。第二次应列出五项已知差异并通过。详见[目标清单](../../test/cases/manifest.json)、[已审阅观测](../../test/baselines/gaps.json)和[报告说明](../../test/README.md)。

建议后续优先处理能让不合法的值流入程序的漏报，如接口别名写入、联合扩大和变参转发。然后检查数值表达式折叠、交集查询与返回分支判定。修改一处后要同时跑该规则和全部回归，尤其检查构造顺序、已有合法调用与诊断数量。若结果已符合目标，复核后删除对应观测。任何新的错误文本、位置、级别或数量均需要单独调查。

这里的内部错误均由检查器捕获并返回结构化诊断。进程崩溃、超时、非预期退出状态或无效 JSON 不允许登记为类型差异。四项编译或运行问题与一项 LSP 版本混入现象另见[测试指南](../../test/README.md)。
