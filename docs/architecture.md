# TypeHintLua 架构与源码阅读导引

本文记录已从当前源码核实的结构、调用链和阅读要点，供首次接触项目或缺少历史上下文时使用。它不是完整的语言规范；细节以实现和回归用例为准。构建与分发说明见 [Rust 主程序文档](../rust/README.md)，贡献约定见 [AGENTS.md](../AGENTS.md)。

## 1. 先建立整体认识

- **类型计算复用 Lua 本身。** Hint Space 中用 Lua 的函数、表、循环和分支组织类型计算；`Struct {...}`、`Union(...)`、`Template(function(...) ... end)` 是提示环境中的构造器调用，不必分别设计一套类型计算语法。类型对象及其关系规则仍由检查器实现。
- **同一源码有两种生成结果。** 编译运行时擦除提示，得到用户程序的 Lua；检查时保留提示中的 Lua 计算，把普通程序改写为类型、符号和控制流分析操作，两者组成可执行的 Lua typing code。执行它推进静态检查，普通用户调用则按分析语义处理。
- **语言实现主要由 thlua 自举。** `thlua/` 中的解析、类型检查和编辑器业务是阅读重点。
- **Rust 是宿主与分发入口。** `rust/` 管理 Lua VM、模块嵌入、原生能力桥接、CLI 和 LSP 传输，并未重写类型推导算法。
- **启动编译器是普通 Lua。** `thlua/code/ParseEnv.lua` 可以先由 Lua 加载，再用于编译其余 `.thlua` 模块，因此启动不依赖已有的 thlua 可执行文件。
- **编译与类型检查是独立操作。** `compile` 转换源码，`check` 执行类型分析，`run` 转换后执行用户代码；`run` 不会自动先完成类型检查。
- **仍然使用 C 实现的 Lua 和 LPeg。** Lua 由 mlua 的 vendored 依赖构建，仓库只保留 LPeg 源码及三份 Lua 公共头文件。旧 luv、lpath、RapidJSON 等原生实现已经移除。

上述两种空间是理解项目的首要线索。最小示例、生成行为、提示环境以及与其他语言的比较见 [核心设计：用 Lua 计算类型](core-design.md)。其中 `lua` 是提示中访问宿主 Lua 库的入口，`_G` 是类型根名字空间；`$expr` 取得分析所得类型。这些区别也适用于阅读检查器自身的 `.thlua` 源码。

## 2. 阅读 thlua 时常见的记号

| 写法 | 阅读方式与注意事项 |
| --- | --- |
| `const value:Integer = 1` | 带类型提示的局部声明；转换后的 Lua 使用 `local`。不要把编译成功当作类型检查通过。 |
| `function f(a:Integer):Ret(String)` | 参数与返回值提示；Lua 多返回值相关逻辑集中在 `tuple/`。 |
| `(@let.A = Struct {...})`、`(@do ... end)` | Hint Space 中的赋值、调用或代码块，用于构造类型和提示。 |
| `$value` | 在提示空间中取得表达式的类型信息，类似 `decltype` 的阅读方式。 |
| `let`、`namespace()` | 类型提示所用的名字空间与引用机制；入口是 `space/LetSpace.thlua` 和 `NameReference.thlua`。 |
| `import("module")`、`import($module).clazz` | 获取模块关联的类型空间；结合 `CodeRuntime:import` 阅读，不要直接等同于宿主 Lua 的 `require`。 |
| `value @ T` | 协变转换：以能够包含原类型的目标类型来看待该值。 |
| `value @! T` | 忽略 nil 的协变转换；属于不安全提示。`nil @! T` 在执行代码里仍是 nil，不会创建 T 的实例。 |
| `value @> T`、`value @? T` | 分别表示逆变转换、强制转换；不能把所有 `@` 写法统一解释为同一种断言。 |
| `value!` | 排除符号或索引结果中的 nil 情况。 |
| `f@<T>(value)` | 泛型参数；类型模板还可以通过 `Template(function(...) ... end)` 定义。 |
| `function.open`、`function.nocheck` | 函数检查模式提示。具体行为应继续追踪函数类型与 stack 实现，不能按其他语言的同名概念推断。 |
| `function:class(T)`、`{.class ...}` | 类构造及实例表相关提示；`thlua/class.thlua` 同时包含真实的 Lua 类辅助逻辑和类型提示。 |

最直接的语法样例是 `examples/1_1_syntax_hint.thlua`、`1_2_syntax_cast.thlua`、`3_template.thlua`；根目录 `README.txt` 保留了更完整的中文语法说明及历史用法。当前核心设计与提示环境以 [核心设计](core-design.md) 为准，构建、分发和命令行以 [Rust 主程序文档](../rust/README.md) 为准。

## 3. 两条代码生成路径

```mermaid
flowchart TD
    Source[thlua 源码] --> Parser[ParseEnv / LPeg]
    Parser --> Lua[供程序执行的 Lua 源码]
    Parser --> AST[保留提示信息的 AST]
    AST --> Env[CodeEnv / HintGener]
    Env --> Typing[供类型分析的 typing code]
    Typing --> Runtime[CodeRuntime / Stack / Type / Space]
    Runtime --> Diagnostic[诊断与编辑器查询信息]
```

### 转换为执行代码

`rust/main.rs` → `Runtime::compile` → `ParseEnv.compile` → `ParseEnv.parse` → `ParseEnv:genLuaCode`。

LPeg 解析规则位于 `thlua/code/ParseEnv.lua`。解析过程同时构造 AST 和代码变换信息，输出 Lua 时移除类型提示，并处理 `const`、`continue` 等扩展。`compile` 成功返回 Lua 字符串，失败返回 `nil, message`；底层 `parse` 成功返回 `AST, luaCode`，失败返回 `false, errorNode`。

### 生成并运行类型计算脚本

`rust/check.lua` → `CodeRuntime:startCheck` → `ScheduleManager:startSchedule` → 根任务中的 `_cacheLoadFile` → `CodeEnv.new` → `CodeEnv:callTypingFn`。

`CodeEnv` 内部会调用 `ParseEnv.parse`，补充节点位置和父子关系，运行 `SearchVisitor`、`SymbolVisitor`，再由 `HintGener` 生成 typing code。`CodeEnv:_buildTypingFn` 使用 Lua `load` 加载该脚本；`callTypingFn` 传入节点列表、分析栈和全局项，得到用于后续分析的函数类型对象。

**typing code 与用户程序的执行代码用途不同。** 它调用分析栈上的类型操作，并处理提示空间。调试时可从 `CodeEnv:getTypingCode()` 观察生成内容，避免只检查擦除类型后的 Lua。类型检查期间会执行提示脚本，也要区分提示中的宿主函数调用与被分析程序的函数调用。

## 4. 类型检查模块如何协作

| 模块 | 已确认的职责与入口 |
| --- | --- |
| `runtime/CodeRuntime.thlua` | 组织单次检查，加载标准库和依赖模块，维护加载缓存，汇总诊断。`CodeRuntime` 是类型分析运行环境，不是 Lua VM。 |
| `type/TypeManager.thlua` | 创建与管理类型；细分类别位于 `basic/`、`union/`、`object/`、`func/`。集合、规范化、关系与等待边界见下文及 [类型运算契约](type-algebra.md)。 |
| `stack/` | 承接 typing code 发出的分析操作；从 `BaseStack.thlua` 及其 builder、context 继续追踪。 |
| `term/` | 表达式分析结果与变量条件。`RefineTerm` 保存类型及类型分支对应的 `VariableCase`，不仅是一个简单类型标签。 |
| `tuple/` | 函数参数、返回值和可变参数相关的元组表示。 |
| `space/` | 提示环境、名字引用、类型模板和延迟求值相关对象。 |
| `schedule/`、`utils/Future.thlua` | `ManagedCoroutine` 管理协程，`Future` 保存一次结果。`HintTask` 和 `SealTask` 继承 `TypeTask`，由 `ScheduleManager` 按类型依赖调度。 |

类型运算已拆分为：`HashableTypeSet` 收集可变成员，`FrozenTypeSet` 保存成员快照及延迟结果，`TypeSetInterner` 负责身份驻留和哈希冲突，`TypeCollection` 做语义规范化。集合身份相同不是类型语义等价的唯一条件；集合并/交/差按成员身份工作。

`findCoveringAtom` 返回覆盖分支见证，`containsAtom`/`includeAll` 返回 Boolean；`includeAtom` 保留旧见证协议，RefineTerm 已显式使用新名称。`IntersectionResult` 区分 empty、exact 和 overlap，防止把不可表示交集误当 Never。`safeIntersect` 是兼容适配，overlap 仍返回 false。`QueryContext` 隔离当前路径的包含与相交假设；最终对象关系才进入 TypeManager 的缓存。

`unionReady`/`intersectReady` 禁止隐式等待，`tryResolveType` 查询是否已有最终类型，`resolveType`/`resolveUnion`/`resolveIntersect` 可在注册任务内等待。`checkedUnion` 是解析联合的兼容名称。成员集合就绪与最终类型就绪仍分离，递归类型没有被强制全部展开。TypedObject 单次发布复制输入、公开字段查询返回快照；跨管理器类型不能混入集合或关系缓存。公开 API 的稳定性不禁止 Open/Auto 推导状态正常推进，也不提供增量失效机制。

`CodeRuntime:startCheck` 初始化 TypeManager、StackManager、SpaceManager，安排加载标准库和分析根文件，返回 `Future(Nil)`。诊断仍由对应的运行时保存。`StageApi` 的 `searchPath`、`parseFile` 和 `parseGlobal` 同步返回，`createAsync` 决定下一轮何时执行。

**等待发生在受管任务内。** CLI 向检查结果登记回调，Rust 排空队列后读取结果。LSP 的外层任务用 `pwait()` 等待，类型任务用 `ScheduleEvent` 记录阶段依赖，也能等待外部 Future。任务失败会把原错交给未发布阶段的当前和后续读者。取消则逐个恢复本轮挂起任务，只允许同步清理。主检查完成后，编辑器还能通过 `lateSchedule()` 继续按需计算。详见[任务、等待和取消](scheduling.md)。

**分阶段的类型构造共用一条 Lua 调用栈。** `TypeManager:deferType` 安排一次构造。`AsyncTypeCom:mergeMembersAwait` 先公开成员，归并后的候选类型可留在局部变量里继续校验，构造函数返回后才交付最终类型。对象键与字段描述、函数签名与函数体也分别有自己的就绪时点。直接等待类型阶段的方法保留 `Await` 后缀。需要保证同步完成的操作通过 `ManagedCoroutine.withoutYield@<T>` 在运行时约束整条调用链。

标准库的特殊之处：`thlua/global/*.thlua` 通常返回一段声明文本，检查器再把文本交给 `CodeEnv`。用户工程的 `throot.thlua` 则通过提示中的 `setPath(...)` 配置依赖搜索路径，并以 `require` 指定检查入口；不要把仓库自己的 `throot.thlua` 当成通用工程模板。

### 类守卫、接口与转换的边界（已复现）

`UMustType` 定义为 `Union(IAtomType, IUnionType, AsyncTypeCom, AutoHolder)`，前两项是结构接口，后两项是 `BaseTypeCom` 的子类。`BaseReadyType.is` 的守卫目标是名义类 `BaseReadyType`。类实现接口不表示接口的所有值都属于该类，因此该守卫的假分支不会删除整个 `IAtomType` / `IUnionType` 分支。`OpenFunction:lateInitFromIsGuard` 只有在守卫类型完整包含某个输入分支时，才不再为该分支产生 false 结果。

`InstStack:CAST_HINT` 对 `@>` 的检查为 `src:includeAll(dst) or dst:includeAll(src)`，要求至少一侧完整包含另一侧，并非只需存在相交分支。因此 `tryResolveType` 原来的 `vType @> AsyncTypeCom` 可以通过（源联合包含这个子类）；改为 `vType @> BaseTypeCom` 会失败（源联合不包含整个父类，父类也不包含两个接口分支）。这不代表 `AsyncTypeCom` 到 `BaseTypeCom` 的协变失效，也不能据原转换成功认定源类型只剩 `AsyncTypeCom`；`AutoHolder` 同样仍在联合中。

独立复现及对照见 [class_guard_interface_cast.thlua](../test/cases/regression/extensions/class_guard_interface_cast.thlua)：子类和两个子类的联合均可协变为父类；名义类守卫后直接转换到父类失败；将守卫目标改为接口本身后可正常收窄。`tryResolveType` 现先正向判断 `AsyncTypeCom.is(vType) or AutoHolder.is(vType)`，在真分支用 `(vType @ clazz.BaseTypeCom):getResultType()`，其余分支返回 `vType @> clazz.UAtomUnion`，避免把包含 `AutoHolder` 的值逆变为 `AsyncTypeCom`。用例同时验证该正向收窄及两种子类的结果读取；[G10](../test/internal/probes/10_union_can_wait.lua) 验证实际解析器对未就绪和已就绪 `AsyncTypeCom` / `AutoHolder` 的非等待查询。整工程自举检查仍有已有诊断，不能据此声称已全部通过。

## 5. Rust 启动、自举与兼容桥接

当前内部工具链的来源、工作区双版本验证与已知自检诊断见[自举演进规范](bootstrap/README.md)。开发版仍由 Cargo 直接嵌入源码。

1. `rust/build.rs` 扫描 `thlua/`，生成嵌入源码清单，并静态编译 LPeg；`.d.thlua` 不作为运行模块注册。
2. `Runtime::new` 创建 mlua VM，注册 LPeg 及 `host.rs` 提供的宿主模块。
3. 先加载普通 Lua 编写的 `ParseEnv.lua`，再把自举模块注册到 `package.preload`；首次 require 时编译 `.thlua`，结果由 Lua 模块机制缓存。
4. 调用 `ParseEnv.patch`，使运行中的用户模块也能通过 Lua 搜索机制加载 `.thlua` 文件。

`luv`、`path`、`chrono`、`rapidjson` 这些 require 名称仍然出现在源码中，但 Rust 宿主提供的是兼容接口，而非原来的 C/C++ 库。只保证当前工程所需接口，不能假定支持完整 libuv 或 lpath API。

Rust 入口预加载 `thlua.server.json` 与 `thlua.server.stdio`。后者在源码中只保留输出接口供自检。发布配置中的 `panic = "unwind"` 也是已验证的约束，参见 `rust/README.md`。

## 6. LSP 的实际入口

当前调用链是 `rust/main.rs` → `rust/lsp.rs::serve` → `rust/lsp.lua` → `LangServer` 的方法处理表 → `ApiProvider`。

Rust 负责 Content-Length 帧、JSON-RPC 分发和 shutdown/exit 生命周期。独立输入线程将消息放入有界通道，Lua 业务和调度回调在同一工作线程运行。旧 Lua 管道读取与分派循环已移除。`bin/thls` 转发给 Rust 可执行文件。

- `server/FileState.thlua` 管理文档内容、版本和解析状态。
- `server/ApiProvider.thlua` 在重检前解除旧运行时的发布权限，再取消它。检查结束时再次核对运行时身份，忙碌期间保留上次可用的查询环境。`shutdown` 在 Rust 应答前调用 `LangServer:onShutdown`，取消忙碌检查并处理已排队的 Future 通知。
- 未传 `--global` 时，`rust/lsp.lua` 使用内嵌标准声明及 `thlua://global/` URI；传入时使用磁盘声明。仓库 VS Code 扩展默认传入 `server/global/`，方便跳转打开文件。
- LSP stdout 仅允许协议消息。程序使用 Rust 通道与协作队列，没有引入 Tokio；编辑后重新检查的取消逻辑也不等同于完整支持所有 LSP 请求取消。

## 7. 按问题选择阅读入口

| 问题 | 建议先读 |
| --- | --- |
| 新语法、提示擦除、生成 Lua 异常 | `ParseEnv.lua`，再看对应 `examples/` 用例 |
| 类型计算代码生成异常 | `CodeEnv.thlua`、`HintGener.thlua`、对应 stack 操作 |
| 类型兼容、表或函数推导异常 | `TypeManager.thlua`，再进入对应类型类及 `stack/context/` |
| 分支收窄或多返回值异常 | `term/RefineTerm.thlua`、`VariableCase.thlua`、`tuple/` |
| 名字未解析、递归类型、调度停滞 | `space/NameReference.thlua`、`LetSpace.thlua`、`schedule/` |
| 打包后缺模块、桥接行为不一致 | `rust/build.rs`、`runtime.rs`、`host.rs` |
| LSP 挂起、消息损坏、文档诊断不更新 | `rust/lsp.rs`，再看 `FileState`、`ApiProvider` |

[类型运算约定](type-spec/operations/00-foundations.md)从八个问题区分类型身份、包含、可赋值性和其他运算。[性质测试](../test/properties/README.md)通过隔离的检查器、独立有限模型和程序诊断对照这些约定。

统一入口 `python test.py` 运行 Cargo 单元测试、构建和 Python 套件。`--release` 验证发布版本。`--spec-strict` 以[前五章类型规范](type-spec/README.md)和运算约定的目标判定已知差异。语言输入、阶段和诊断见[用例清单](../test/cases/manifest.json)，[测试指南](../test/README.md)说明运行报告和迁移映射。`thlua/TestCase.thlua` 保留单文件兼容入口，按级别识别行尾标记。正式套件还核对文件、行列、重复次数和完整消息。[内部类型测试](../test/internal/test_type_algebra.py)与 `goal/run.py` 共用 21 个探针。Python 侧只使用标准库。

## 8. 尚需按任务继续核实的部分

本文没有证明完整类型系统的正确性，也没有穷尽 Open/Seal/Auto 各种函数和表类型的差异。修改泛型实例化、递归依赖、类型包含关系、分支收窄或提示执行环境时，应阅读相应实现并补充最小回归用例；不能仅依据命名或其他语言的直觉下结论。

更新本文时，优先记录稳定的入口、职责、实际调用关系和可复现的行为。尚未验证的推断单独标注；调用链或宿主替换发生变化时同步更新，避免把历史实现描述成当前行为。
