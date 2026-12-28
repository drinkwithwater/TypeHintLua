# 元组规则迁移与验证记录

下列统计保留 T8 验收时的结果。第 06 章已把递归元素放入完整返回分支，见[组合规则](../recursive/03-composition.md)及[后续验收](../recursive/audit.md)。

目标见[元组规范](README.md)，实现差异的精确位置与消息分别见[语言记录](../../../test/baselines/gaps.json)和[性质记录](../../../test/properties/gaps.json)。本次未修改类型实现或标准库。统计按测试 ID 计，同一个缺陷可以影响多个 ID。

## T1　迁移依据

以 `0d763f4e` 为对照，保留原有 563 个测试 ID。新增 23 个语言程序，每个都做编译、检查及运行，共 69 项。另增 6 组性质和 16 项测试器自测。原有测试中只有下列前三个检查的目标或分类发生变化，三个源程序和检查器的实际输出均未改变。

| 输入 | 原目标 | 新目标与实测 | 独立对照 |
| --- | --- | --- | --- |
| [optional_result](../../../test/cases/conformance/functions/optional_result.thlua) | 第二项可空时允许只返回一项 | 应拒绝，实测零诊断，新增差异 | [显式返回 nil](../../../test/cases/conformance/functions/explicit_nil_result.thlua)仍合法 |
| [identical_tags](../../../test/cases/conformance/functions/identical_tags.thlua) | 相同首项必须报错 | 应通过，仍在第 1 行第 21 列报首项不独立，新增差异 | [相同首项不同长度](../../../test/cases/conformance/functions/same_head_lengths.thlua)也应通过 |
| [overlap_tags](../../../test/cases/conformance/functions/overlap_tags.thlua) | 首项可能交叠应报错，旧目标位置为第 3 行第 21 列 | 新目标与实际均为零诊断，移出旧差异表。原因是目标变更 | [分支组合](02-operations.md)仍须保持关联 |
| [crossed_pair](../../../test/cases/conformance/functions/crossed_pair.thlua) | 拒绝跨分支错配 | 继续拒绝，实测符合 | [同次调用关联](../../../test/cases/conformance/functions/correlation.thlua)与[跨调用误用](../../../test/cases/conformance/functions/independent_calls.thlua) |
| [return_correlated_tuple](../../../test/cases/regression/return_correlated_tuple.thlua) | 记录历史实现接受拆分再组合 | 历史回归保留，函数体只走长分支，无法证明短分支也合法 | [直接转发](../../../test/cases/conformance/functions/forward_branches.thlua)与[重组](../../../test/cases/conformance/functions/repack_branches.thlua)实际走两支 |

## T2–T6　定位到操作

贯穿例 `Ret(Integer):Ret(Integer, String)` 的短分支有一个整数，长分支有整数和字符串。TUP-03 的 `length` 样本将这两支与一个额外以 nil 结尾的序列比较。参考模型能给出不包含的见证，检查器在构造左侧时失败。语言输入 [same_head_trace](../../../test/cases/conformance/functions/same_head_trace.thlua) 在第 8 行第 1 列报告首项不独立。擦除后分别打印 `1, 1, nil` 和 `2, 1, tea`，第一个数是原始返回数量。

| 层次 | 可以确认的现象 | 证据与限制 |
| --- | --- | --- |
| 固定数量 | [BaseTypeTuple](../../../thlua/tuple/BaseTypeTuple.thlua) 比较时允许较短一方缺少可空位置。函数体比较会把缺位读成 nil | TUP-01 的 12 次失败对应 6 对长短序列的两个摆放方向。TUP-02 另查 `OrNil` 和参数省略。签名比较与[返回体](../../../thlua/stack/context/ReturnContext.thlua)结果分别登记 |
| 联合覆盖 | [RetTuples](../../../thlua/tuple/RetTuples.thlua) 的单支查找不能验证共同覆盖 | [直接返回 Boolean](../../../test/cases/conformance/functions/coarse_boolean.thlua)通过，[签名赋值](../../../test/cases/conformance/functions/signature_split_boolean.thlua)被拒绝。反方向通过 |
| 联合构造 | 按首项索引并检查独立性，限制了可构造的分支 | TUP-03 的 length、zero、duplicate、absorbed、partial、merge、third 和 TUP-04 的 mixed 都记录到具体的构造错误。另 16 条关系查询受阻。不能将部分索引当成完整声明 |
| 变长 | 尾部允许零次，缺位读取与显式返回的要求不同 | TUP-04 对照固定和变长签名。FN-04 另测真实的[转发错误](../../../test/cases/conformance/functions/forward_wrong_pack.thlua)和[返回 nil](../../../test/cases/conformance/functions/return_nil.thlua)，两者均漏报 |
| 接收与转发 | 直接转发假分支得到 `(false)`，双变量重组得到 `(false, nil)`，重组仍被误接纳 | TUP-05 的 10 组运行分别验证直接返回、括号、双变量重组、前缀、非末项及变参。静态诊断另见[第 05 章](../05-functions.md) |
| 比较与复用 | [TypedFunction](../../../thlua/type/func/TypedFunction.thlua) 同时约束参数和正常结果，方向相反 | TUP-06 比较独立环境、创建顺序和重复查询。固定阶段没有测试递归、未知尾部的推导结果或跨版本失效 |

[STR-02、STR-03](../operations/10-algebraic-laws.md)保留原有固定签名及结构比较的覆盖，CTX-02 继续验证直接条件投影。G19 仍由[内部探针](../../../test/internal/cases.json)独立运行。普通类型的交集和函数交集也各有自己的前提。正常结果互斥不能单独排除永不正常返回的共同函数。另见[函数交集边界](../operations/function-intersections.md)。

## T7　生成、失效和缩减

[输入登记](../../../test/properties/tuple_cases.py)将同首项、整体覆盖、错误跨配作为固定输入保留。生成组另外改变参数、前缀长度、分支排列、尾部和查询历史，使用可复现种子。生成的普通签名以能进入关系查询的分支为主。默认 12 对签名执行 144 项，扩大到 120 对、种子 527、深宽各 4 时执行 1,440 项，均符合预期。额外的[模型自测](../../../test/properties/test_tuples.py)用种子 23491 的 80 对分支，覆盖重叠前缀、不可取值的位置和可空元素。

- [故障注入](../../../test/properties/test_tuples.py)检查空序列与空集合混淆、逐列合并、尾 nil 丢失、观察缺项、非法回放、前提变动和重复查询改变。相同的读取标签不能替代完整序列。受阻记录要与实际构造失败、查询数和样本对应。
- [缩减器](../../../test/properties/replay.py)对 TUP-02 的四条独立失败分别缩减，用 10 次尝试。对 TUP-03 的七个关联样本成组缩减，用 17 次尝试。每组预算 64，未留下待处理目标。11 个子例独立回放均保留原失败，并因具体输入已改变而报 `REGRESSION`。父例仍精确匹配 `KNOWN_GAP`。
- 模型的并交、见证和三元律不计入实现断言。没有可用接口的性质须保留为模型证据。等待和执行失败不能认作空集，构造异常也不能被归入错误的关系断言。

## T8　验收与交接

在 Windows 上分别用 debug 与 release 运行 `python test.py` 及对应的 `--spec-strict`。四份报告的逐项状态、预期、实测、受阻项及失败记录一致。两个构建的二进制 SHA-256 在迁移前后分别保持不变。以下耗时包含构建及 Rust 测试。前后测试运行时并发程度不同，数据用于复核本次执行，不能据此推断检查器性能变化。

| 套件 | Python 项数 | debug 回归 / 严格 | release 回归 / 严格 | 严格模式计数 |
| --- | ---: | ---: | ---: | --- |
| T1 基线 | 563 | 165 / 144 秒 | 99 / 119 秒 | 17 个语言输入、3 组性质 |
| T8 验收 | 654 | 194 / 172 秒 | 115 / 140 秒 | 28 个语言输入、7 组性质 |

两种构建都通过回归。新增 91 项，没有移除原有编号。每份最终报告均为 614 项 PASS、35 项 KNOWN_GAP、4 项既有 KNOWN_FAILURE 及 1 项既有 KNOWN_LSP。严格模式因已审阅的 35 项差异退出 1。没有未登记失败或执行异常。另跑 `cargo test --locked`、`python goal/run.py --strict` 和 `python test/rust_cli.py`，分别通过 4、21、11 项，这些检查与统一入口有重叠。

语言差异数从 17 变为 28，移除一条旧目标，两个旧输入按新目标暴露偏差，23 个新增输入中有 10 个未达标。四组新增性质与语言错误存在重叠。详见[全套差异表](../differences.md)和[标准库影响](library.md)。手工盘点的标准库与写权限问题没有加入这 35 项。

| 后续章节 | 可直接复用的输入和义务 |
| --- | --- |
| 06 递归类型 | 在 TUP-03 的相同首项和不同后续位置中引入递归元素。保留比较方向、临时假设和待完成依赖，循环访问不能独自证明相等 |
| 07 泛型 | 用显式 `@<...>` 替换 TUP-03、04 的元素。替换可能让首项重叠，不得丢失后续位置和长度 |
| 08 收窄 | 从 correlation、independent_calls 和 repack_branches 追踪同次调用、重新赋值及别名写入带来的事实失效 |
| 09 推导 | 区分尚未取得尾部、已知零项、固定位置尚未就绪和无正常返回。禁止用读出 nil 提前完成推导 |
| 10 类型计算环境 | 在 TUP-06 独立会话基础上更改依赖和引用，验证结果只在解释环境与依赖仍有效时复用 |

本轮未定义递归比较算法、效果系统、容器迁移或编辑器缓存策略。第 06 章可以使用上述契约和反例，另行决定递归元素的比较与终止条件。
