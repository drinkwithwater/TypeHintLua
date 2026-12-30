# 类型运算性质测试

先查[八种运算的定义](../../docs/type-spec/operations/00-foundations.md)，再用[性质索引](../../docs/type-spec/operations/10-algebraic-laws.md)确定适用条件和反例。[登记表](catalog.json)把每组检查关联到运算名、前七章规则、探针、断言范围和缩减方式。一个组可以对照多条规则。见[审查索引](../../docs/type-spec/operations/audit.md)中的证据强度、待决问题和故障注入对照。

## 从一个反例开始

在仓库根目录运行。首次运行用默认构建。后面的 `--no-build` 假设已有对应的可执行文件。

```sh
python test.py --properties --filter STR-04
python test.py --no-build --spec-strict --filter function_witness
python test.py --no-build --list --properties
python test.py --no-build --properties --filter Overlap
python test.py --no-build --filter OBJ-04
python test.py --no-build --filter properties.test_
```

第一条命令核对同一个函数能否同时满足两个互不包含的签名。当前两个签名都接纳它，检查器却把交集判空，回归模式会列出 `KNOWN_GAP`。第二条命令运行[对应程序](../cases/conformance/algebra/function_witness.thlua)，类型检查应在严格模式失败，运行仍会打印 `true`。二者能定位到同一问题。

`--properties` 只运行登记的 65 组性质。省略时全套还包含测试器自测、原语言场景、内部探针和集成测试。`--filter` 对编号、运算名、规则号等做区分大小写的子串匹配。按规则筛选时可同时选中语言用例和多个性质。空选集报错。原有 G01–G21 也可用 `python goal/run.py --strict` 独立运行。

## 验证依据与边界

| 组 | 预期从哪里来 | 观察什么 |
| --- | --- | --- |
| FIN-01 至 03 | [带标签集合及宽类型表](finite.py) | [真实类型对象](finite.lua)的成员、身份、包含、交叠、联合、交集与真假投影，及闭合表上的代数性质 |
| STR-01 至 04 | [字段、参数与返回元组的要求](structures.py)和可构造的共同值 | [结构查询](structures.lua)的方向、对象复用、创建顺序、关系发布前后及再次查询 |
| CTX-01 至 03 | [已登记源程序和 G10](contexts.py) | 写入权限、显式转换、条件分支、同一次调用的关联返回、等待和重试 |
| SRC-01 与 02 | [受限的程序构造规则](sources.py) | 非成员写入的漏报、只改变创建顺序时的诊断差异 |
| TUP-01 至 06 | [完整序列集合](tuple_model.py)与[语境调整](tuples.py) | [签名与返回元组](tuples.lua)的分支、读出、双向包含、重复查询以及单独执行的 Lua 序列 |
| GRAPH-01 至 07 | [即时依赖、候选节点对与具体表图](graph_model.py)及[局部图输入](graph_cases.py) | 声明诊断、[结构与签名](graphs.lua)的双向查询、[调度与重试](graph_state.lua)的事件、发布和异常状态 |
| GRAPH-08、12 | [有向签名义务](graph_signatures.py)与[有界生成](graph_generated.py) | [回读签名和比较路径](graph_signatures.lua)，固定样本另查共同函数与表 |
| GRAPH-09 | [读取、授权和获准写入](graph_permissions.py) | [表身份与操作](graph_permissions.lua)，另查真实类型关系和交集 |
| GRAPH-10 | [等待者终态和事件一致性](graph_recovery.py) | [发布、构造环、四种重试与调度前取消](graph_recovery.lua) |
| GRAPH-11 | [权限与结果方向](graph_combined.py) | [绑定接收者、标签分支和延迟字段](graph_combined.lua) |
| INST-01、02、10 | [位置替换与有界结构](inst_templates.py) | [实际模板](inst_templates.lua)的元数、首项、字段、签名、内外绑定、直接展开和重复构造 |
| INST-03、04 | [显式调用和实例隔离](inst_calls.py) | 独立程序的完整诊断与[方法体内的绑定和实例签名](inst_calls.lua) |
| INST-05、06 | [六类位置](inst_relations.py)与[代入后的序列](inst_tuples.py) | [双向关系与共同值](inst_relations.lua)、[泛型签名构造和比较](tuples.lua) |
| INST-07 | [有限实例图与载荷](inst_recursive.py) | [回边、周期和增长前缀](inst_recursive.lua) |
| INST-08、09 | [环境、绑定与每个请求的结局](inst_state.py) | [同键及别名重查、等待、发布和失败](inst_state.lua) |
| INST-11、12 | [等价替换、捕获与有序实参](inst_reuse.py) | [真实模板与函数](inst_reuse.lua)的深层载荷、身份、实参就绪和接收者 |
| INST-13、14 | [固定形参的具体签名与使用时机](inst_universal.py) | [函数族与显式取用](inst_universal.lua)的逐点关系和函数体诊断 |
| INST-15、17 | [非根回边与有界生成](inst_cycles.py) | [递归实例](inst_recursive.lua)中两种长度的前缀、重复调用、完整标签与双向比较 |
| INST-16 | [活跃环境的多键等待和重试](inst_recovery.py) | [共享依赖与主调度](inst_recovery.lua)的每个请求、诊断及撤销 |

[宿主](host.py)在临时目录执行仓库内的观测脚本，或者检查一份独立程序。内部查询使用被测版本实际创建的类型管理器。结构对照固定左右对象的含义，在新会话里分别改变创建顺序和首次查询方向，保留反向与重复查询。不可将跨会话编号相等当成对象相同。

FIN-01 的六个标签包含整数 1、浮点 1.0、False 和 Nil。模型先独立计算期望，再组合实测的闭合运算表。若表项有误，依赖它的后续性质会标为 `blocked`。报告中的 `checks` 和 `planned` 统计断言，一次成组对照可以包含多个值。只有满足传递律前提的组合才计入该性质。有限枚举不保证无限值域、任意函数交集、递归类型或跨语句副作用也成立。报告另列 `deferred`，这些范围不计入通过数。

## Hint Space 的实验范围

[规则和性质索引](../../docs/type-spec/hint-space/properties.md)使用独立的操作集合。SPACE-01 至 06 观察词法查询与名字空间，07 至 13 检查求值、递归、模板和模块，14、15 比较两种测试侧求值器，16 观察真实发布顺序，17 比较真实 LSP 的程序点，18 核对[任务取消和失败传播](space_schedule.lua)。默认共 724 项断言。每条历史内的相关断言成组缩减，各历史独立缩减。

```sh
python test.py --properties --filter SPACE-
python test.py --no-build --spec-strict --filter HS-08
python test.py --no-build --generate 12 --seed 1729 --filter SPACE-
python test.py --release --generate 120 --seed 527 --depth 4 --width 4 --filter SPACE- --spec-strict
```

SPACE-06 的默认回归使用逐步审阅并写入 [reviewed](space_names.py) 的 12 条固定历史。每条都必须与差异登记中的输入和整组失败完全一致。指定生成参数会另行搜索 06、13、15，分别以帧和键、转发层数与读者、作用域和键为界限。即使种子与发现问题时相同，生成记录也不能享受固定差异放行。预期 SPACE-06 的显式搜索会返回非零，具体偏差及缩减方法见[阶段审查](../../docs/type-spec/hint-space/review.md)。

## 检查范围与回放兼容

默认的 FIN-01、STR-01、STR-02、STR-03、INST-16 使用 `instance.plan` 末尾带 `-v2` 的观测方案。回放旧文件时保留原来的比较项目与计数。这个版本区分哪些断言参与比较，和记录格式的 `version`、生成器的 `generation.version` 分别维护。使用新方案检查同一性质时按编号运行。

- FIN-01 的有效前提由独立集合模型选出。只有基础表本身完整、确有基础断言不一致时，才可停止依赖该表的后续组合。少跑或多跑一项、用失败数掩盖漏跑，都会按工具错误处理。
- STR 组从真实类型对象回读字段与签名。可比签名检查返回的精确类型。不可比签名对照交集、交叠布尔值和返回载荷，任何精确结果须先满足两边。只有符合 STR-04 那样的独立共同值证据时，才对相应样本要求非空。
- TUP 组可用 `python test.py --properties --filter TUP-` 单跑。JSON 中的 `evidence` 注明来源和模型见证，`[]` 是空序列，`null` 表示该项没有见证。构造失败保留精确错误，只排除依赖该失败的查询。详见[元组证据矩阵](../../docs/type-spec/tuples/README.md)。
- GRAPH 组可用 `python test.py --properties --filter GRAPH-` 单跑。`python test.py --filter REC-` 同时运行 51 份语言输入的 153 个步骤。默认十二组共 8,150 项断言。`evidence` 中的候选对、剔除轮数及读见证来自独立模型。`lr` 表示左包含右。原始查询和组别范围见[递归证据矩阵](../../docs/type-spec/recursive/README.md)。
- INST 组可用 `python test.py --properties --filter INST-` 单跑。默认 1,610 项中实际执行 1,606 项。INST-06 只有在指定侧构造失败、预期形状和实际错误均可核实时，才允许扣除该样本两项下游比较。INST-16 的 80 项包括主调度失败和取消时两个读者各自的结局、等待关系清理和通知顺序。[分组与复现](../../docs/type-spec/generics/README.md)列出全部前提。
- 默认 65 组计划 1,214,299 项断言，当前执行 1,214,279 项，20 项受阻。FIN-01 占 1,195,409 项。分组对照、重复组合和独立语言输入分别计数。见[有限域的计数方式](../../docs/type-spec/operations/10-algebraic-laws.md)。

## 生成与回放

```sh
python test.py --release --generate 120 --seed 527 --depth 4 --width 4 --spec-strict
python test.py --no-build --release --seed 527 --filter STR-03
python test.py --release --generate 120 --seed 527 --depth 4 --width 4 --filter GRAPH- --spec-strict
python test.py --release --generate 120 --seed 527 --depth 4 --width 4 --filter INST- --spec-strict
```

日常运行用种子 1729，FIN-03、STR-03、TUP-06、GRAPH-07、GRAPH-12、INST-10、INST-17、SPACE-13、SPACE-15 各生成 12 份样本，深度和宽度均为 3。指定任一生成参数会只选生成组。每组样本数允许 1 至 120，深度与宽度允许 1 至 4。TUP-06 的深度限制形参个数与固定前缀长度，宽度限制每侧分支数。重复尾部另记，禁止把深度当作尾部允许的最大长度。GRAPH-07 每侧最多 `2 ** depth` 个不同节点，每个节点有一个 next，整侧另有至多 width 条 fork 边。图内回边不消耗新的节点预算。GRAPH-12 对同形的两侧重编号，最多改变 width 个载荷。节点上限仍为 `2 ** depth`，混合方向另限最多 4 个，见[生成边界](../../docs/type-spec/recursive/08-composition-tests.md)。INST-10 的宽度限制形参与引用位置数，深度限制包装层数，八类结构轮换覆盖。INST-17 以深度和宽度的较小者约束每侧节点数和形参数，每次启动最多测 30 份，分会话构造。[图与前缀实验](../../docs/type-spec/generics/08-orbits.md)记录覆盖条件。一次内部观测的默认进程超时为 60 秒，INST-07、15、16、17 的上限为 30 秒，一份源码检查为 30 秒。无有效样本、输出缺失、超时和异常都不能通过。

每次命令会覆盖同模式的 `target/test-results/regression.{json,md}` 或 `spec-strict.{json,md}`。终端和报告同时给出 `target/test-results/properties/` 下的回放文件。文件名包含内容摘要，原例和缩减结果分别保存。记录包括格式版本、性质编号、具体输入、被测二进制摘要和观测，生成组另有生成器版本、种子、规模和样本序号。需要长期保留的记录应在清理 `target/` 前另存。

将下面的 `FILE` 换成终端或报告中列出的 JSON 文件路径，也可直接复制报告中非通过项的命令。

```sh
python test.py --no-build --replay FILE
python test.py --no-build --replay FILE --spec-strict
python test.py --no-build --replay FILE --shrink --shrink-budget 64
```

回放读取实际输入，无需再次生成，不接受生成参数。有生成参数的原例须按顺序保存 `s1` 至 `sN`，并符合记录的深度和宽度限制。缩减后可保留有序的非连续编号，`parent` 和 `assertion` 成对出现。重放子例后仍记录这两项，原文件可单独归档。用 `--release` 或 `--binary` 选择被测版本。文件中的数据不能指定宿主命令、脚本或放行规则。CTX 组源程序快照必须匹配仓库登记的输入，SRC 组由受限字段重建程序。GRAPH-01 只接受登记的声明和诊断，其他 GRAPH 组检查图、步骤及会话序列。INST 固定组只接受已登记样本及保持顺序的子集，INST-10、17 必须带有生成元数据，位置引用和结构层受限。回放对照已有观测时，`reproduced` 表示断言、计数与受阻情况是否精确重现。即使重现成功，仍按本次选择的模式判定。断言结果发生变化时保留 `previous`，不对变化后的失败继续缩减。

**实现与轨迹。** INST-07 仍按原来 91 项作精确回归，报告的 `implementationChecks` 列出其中 15 项固定的回调次数、身份及前缀构造方式。它们改变时 `implementationDrift` 单独列出，`semanticFailures` 报告其余失败。实现漂移会触发回归调查，不能登记为允许的语言差异。

INST-08、09 和 INST-11 至 17 的新回放为版本 2，`result.trace` 保存每个样本的描述性记录。输入与轨迹先经各自的校验器检查。回放已有轨迹时，`traceMatches` 单列观察值是否相同。仅此值为假时仍须复核轨迹，不据此判语言违例。`reproduced`、已知差异比对和缩减只比较断言结果。缺少必需阶段、篡改字段或计数越界仍报错。版本 1 的旧文件可按原始断言回放，不为旧记录虚构新轨迹。INST-11 至 17 没有采用记录格式版本 1 的断言记录，删去轨迹同时降级为格式版本 1 的比较结果也会被拒绝。INST-16 的 72 项旧方案和 80 项新方案都采用记录格式版本 2。生成器元数据的版本仍为 1。

## 分别缩减与成组缩减

```sh
python test.py --no-build --properties --filter SRC- --shrink
python test.py --no-build --properties --filter SRC-01 --shrink --shrink-budget 1
```

[缩减器](replay.py)首先重新运行原例。每个候选必须更小、合法且保持目标断言的失败。每次变动都重新求预期，最终接受的缩减结果会脱离候选缓存复跑。

- **独立断言**　SRC-01 的 `number` 和 `string` 各自从完整原例开始。删去前一条写入后允许后续断言行号移动。原始、缩减后的整例诊断各自保留准确行列、级别、消息及重复次数。删去 False 导致内部错误的候选会被拒绝。
- **关联断言**　SRC-02 的 `creation-order` 同步删去两边的 `spare` 字段，保留相反的创建顺序、相同查询及两边的诊断。STR 的会话序列不能拆掉预热步骤。STR-04 必须保留共同函数和双向判断。
- **元组断言**　TUP-01、02 按独立断言缩减。TUP-03、04、06 要求同一样本的失败组合保持一致，TUP-05 保留六种语境。生成组还可尝试移除分支、简化位置、删除尾部。不允许把仅重复查询时出现的错误缩成首次查询也报错，详见[自测](test_tuples.py)。
- **递归断言**　GRAPH-01、02、05 可按独立声明、图对或实验缩减。GRAPH-03、04、06、07 按样本保留完整失败组合。GRAPH-07 还会尝试移除分叉、简化载荷和绕过节点。每次重建可达图，核对冲突路径和回路条件。验证见[独立与关联故障自测](test_graphs.py)。
- **专项审查**　GRAPH-08 至 12 按完整样本保留同一失败组合。分别核对[签名路径](test_graph_signatures.py)、[别名及写入](test_graph_permissions.py)、[所有请求与事件](test_graph_recovery.py)、[组合阶段和生成边界](test_graph_combined.py)。GRAPH-12 还可成对删除不影响方向、冲突路径与环的前缀。迁移前的 GRAPH-10 可缩减出两份创建顺序不同的子例。当前该组已通过，可用 `python test.py --properties --filter GRAPH-08 --shrink --shrink-budget 64` 复核签名样本的缩减。
- **泛型断言**　INST-01、03 的独立断言分别缩减，其余 INST 组按样本保留整套关联观察。见[位置与计数故障](test_inst_models.py)、[接收者](test_inst_calls.py)、[递归实例](test_inst_recursive.py)和[请求终态](test_inst_state.py)。用 `python test.py --properties --filter INST-06 --shrink --shrink-budget 64` 取得四个单独的反例，构造失败的两个子例各保留两项受阻。
- **泛型审查**　INST-11 至 17 以样本为单位，保留关联观察。故障对照见[等价与复用](test_inst_reuse.py)、[泛型赋值](test_inst_universal.py)、[递归与轨迹](test_inst_cycles.py)和[多键等待](test_inst_recovery.py)。INST-16 的样本包含入队顺序，缩减时须保留。

`--shrink` 默认每组最多尝试 32 个新候选，`--shrink-budget` 可设为 1 至 500。同组断言共用预算。查看报告中的 `shrink.reductions`、`attempts`、`unprocessed` 及每项的 `stop` 和 `replay`。子记录的 `parent` 和 `assertion` 指回原例和目标。`budget-exhausted` 表示可以增加预算继续排查，`no-smaller-candidate` 只表示当前规则未找到更小的候选。两者都不保证全局最小。

## 如何固化一个新反例

1. 用原例和缩减后的记录各自回放，检查失败是否稳定。对照适用前提、完整诊断和查询历史。超时或宿主异常应按 `ERROR` 排查。
2. 若能用普通程序表达，将用例放入 [cases](../cases/)，同步 [manifest.json](../cases/manifest.json) 和规范依据。沿用旧场景时保留原有的行内诊断标记。可执行的反例同时检查擦除后的运行结果。
3. 为性质提供独立预期和固定输入。若新增编号，同步 [catalog.json](catalog.json)、[性质索引](../../docs/type-spec/operations/10-algebraic-laws.md)、[适配器登记](suite.py)及测试器自测。保持断言编号稳定，先检查完整输入，再按依赖关系选择缩减单位。
4. 经人工复核后才能把当前实现的差异和原因登记到[性质差异表](gaps.json)或[语言差异表](../baselines/gaps.json)。保留规范目标。不能按种子、规则号或相似消息放行。新生成的反例和改变过输入的缩减结果仍会报 `REGRESSION`。
5. 重跑回归与严格模式。回归只放行完整匹配的 `KNOWN_GAP`。严格模式要求达到目标。已登记的差异消失时报告 `RESOLVED`，回归失败以提示审查并清理过期记录。其余结果和完整命令见[测试指南](../README.md)。
