# 测试指南

编译器自举另有[双版本验证](../docs/bootstrap/README.md)。运行 `python -m unittest discover -s test/bootstrap` 检查工具自身。`python bootstrap.py verify-all` 运行四格自检和两套独立的完整回归，保留各自的报告。自举工具测试不计入下文的单版本测试总数。

在仓库根目录运行，需要 Python 3.10+、Rust 稳定版和平台 C 编译器。Python 仅使用标准库。Lua 由宿主提供，无需安装 Lua、pyskynet 或 TypeScript。

```sh
python test.py
python test.py --release
python test.py --spec-strict
python test.py --release --spec-strict
python test.py --list
python test.py --properties
python test.py --no-build --properties --filter Overlap
python test.py --no-build --filter types_optional
python test.py --no-build --spec-strict --filter OBJ-02
python test.py --no-build --filter REC-
python test.py --no-build --properties --filter GRAPH-
python test.py --no-build --filter GEN-
python test.py --no-build --properties --filter INST-
python test.py --binary target/release/thlua.exe --filter G20
python goal/run.py --strict
python test/rust_cli.py
```

默认先执行 `cargo test --locked` 与 `cargo build --locked`，再运行 Python 测试。`--release` 同时作用于 Cargo 测试和构建。`--list` 不构建也不运行。`--binary` 和 `--no-build` 跳过 Cargo，修改嵌入源码后须重新构建。Linux/macOS 可用 `python3`，二进制名去掉 `.exe`。

`--filter` 区分大小写，按测试 ID、规则号、用例名、探针号或旧名的子串筛选。例如 `--filter ALG-` 运行第三章，`--filter types_optional` 仍运行 7 项。没有命中会报错。严格模式必须包含至少一项规范检查。`goal/run.py --strict` 保留[探针入口](../goal/README.md)原义，类型规范严格模式用 `test.py --spec-strict`。

性质检查的单独入口是 `--properties`，也随全套运行。按章节规则筛选时会同时运行关联的性质。严格筛选允许仅有性质检查。见[性质测试指南](properties/README.md)中的生成预算、重放命令与差异处理。

## 怎样读结果

[规范目标](../docs/type-spec/README.md)由同一套输入在两种模式下检验。回归模式允许已人工审阅的**完全相同**的差异。严格模式要求每项规范检查满足目标。[差异索引](../docs/type-spec/differences.md)按触发条件说明原因。

| 结果 | 回归模式 | 规范严格模式 |
| --- | --- | --- |
| `PASS` | 通过 | 通过 |
| `KNOWN_GAP` | 列出，允许通过 | 失败 |
| `RESOLVED` | 目标已达到，失败以提示复核过期记录 | 类型目标已达到，提示清理。编译或运行问题意外修复仍需复核 |
| `REGRESSION` | 新差异或与已知差异不符，失败 | 失败 |
| `ERROR` | 超时、崩溃、无效输出或测试器异常，失败 | 失败 |
| `KNOWN_FAILURE` | 四个历史编译或运行问题按阶段比对，精确命中才放行 | 同左 |
| `KNOWN_LSP` | 精确复现下述版本混入序列才放行 | 同左 |

报告写到 `target/test-results/regression.{json,md}` 和 `target/test-results/spec-strict.{json,md}`。每次执行覆盖同模式上次报告，包括筛选运行。JSON 含实际二进制、筛选条件、每项结果和分类汇总。Markdown 列出非通过项、原因与复现命令。检查器报错与无法启动、超时或返回损坏的 JSON 分开处理。比较失败不会自动刷新正式预期或已知差异。

## 套件结构

| 位置 | 数量 | 职责 |
| --- | ---: | --- |
| [cases/conformance](cases/conformance/) | 304 | 七章规范 264 份及 Hint Space 单文件 40 份 |
| [cases/regression](cases/regression/) | 49 | 34 个旧综合场景、12 个扩展场景和 3 个从档案提取的场景 |
| [cases/syntax](cases/syntax/)、[cases/invalid](cases/invalid/) | 35、31 | Lua 语法、控制流、编码边界、提示语法和非法输入 |
| [cases/hints](cases/hints/) | 14 | 两种空间、提示擦除、模板、显式泛型与运行行为 |
| [cases/projects](cases/projects/) | 12 | 含 5 个 Hint Space 项目，覆盖多文件、声明解析、模块依赖、缺失与循环 |
| [properties](properties/README.md) | 65 组与 187 项自测 | [Hint Space](../docs/type-spec/hint-space/README.md)、八种类型运算、[元组运算](../docs/type-spec/tuples/README.md)、[递归类型](../docs/type-spec/recursive/README.md)、[泛型](../docs/type-spec/generics/README.md)、独立参考模型、确定性枚举、生成、回放和缩减 |
| [internal](internal/) | 21 | 真实类型管理器、集合与关系、调度和缓存契约 |
| [integration](integration/) | 16 | CLI、宿主、Future 的挂起与取消、真实 stdio LSP、重检竞争和关闭顺序 |
| [harness](harness/) | 19 | 测试器自测、规则追溯、旧阶段及文件边界 |
| [rust/lsp.rs](../rust/lsp.rs) | 4 | Rust 协议帧解析，单独由 Cargo 运行 |
| [archive](archive/) | 11 份材料 | 未登记的原始实验和历史记录，不自动执行 |

[清单](cases/manifest.json)的 445 个语言输入展开为 445 个编译、384 个检查和 304 个运行步骤，共 1,133 项。加上性质、内部、集成和框架自测，统一入口共运行 1,441 项 Python 测试。[迁移对照](MIGRATION.md)列出旧套件的去向。第三方测试和本地草稿不参与。

语言测试按原始字节复制文件。仓库通过 [.gitattributes](../.gitattributes) 固定 `syntax/crlf` 为 CRLF，并固定 `invalid/missing_cast_type` 为 LF。后者的末尾换行会影响解析器报告的行号，冻结版和当前版在 CRLF 下都报告第 0 行。该用例仍严格要求 LF 输入报第 1 行。

运行 `python test.py --filter integration.` 复核宿主边界。受管任务、分阶段发布和取消顺序见[调度说明](../docs/scheduling.md)。当前 Stage 0（`bootstrap/003`）与 Dev 都提供 Future，采用相同的集成断言。001 与 003 候选之间的 12 项差异保留在 `b02ec772` 供历史复验，当前双版本比较的 `devOnly` 为空。详见[兼容性约定](../docs/bootstrap/04-compatibility.md#已审查的版本差异)。

独立的 [Hint Space 规范](../docs/type-spec/hint-space/README.md)覆盖十项主题。运行 `python test.py --filter HS-` 可检查 45 份程序的 135 个步骤、18 组性质和一项多版本 LSP 集成测试。按 `--properties --filter SPACE-` 单跑性质。回归模式精确记录 12 项语言差异和 7 组性质差异，严格模式应逐项暴露。参见[统一调度后的性质基准](../docs/type-spec/README.md#统一调度后的性质基准)和[此前的阶段审查](../docs/type-spec/hint-space/review.md)。

第 06 章有 51 个语言输入与 12 组递归性质。`python test.py --filter REC-` 运行 165 项。新增的签名回边、权限、失败恢复和组合实验见[专项审查](../docs/type-spec/recursive/review.md)。

第 07 章有 102 个语言输入与 17 组泛型性质。`python test.py --filter GEN-` 运行 323 项，其中 15 个语言检查与 2 组性质有已知差异。`python test.py --properties --filter INST-` 单跑性质。见[规则与案例索引](../docs/type-spec/generics/README.md)。 [成员集合先于结果发布的实验](../docs/type-spec/generics/09-recovery.md)另用 `target/debug/thlua run test/properties/inst_publication.lua` 手动复核，输出两阶段的观察值，不计入上述组数。

## 添加或审阅一条测试

1. 选择分类并写最小输入。在 `cases/manifest.json` 登记唯一的 `name`、`description`、相对 `test/` 的 `source`。多文件改用 `project` 和 `entry`，可另给 `run` 路径。每个阶段在独立临时目录运行，保持工程内部结构。新增合法泛型调用须显式写出 `@<...>`。特意省略用户类型实参的负例应标明目标诊断。
2. 每个输入都编译。合法输出必须能被 Lua `loadfile` 加载。仅编译时写 `"compile": true`。需要核对擦除文本时，给出 `lua` 指向 [baselines](baselines/) 中的审阅文件。非法语法用 `syntaxError` 保存完整错误输出，必须退出 1 且未生成文件。
3. 用 `stdout` 表示精确运行预期，空串表示无输出。分别执行原程序和经过 `loadfile` 加载的生成 Lua。编译通过无法证明类型检查通过。
4. 用 `diagnostics` 表示类型检查目标，`[]` 表示零诊断。每项含 `file`、`line`、`column`、`severity` 和 `message`。按 CLI 返回的位置记录，不换算成 LSP 坐标。路径分隔符、临时目录、消息首尾空白和顺序会规范化。保留重复次数，禁止子串匹配。错误级别为 1 时检查器须退出 1，其余退出 0。旧标记 `--E/--W/--I/--H` 对应 1 至 4，`legacyMarkers` 用例还会核对行与级别。
5. 规范输入放在相应章节下，`name` 与源文件路径去掉 `cases/` 和扩展名后相同。`rule` 对应章节三级标题的编号。每条规则应有通过和拒绝的例子。`origin` 只给由旧用例迁来的场景，映射和阶段由 [test_coverage.py](harness/test_coverage.py) 核验。
6. 新差异先按失败处理。复现后，在 [gaps.json](baselines/gaps.json) 按完整用例名登记 `reason` 与精确 `observed` 数组，保留原来的目标诊断。检查两个模式的结果并更新差异索引。若后续已修复，审查后移除过期记录。一次改动若涉及多个用例，逐项确认。

## 独立于类型规则的已知问题

| 输入 | 当前观察与复核方式 |
| --- | --- |
| `syntax/hexadecimal_float` | 十六进制浮点数在编译阶段得到语法错误。要求精确匹配编译器输出 |
| `syntax/shebang`、`syntax/utf8_bom` | 原文件经 `run` 字符串加载时分别在首字节失败。仍要求生成 Lua 能被加载并输出预期内容 |
| `invalid/continue_outside_loop` | 循环外的 continue 被错误编译成 `goto continue`。精确核对含换行的产物，目标是拒绝且不创建输出。首次正确拒绝后复核具体诊断，替换暂用的 `syntax` 类别 |
| [LSP 版本混入](integration/fixtures/version_race.lua) | 在第二版分析期间送入第三版语法错误。第二版类型诊断随后被标为第三版再次发布。用真实处理器和异步队列核对完整事件，第四版须清空。独立的 stdio 测试还检查初始化、连续编辑、最终发布、悬停、定位、补全、关闭及异常消息恢复 |

编译和运行问题在 `knownFailure` 中分别保存 `phase`、`reason` 和 `observed`，只作用于指定阶段。其余阶段照常验证。这里未引入增量检查机制，也未设定性能或行覆盖率门槛。
