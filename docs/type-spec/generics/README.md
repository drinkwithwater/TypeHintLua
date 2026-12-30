# 泛型规范与验证索引

[第 07 章](../07-generics.md)给出从实参到实例的规则。阅读时可从[交换函数和二字段模板](../../../test/cases/conformance/generics/binding_swap.thlua)开始。若关心现有实现失配的位置，先看[差异索引](../differences.md)和[本章专项审查](review.md)。首轮范围见[初次验收](audit.md)。

## 从规则找程序

下表按[清单](../../../test/cases/manifest.json)的目标诊断区分通过和拒绝。差异是检查器未达到目标的输入数。每个输入还要独立编译加载，并在擦除提示后运行。

| 规则 | 通过 / 拒绝 | 最小对照 | 差异 | 关联性质 |
| --- | ---: | --- | ---: | --- |
| [GEN-01 模板调用](01-templates.md) | 5 / 10 | [类型 Nil](../../../test/cases/conformance/generics/template_nil.thlua)与[首项为 Lua nil](../../../test/cases/conformance/generics/template_lua_nil.thlua) | 0 | 01、08、09、12、16 |
| [GEN-02 位置与作用域](01-templates.md) | 5 / 4 | [内外层同名](../../../test/cases/conformance/generics/binding_shadow.thlua)与[外层字段错误](../../../test/cases/conformance/generics/binding_shadow_bad.thlua) | 0 | 02、08、10、11、12、17 |
| [GEN-03 显式应用](02-calls.md) | 12 / 21 | [只用整数实例](../../../test/cases/conformance/generics/call_body_integer.thlua)与[增加字符串实例](../../../test/cases/conformance/generics/call_body_mixed.thlua) | 7 | 03、08、12、13、14 |
| [GEN-04 方法](02-calls.md) | 5 / 6 | [两种接收者](../../../test/cases/conformance/generics/method_binding.thlua)与[重复填写 Self](../../../test/cases/conformance/generics/method_duplicate_self.thlua) | 2 | 04、12 |
| [GEN-05 权限与结构](03-relations.md) | 4 / 5 | [写子项](../../../test/cases/conformance/generics/view_child.thlua)与[替换父字段](../../../test/cases/conformance/generics/view_replace.thlua) | 3 | 05、10、11、17 |
| [GEN-06 返回分支](03-relations.md) | 4 / 2 | [按标签读出](../../../test/cases/conformance/generics/result_tags.thlua)与[错误载荷](../../../test/cases/conformance/generics/result_payload.thlua) | 3 | 06、10、11、17 |
| [GEN-07 递归实例](04-recursion.md) | 9 / 10 | [交换参数形成环](../../../test/cases/conformance/generics/rec_flip.thlua)与[第二层冲突](../../../test/cases/conformance/generics/rec_flip_conflict.thlua) | 0 | 07、09、10、11、15、16、17 |

## 从失败找证据

[性质登记](../../../test/properties/catalog.json)中的 `Instantiate` 用于筛选实例化步骤。每组以实际样本和断言计数。语言诊断与内部结构分别验证，同一个程序通过运行测试并不能证明类型检查正确。

| 组 | 判据与样本范围 | 计划 / 实测 | 不符 | 缩减单位 |
| --- | --- | ---: | ---: | --- |
| [INST-01](01-templates.md) | 两种元数和七种回调结局 | 15 / 15 | 0 | 单个输入 |
| [INST-02](01-templates.md) | 九个有序对与五个绑定对照 | 98 / 98 | 0 | 含换序和重查的整例 |
| [INST-03](02-calls.md) | 十一份交换程序和四份函数体程序 | 15 / 15 | 0 | 单个程序 |
| [INST-04](02-calls.md) | 八种接收者、实参及语法顺序 | 96 / 96 | 0 | 含八次调用的完整会话 |
| [INST-05](03-relations.md) | 六类位置各九对，一共五十对另查交集 | 270 / 270 | 20 | 两向查询和重复查询 |
| [INST-06](03-relations.md) | 九对完整签名，两个左侧构造失败 | 36 / 32 | 4 | 两侧构造及所有可达比较 |
| [INST-07](04-recursion.md) | 十二对图、一个即时循环和两个有界前缀 | 91 / 91 | 0 | 实参、回路、展开及比较 |
| [INST-08](05-state.md) | 九种调用历史与环境对照 | 50 / 50 | 0 | 含控制步骤的整段历史 |
| [INST-09](05-state.md) | 正常发布、抛错、非法返回和同键环 | 44 / 44 | 0 | 首次请求、等待者、重试及隔离对照 |
| [INST-10](01-templates.md) | 默认生成十二份有界样本 | 84 / 84 | 0 | 保留绑定、结构层和全部对照 |
| [INST-11](06-reuse.md) | 六种位置各五对等价或可区分实参 | 300 / 300 | 0 | 全部签名、位置与重复查询 |
| [INST-12](06-reuse.md) | 嵌套观察、捕获、延迟实参及真实函数和方法 | 71 / 71 | 0 | 保留同一次捕获和请求历史 |
| [INST-13](07-universal.md) | 七对声明，27 组有序实参 | 108 / 108 | 0 | 成对声明和整组实参域 |
| [INST-14](07-universal.md) | 十一种实例取用顺序和未调用对照 | 44 / 44 | 0 | 函数体、签名、诊断与调用次序 |
| [INST-15](08-orbits.md) | 二十对图、两个即时环与四组前缀 | 136 / 136 | 0 | 保留回边、深层冲突和两种预算 |
| [INST-16](09-recovery.md) | 八种多键等待与三个主调度样本 | 80 / 80 | 0 | 核对每个请求的终态、事件登记与主通知顺序 |
| [INST-17](08-orbits.md) | 默认生成十二对带查询历史的实例图 | 72 / 72 | 0 | 保留完整周期、权限、签名与顺序 |

[统一调度后](../README.md#统一调度后的性质基准)默认计划 1,610 项，实际比较 1,606 项，其中 24 项不符，另有 4 项未执行。差异集中在 INST-05 和 INST-06。无交集判据的四对零参数函数仍执行其余观察，详见[适用域](03-relations.md)。可变捕获和增长前缀的部分数据只记录轨迹，不能据此判定一般语言行为。

## 怎样复现

```sh
python test.py --list --filter GEN-
python test.py --filter GEN-
python test.py --no-build --spec-strict --filter GEN-
python test.py --no-build --properties --filter INST-
python test.py --no-build --properties --spec-strict --filter INST-
python test.py --no-build --generate 12 --seed 1729 --filter INST-
python test.py --release --generate 120 --seed 527 --depth 4 --width 4 --filter INST- --spec-strict
```

整章 323 项包括 102 份程序的 306 个步骤和 17 组性质。只查语言输入可用 `--filter conformance/generics`。按 GEN 规则筛选时，关联多个规则的性质可能在多次筛选中出现。合并报告时按 ID 去重。

```sh
python test.py --no-build --properties --filter INST-09 --spec-strict
python test.py --no-build --properties --filter INST-05 --shrink --shrink-budget 64
python test.py --no-build --replay FILE
python test.py --no-build --replay FILE --shrink --shrink-budget 64
```

将 FILE 换为报告的 `replay` 或 `shrink.reductions` 中的文件路径。每次运行覆盖同一模式的报告，反例文件按内容保存在 `target/test-results/properties/`。缩减后若输入已改变，即使现象相同也须重新审查。详见[回放指南](../../../test/properties/README.md)、[目标与观测的分离](../../../test/README.md)。
