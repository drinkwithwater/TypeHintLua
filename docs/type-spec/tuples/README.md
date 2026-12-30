# 元组运算规范与性质测试

`Ret(Integer):Ret(Integer, String)` 接受 `(1)`、`(1, "tea")`，拒绝 `(1, nil)`。判断依据是**完整的正常返回序列**。第一项的类型相同，第二项是否存在仍有意义。换成 `Ret(Integer, OrNil(String))` 后，`(1)` 不再合法，`(1, nil)` 变得合法。把两者都接收到两个变量里，读到的类型却可以一样。

本目录补充[第 05 章](../05-functions.md)和[单值类型运算](../operations/00-foundations.md)。这里给出语义、证据和边界，不指定检查器的存储方式，也不要求新增提示语法。 [泛型签名](../generics/03-relations.md)先逐支代入实参，再使用这里的返回序列判据。

## 按问题阅读

| 问题 | 规范 | 一个可以推翻错误实现的输入 |
| --- | --- | --- |
| 一次调用到底返回几项 | [模型、位置与长度](01-model.md) | 没有正常返回、零项返回和只返回一个 nil 是三种情形 |
| 怎样判断相等、包含、并、交和交叠 | [五种运算与性质](02-operations.md) | `Ret(Boolean)` 由 True 和 False 两支共同覆盖 |
| 有重复尾部时，怎样讨论任意长度 | [变长元组与反例界](03-variadic.md) | `(True*) ∪ (False*)` 覆盖所有长度不超过 1 的布尔序列，却漏掉 `(true,false)` |
| 哪些语境保留长度和关联 | [Lua 调整与函数边界](04-contexts.md) | `return f()` 可以返回零项，`return (f())` 在正常返回时一定产生一项 |
| 当前实现偏离了哪些规则 | [迁移、证据与差异](audit.md) | 同首项的两条合法返回分支可能在声明时被拦截 |
| 哪些声明值得另外检查 | [标准库盘点](library.md) | 本机 `file:seek` 成功返回一项，失败样例返回三项 |

## 从源码走到一次实际观察

[同首项转发程序](../../../test/cases/conformance/functions/same_head_trace.thlua)分别调用长短两条路径。`row` 声明联合，`relay` 直接转发，`forward` 接收完整签名。短路径的原始数量是 1，两个局部变量读到 `1, nil`。长路径的原始数量是 2，读到 `1, "tea"`。

检查器在签名使用处报告首项不独立。此时不能宣称该输入的静态转发与赋值已经验证。原程序及擦除后的 Lua 可以继续运行。另用[可区分的首项](../../../test/cases/conformance/functions/forward_branches.thlua)验证直接转发，用[重组](../../../test/cases/conformance/functions/repack_branches.thlua)验证短分支多出一个 nil 时必须拒绝。

## 规则与证据矩阵

性质入口统一在[登记表](../../../test/properties/catalog.json)。下列每个编号可直接用于 `--filter`。计数来自默认种子的一次运行，列中先写执行数，后写计划数。一次对照可以含多个相关字段。

| 组与规则 | 可执行对照 | 独立预期与观测 | 执行 / 计划 |
| --- | --- | --- | ---: |
| TUP-01 · FN-03 | [零项与 nil](../../../test/cases/conformance/functions/empty_and_nil.thlua)、[多一项 nil](../../../test/cases/conformance/functions/nil_as_empty.thlua) | 21 个具体序列，441 对，每对两份构造及两个方向查询。12 次关系误判 | 1,764 / 1,764 |
| TUP-02 · FN-01、02、03、05 | [允许的显式 nil](../../../test/cases/conformance/functions/explicit_nil_result.thlua)、[省略尾项](../../../test/cases/conformance/functions/optional_result.thlua)、[共同覆盖](../../../test/cases/conformance/functions/signature_split_boolean.thlua) | 固定积集合给出包含方向。四次查询有差异。模型代数另计 | 32 / 32 |
| TUP-03 · FN-03、05 | [共同首项](../../../test/cases/conformance/functions/identical_tags.thlua)、[错误跨配](../../../test/cases/conformance/functions/crossed_pair.thlua) | 逐条保留分支、重排与配对关系。七次构造失败，14 次查询受阻 | 26 / 40 |
| TUP-04 · FN-03、04、05 | [固定前缀](../../../test/cases/conformance/functions/repeat_prefix.thlua)、[显式 nil 尾项](../../../test/cases/conformance/functions/return_nil.thlua) | 读取与尾部元素分开核对。一个混合尾部案例拒绝构造，两次查询受阻 | 38 / 40 |
| TUP-05 · FN-01、03、04、05 | [实参](../../../test/cases/conformance/functions/adjust_arguments.thlua)、[括号接收](../../../test/cases/conformance/functions/parenthesized_receive.thlua) | 每个输入成组执行六种 Lua 语境，核对数量及每项标签。十组运行均符合预期，静态诊断由语言用例承担 | 10 / 10 |
| TUP-06 · FN-02、03、04、05 | [反向赋值](../../../test/cases/conformance/functions/signature_join_boolean.thlua)、[漏掉返回位置](../../../test/cases/conformance/functions/signature_missing_nil.thlua) | 12 对生成签名，每对两次独立会话，每次两份构造及四次查询。默认样本全部符合预期 | 144 / 144 |

**证据边界。** [参考模型](../../../test/properties/tuple_model.py)按值标签、位置和长度计算集合，另用有限枚举交叉核对。TUP-02 的完整固定输入有 16 个描述、4,096 个有序三元组，110 组满足包含传递的前提，544 组满足等价替换的前提。这个计数包括重复和自反的对照。检查器没有在这些三元组上执行通用元组交集与交叠运算，模型通过不能证明这些接口已实现。

[Lua 探针](../../../test/properties/tuples.lua)回读两个签名的分支、固定参数、尾部和越界一项，分别查询返回包含、参数包含和函数包含。TUP-01 的 Integer 标签构造单值 1，另三种值为 nil、false、true。其余签名组中 Integer 表示整数类型，Number 再涵盖浮点分区。探针以 1.0 取样并用重建类型复查双向包含。范围限于[输入文法](../../../test/properties/tuple_cases.py)，任意接口、字面量与递归别名须另证。

同一样本先左后右及先右后左分别构造，两次会话从不同方向开始查询，再重复原顺序。结果相同可排查查询历史影响，无法单独证明发生了缓存命中。检查器前置条件失败时，两侧仍分别记录构造结果，禁止用失败方的部分数据继续回答关系问题。

## 复现

```sh
python test.py --properties --filter TUP-
python test.py --no-build --properties --spec-strict --filter TUP-
python test.py --no-build --filter same_head_trace
python test.py --no-build --generate 12 --seed 1729 --filter TUP-
python test.py --no-build --properties --filter TUP-03 --shrink
```

回归模式要求已登记的具体输入和完整差异精确匹配。严格模式对上述六组报告四组失败。先看 `target/test-results/` 下相应模式的 JSON，再用 `--replay` 复查行内给出的文件。`evidence.witnesses` 中的 `leftOnly`、`rightOnly`、`common` 分别给出两种差集与交集的一个序列。空数组表示存在零项见证，`null` 表示在这套可判定文法内没有该见证。`through` 记录本次独立枚举核对的长度上界。

回放、缩减预算和差异复核见[性质测试指南](../../../test/properties/README.md)。另见[故障注入与模型自测](../../../test/properties/test_tuples.py)、[全部运算性质索引](../operations/10-algebraic-laws.md)和[全套差异](../differences.md)。
