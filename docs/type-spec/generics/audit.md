# 第 07 章验收与后续边界

> 本文保留迁移前的实测。INST-09、INST-16 现在均已通过。INST-16 当前增加了读者终态和通知顺序的检查，仍可回放旧版 72 项。见[统一调度后的性质基准](../README.md#统一调度后的性质基准)。

[主章](../07-generics.md)规定一次实例化的承诺。[规则与性质矩阵](README.md)列出 66 个程序、10 组性质和各自的前提。全套新增 244 项 Python 测试，来自 198 个语言步骤、10 个性质组和 36 项测试器自测。新增 9 个语言差异、3 个性质组差异。按影响计数，同一原因可以对应多个输入。

## GP1　基线与已有证据

基线为 `49490b8a0ea94e9cb725095912d654e977b1cec5`，开始时工作区干净。先用锁定依赖构建并测试两种配置，复制原有规范、测试输入和运行入口，在隔离目录用相应二进制复跑两种模式。与[第 06 章复核记录](../recursive/review.md)逐项对照。原来 30 组计划 1,211,965 项，实际执行 1,211,949 项。TUP-03 和 TUP-04 分别受阻 14 和 2 项。

| Windows 构建 | 本次验收的二进制 SHA-256，前后相同 |
| --- | --- |
| debug | `99367c645acc870484610fb494ff248057c76fc02c54a077ddcabe258cd2f9c1` |
| release | `14209f542ae74cb31fd0d4567b34c5aab9780cb0b2ddaf315027993f056f5a74` |

这些摘要只标识本次本机构建，不要求其他路径或平台复现二进制字节。原有[迁移来源](../../../test/migration.json)及[正式清单](../../../test/cases/manifest.json)均保留。下表的输入名相对 `test/cases/`，同名指迁移来源与当前名称相同。

| 原有输入 | 来源 | 原验证阶段 | 本轮补上的对照 |
| --- | --- | --- | --- |
| [hints/generic_identity](../../../test/cases/hints/generic_identity.thlua) | 同名 | 编译、检查、运行 | 省略、类型实参与普通值错误分开 |
| [hints/generic_multiple_parameters](../../../test/cases/hints/generic_multiple_parameters.thlua) | 同名 | 编译、检查、运行 | 按位置改一项，检查交换的两个结果 |
| [hints/template_pair](../../../test/cases/hints/template_pair.thlua) | 同名 | 编译、检查、运行 | 改名、重复、忽略、捕获与手写展开 |
| [regression/extensions/generic_argument_reject](../../../test/cases/regression/extensions/generic_argument_reject.thlua) | types/generic_argument_reject | 编译、检查 | 先有正确签名，再定位值参数冲突 |
| [regression/extensions/template_reject](../../../test/cases/regression/extensions/template_reject.thlua) | types/template_reject | 编译、检查 | 参数与首项的类型转换失败 |
| [invalid/empty_generic_args](../../../test/cases/invalid/empty_generic_args.thlua) | 同名 | 编译拒绝 | 区分空语法与未传足类型参数 |
| [invalid/unclosed_generic_args](../../../test/cases/invalid/unclosed_generic_args.thlua) | 同名 | 编译拒绝 | 与解析成功后的错误隔离 |
| [invalid/unclosed_generic_parameters](../../../test/cases/invalid/unclosed_generic_parameters.thlua) | 同名 | 编译拒绝 | 与声明成立后的实例错误隔离 |

`syntax/generic_for`、`syntax/continue_generic` 检查迭代语法，不计入语言泛型证据。[上游案例分类](../references.md)记录本地 TypeScript 4.9.5 的五个参考问题。正式运行不依赖上游工具链。

## GP2 至 GP4　哪一步可以作出结论

| 问题 | 取证方式 | 结论边界 |
| --- | --- | --- |
| 两条路径是否得到预期字段及签名 | [最小程序](../../../test/cases/conformance/generics/binding_swap.thlua)逐项手算。将 Pair 的实参单独调换，另测字段仍为整数和字符串 | 原程序打印 ok、7。调换后的独立实验在初始化处报 `type cast fail`。函数的少参、值冲突和结果冲突见 INST-03 |
| 名字、回调与发布 | [NameReference](../../../thlua/space/NameReference.thlua)与[TemplateCom](../../../thlua/space/TemplateCom.thlua)定位源码路径。INST-01 检验元数和首项，INST-08、09 再查执行、发布及等待 | 结果转换失败与得到结果后使用错误分开。别名与先用后定义见 GEN-01、02 |
| 声明、方法与显式应用 | [ParseEnv](../../../thlua/code/ParseEnv.lua)加入接收者，[HintGener](../../../thlua/code/HintGener.thlua)分别生成 CAST_HINT 和 META_INVOKE，[InstStack](../../../thlua/stack/InstStack.thlua)打包实参 | INST-04 读回八个会话的绑定、签名和调用结果。源程序另验擦除后的对象身份及返回项 |
| 函数体何时需要成立 | 使用返回常量 1 的函数，分别调用 Integer 和 String，再改变顺序及目标变量 | 对每个实际使用的实例要求成立。未使用、只给目标签名、纯变长零参数及 open、Pfn、类工厂另作[边界实验](02-calls.md) |
| 实参等价能否替换 | 固定结构模板与能观察身份的模板使用同形不同对象 | INST-02、08、10 的结构结论要求绑定及捕获稳定、结果只取决于结构。可观察身份的回调可以区分两种输入 |

GEN-03、04 的三项差异直接涉及用户显式实参。`id(7)` 和 `a:echo(7)` 未报缺参，仅在结果位置出现 T 时则在定义处报类型未设置。要求显式给出用户参数，不能由已有推导路径反推允许省略。缺参消息 `explicit type arguments required` 是本轮为目标清单选定的可复核措辞。

## GP5 至 GP7　已有问题在实例化后的表现

- **权限与交叠。** GEN-05 有三份越权程序被接受。优先关注 [view_cast](../../../test/cases/conformance/generics/view_cast.thlua)，经 `@>` 取得写权限后能把整数别名看到的值改成小数。INST-05 的 54 个有序对中，有十对的两个方向均把存在共同实现的函数判为互斥。模板和直接展开的形状一致。对应[对象规则](../04-objects.md)和[函数交集](../operations/function-intersections.md)。
- **完整元组。** GEN-06 有三份差异。INST-06 中固定尾项和共同覆盖各有一次有向比较不符。另有两次构造失败，无法回答随后四项比较。对照 [TUP](../tuples/README.md) 和 [REC-06](../06-recursive.md)，已有不含泛型替换的相似反例。
- **递归。** GEN-07 与 INST-07 当前输入均符合对应目标。Id 与 Box 只观察四层外部回调，分别得到载荷深度 `0,0,0,0` 和 `0,1,2,3`。没有把包装增多当成结构增长。该实验未证明任意实例都能有限完成。
- **失败后谁会恢复。** INST-09 的正常发布对照通过。回调抛错、非法结果和即时循环后，原请求、同键并发、重读、重试及共享依赖观察到未结束的等待。循环另有一处事件单侧登记。共 10 个阶段不符。无关实例及新环境成功不能解除原请求的义务。详见[等待路径](05-state.md)及 [GRAPH-10](../recursive/07-recovery.md)。

以上各项精确观测分别保存在[语言差异](../../../test/baselines/gaps.json)和[性质差异](../../../test/properties/gaps.json)。构造阶段、关系阶段与调度阶段有独立证据。症状相近尚不足以断定底层原因相同。

## GP8　生成、反例和测试器自测

日常种子 1729 的十二份输入覆盖八种结构层，84 项均通过。release 严格模式下以种子 527、深度 4、宽度 4 生成 120 份，840 项均通过。82 份调换实参会改变结构，50 份至少一个位置重复使用。两份报告各自在新 debug 进程回放成功。生成域只包含[受限结构描述](01-templates.md)。

把本次 debug 报告的固定反例交给 release 进程，以 64 次候选为预算缩减每组。再用新 debug 进程逐份回放子例。所有原例精确复现，所有子例都重现各自的失败组合。各组未处理数为零。

| 原例 | 尝试 | 子例数 | 每份子例保留的观察 |
| --- | ---: | ---: | --- |
| INST-05 | 35 | 10 | 每份 5 项，左右查询各一次不符，两边的实参、结构和重查保留 |
| INST-06 | 10 | 4 | missing、cover 各 4 项。merge、shared 各实测 2 项、受阻 2 项。每份一个不符 |
| INST-09 | 4 | 3 | throw、invalid、cycle 各 11 项，分别有 3、3、4 个阶段不符 |

原例按 `KNOWN_GAP` 报告。17 份子例均按 `REGRESSION` 退出，不能沿用原输入的放行记录。停止原因 `no-smaller-candidate` 只针对当次候选。改动前归档的 GRAPH-05 和 TUP-03 均在新进程精确重现。

[位置、关系与计数自测](../../../test/properties/test_inst_models.py)另给 INST-01 注入两处独立的结果错误。父文件含 15 项和 2 处失败，分别从完整输入缩成两份各 1 项、1 处失败的文件，在新进程核对。此处用故障替身。[函数与方法](../../../test/properties/test_inst_calls.py)、[递归实例](../../../test/properties/test_inst_recursive.py)和[等待终态](../../../test/properties/test_inst_state.py)覆盖漏查、错位、伪造发布、缺少阶段与只在重试时出现的错误。自测数量依次为 12、9、7、8。

## GP9　双模式验收

| 运行范围 | Python 项数 | PASS | 已知规范差异 | 其他已知问题 | 回归 / 严格退出码 |
| --- | ---: | ---: | ---: | ---: | --- |
| 原基线，两种构建各跑两种模式 | 864 | 810 | 49 | 4 项编译或运行、1 项 LSP | 0 / 1 |
| 本轮，两种构建各跑两种模式 | 1,108 | 1,042 | 61 | 与原基线相同 | 0 / 1 |
| 只筛选 GEN- | 208 | 196 | 12 | 0 | 0 / 1 |
| 只筛选 INST- | 10 | 7 | 3 | 0 | 0 / 1 |

以原 ID 对齐结果，比较状态、预期与真实诊断、失败断言、计划数、执行数、受阻原因和模型证据。原 864 项无变化，旧清单、性质登记和两份差异表的已有条目保持原值。七章共 228 份规范程序、32 条规则。40 组性质计划 1,212,764 项，实测 1,212,744 项。20 项受阻由原有的 16 项和 INST-06 的 4 项组成。严格模式的 61 个失败项与两份差异表中的 48 份语言输入和 13 个性质组逐一对应。

```sh
python test.py --list
python test.py
python test.py --spec-strict
python test.py --release
python test.py --release --spec-strict
python -m unittest discover -s test/properties -t test
python -m unittest discover -s test/harness -t test
python goal/run.py --strict
python test/rust_cli.py
cargo test --locked
git diff --check
```

另行验证的 127 项性质自测、19 项框架自测、21 项内部探针、11 项 CLI 与 4 项 Rust 测试均通过，不再重复累加到全量数字。筛选、生成和缩减在隔离副本中用 `--binary` 指向对应构建，等价命令见[索引](README.md)。报告与回放保存在本地 `target/`，可用相同输入再生成。改动限于本规范目录和 `test/`。

## 给第 08 至 10 章的交接

| 章节 | 可以沿用 | 有条件使用 | 尚待决定 |
| --- | --- | --- | --- |
| 08 类型收窄 | 实参代入后的完整返回分支、位置、标签和数量 | 同一次调用才有分支关联。相同实例的下次调用、经过可写别名的字段重读需要新证据 | 副作用、别名写入与守卫后的失效范围 |
| 09 推导机制 | 区分显式类型参数、隐式接收者、普通参数和每个已用实例的函数体 | 复用依赖已完成且稳定的签名。内部推导支路只作现状依据 | 未使用声明是否全称检查、未实例化泛型间赋值、纯变长零实参的写法以及 Open、Auto、Seal 的时机 |
| 10 类型计算环境 | 声明作用域、管理器、实参顺序、就绪状态与等待者各自记录 | 捕获稳定、身份与时序不可见、依赖未变才能按结构复用 | 可变捕获冻结或重求值、撤销与跨编辑失效、增长预算和诊断归属 |

现有实验没有测量真实编辑器延迟、增量速度或大工程吞吐量。也未决定函数效果系统如何表示永不正常返回。
