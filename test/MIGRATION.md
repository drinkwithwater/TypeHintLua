# 从旧入口迁移到分层测试

对照版本为 `63b517c38e637cca41a25d50df5c0eca209f771c`。原入口发现 329 个 Python 测试项。迁移前在 Windows 上执行 debug 全套，单独捕获 release 的 291 个语言阶段。两次均有同样的四项预期失败。原始执行记录属于本地构建产物，新套件无需这些文件。

[迁移账本](migration.json)保留旧名、原文件、验证阶段和旧诊断级别列表。按旧名查[新清单](cases/manifest.json)中的 `origin`，即可得到对应的一个或多个输入及检查目的。用 `python test.py --list --filter legacy/caseautofn` 查看拆分后的全部步骤。切换时核对了 329 个旧 Python 测试 ID，全部能由当前 ID 或兼容筛选名找到。

## 语言场景

| 原分类 | 原输入 → 迁入输入 | 原阶段 → 迁入阶段 | 核验范围 |
| --- | ---: | ---: | --- |
| `syntax` | 35 → 35 | 74 → 74 | 控制流、操作符和表达式保留可观察输出，增加内部断言。保留 CRLF、BOM、shebang 与生成 Lua 基准 |
| `invalid` | 31 → 31 | 31 → 31 | 独立保留每个非法构造。30 条已拒绝的输入逐字核对原错误输出。循环外 `continue` 保留最小输入和原错误产物 |
| `hints` | 14 → 14 | 39 → 42 | 全部检查生成文件、诊断及运行。补测 `space_erasure` 的信息诊断、`cast_erasure` 的零诊断和 `return_value_adjustment` 的表达式数量错误 |
| `modules` | 7 → 7 | 18 → 18 | `caseRequire` 迁到 [legacy_classes](cases/projects/legacy_classes/)，保留七个文件的相对位置。其余仍覆盖简单依赖、import、声明优先、依赖错误、缺失和循环 |
| `types` | 43 → 43 | 89 → 97 | 31 个并入五章，12 个移入扩展回归。原有 19 条诊断、三个运行预期全部保留，增加八项运行验证 |
| `legacy` | 20 → 34 | 40 → 68 | [逐段对照](cases/regression/README.md)记录每个旧文件的子场景、行号、拆分依据和诊断次数。保留 70 个标记位置与 93 条诊断 |
| 合计 | 150 → 164 | 291 → 330 | 每个原有步骤均有去向，原有运行输出保持一致 |

在这些迁入场景之外，新增 45 个规范输入和 3 个[归档材料](archive/README.md)提取示例，合计新增 107 个步骤。首次迁移验收时语言套件共有 212 个输入、437 个步骤。此后增加的性质测试和语言场景另见[当前测试指南](README.md)。实测旧检查阶段的 117 条诊断在迁入场景中保留了各自的级别和重复次数。按旧名汇总并规范化后，仅有两组消息文字改变。`types/const_reassignment` 的常量由 `value` 改名为 `retries`，`legacy/casefillmember` 的类位置由 `4,38` 移至 `3,42`。新输入的诊断行列另按其自身源码核验。

## 原类型用例的归属

以下文件名省略旧的 `types/` 与扩展名。新文件保留原基本名，`origin` 可恢复旧筛选。所有这些输入均有编译和检查阶段。补充运行的八项是 `typed_function`、`tuple_adjustment`、`varargs`、`struct`、`list`、`unsafe_cast_erases`、`class_constructor` 和 `type_guard`。

| 新目录 | 旧文件名 | 迁移依据 |
| --- | --- | --- |
| [conformance/basic](cases/conformance/basic/) | `primitives`、`wrong_primitive`、`literal_union`、`literal_union_reject` | 原始类型与有限联合 |
| [conformance/functions](cases/conformance/functions/) | `missing_argument`、`optional_parameter`、`typed_function`、`wrong_argument`、`function_return_reject`、`function_value`、`return_arity`、`tuple_adjustment`、`wrong_return`、`varargs`、`varargs_reject`、`nilable_return`、`overloaded_return` | 调用、参数和返回 |
| [conformance/objects](cases/conformance/objects/) | `struct`、`struct_missing_field`、`struct_optional_field`、`struct_wrong_field`、`dictionary`、`list`、`list_element_reject`、`interface_union_overlap`、`intersection` | 记录、集合和视图 |
| [conformance/relationships](cases/conformance/relationships/) | `const_reassignment`、`mutable_local`、`contravariant_cast`、`safe_cast`、`unsafe_cast_erases` | 绑定和转换 |
| [regression/extensions](cases/regression/extensions/) | `class_constructor`、`class_guard_interface_cast`、`generic_argument_reject`、`namespace`、`optional_misuse`、`optional_narrowing`、`recursive_struct`、`recursive_union_reject`、`template_reject`、`type_guard`、`unknown_hint_name`、`upvalue_narrowing` | 递归、泛型、守卫、类和提示作用域暂留回归 |

## 内部、集成与测试框架

| 原入口 | 对应新入口 | 验证与新增内容 |
| --- | --- | --- |
| `test_type_algebra.TypeAlgebraTests` | [internal/test_type_algebra.py](internal/test_type_algebra.py) | G01–G19 逐个保留同名方法，G20、G21 分别补充接口关系和数值表示。见[逐项依据](../goal/README.md) |
| `rust_cli.Standalone` | [CliTests](integration/test_cli.py) 与 [LspTests](integration/test_lsp.py) | 6 个 CLI、宿主与兼容方法和 4 个 LSP 方法保留方法名，增加确定次序的版本混入测试。独立入口仍由 [rust_cli.py](rust_cli.py) 提供 |
| `test_harness.HarnessTests` | [test_framework.py](harness/test_framework.py) 与 [test_coverage.py](harness/test_coverage.py) | 9 个旧方法名均保留。补充分类、差异伪装、阶段与签名、清理错误、空筛选、规范映射、原阶段、编码边界等检查，共 19 项 |
| `rust/lsp.rs` 测试模块 | [同文件的测试模块](../rust/lsp.rs) | 两项基本的帧读取和拒绝测试扩充为四项。包括 UTF-8 字节长度、额外头、多帧、重复头、截断、超限、头部长度边界与错误恢复 |

原案例的既有行为有时仍是缺陷。例如不可达分支的提示输出只能说明本版的分析结果。这里保留的是回归证据。后续确立语义时需要给出正反例和独立的目标规则。
