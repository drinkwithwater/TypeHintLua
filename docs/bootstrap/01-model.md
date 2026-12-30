# 01　自举模型与证据

## 角色

| 角色 | 来源 | 可以作为哪项证据 |
| --- | --- | --- |
| Seed | Rust、vendored Lua、LPeg 和普通 Lua 引导解析器 | 锁定源码不依赖历史 thlua 二进制也能编译和运行 |
| Stage 0（C₀） | 经过复核、独立归档且摘要固定的历史二进制 | 开发环境、兼容性与历史行为参照 |
| Dev（C₁） | Cargo 嵌入当前工作区实现源码的可执行文件 | 当前行为、自身检查与真实回归 |
| Stage 1 | 计划由 C₀ 编译新模块，再由 Rust 宿主装入这些实际产物 | B5 才能验证的第一轮自举 |
| Stage 2 | 计划用 Stage 1 重新生成和装入相同版本的模块 | B5 才能验证的连续自举 |

S₀ 是锁定 Git 提交的构建输入。S₁ 是本次工作区的自检输入副本。编译器身份和输入身份分别记录。即使版本号相同，也要核对实际二进制摘要、构建来源和输入内容。

## 四条依赖路径

以下是从[宿主构建](../../rust/build.rs)、[运行时](../../rust/runtime.rs)、[原生桥接](../../rust/host.rs)和[项目入口](../../throot.thlua)确认的路径。

```mermaid
flowchart LR
    subgraph 原生构建
        Cargo["Cargo.lock + Cargo.toml + .cargo"] --> Rust["Rust 宿主"]
        LPeg["LPeg + Lua 头文件"] --> Rust
        VM["mlua vendored Lua"] --> Rust
        Tree["thlua 目录"] --> Manifest["build.rs 生成 sources.rs"] --> Rust
    end
```

```mermaid
flowchart LR
    subgraph 引导编译
        Host["Runtime::new"] --> VM["安装原生接口和 LPeg"]
        VM --> Parser["直接加载 ParseEnv.lua"]
        Parser --> Preload["注册 package.preload"]
        Preload --> Compile["首次 require 时编译 .thlua"]
    end
```

```mermaid
flowchart LR
    subgraph 运行模块
        Request["require"] --> Cache{"package.loaded"}
        Cache -->|命中| Value["模块结果"]
        Cache -->|未命中| Loader["已注册的加载器"]
        Loader --> Bridge["Rust 桥接模块"]
        Loader --> Body["执行内嵌模块体"]
        Bridge --> Value
        Body --> Value
    end
```

```mermaid
flowchart LR
    subgraph 自身检查
        CLI["check --project . --json"] --> Runtime["CodeRuntime.startCheck"]
        Runtime --> Globals["编译器内的全局声明"]
        Globals --> Root["磁盘 throot.thlua"]
        Root --> Inputs["LangServer / PlayGround / TestCase 及传递依赖"]
        Inputs --> Typing["CodeEnv 和 HintGener 生成 typing code"]
        Typing --> Analysis["调度、分析与诊断"]
    end
```

嵌入时排除 `.d.thlua`，同名优先普通 Lua。`thlua.code.ParseEnv` 单独装入。`thlua.server.json` 和 `thlua.server.stdio` 有对应源文件，运行时走 Rust 桥接。检查器自己的依赖加载与被检查工程的模块分析是两件事。详细说明见[架构导引](../architecture.md)和[核心设计](../core-design.md)。

## 分级判据

| 能力 | 必须验证的事实 | 不能由此推出 |
| --- | --- | --- |
| L1 编译 | 所有适用模块成功生成可加载的 Lua，数量、身份和失败记录完整 | 提示正确、模块体可执行 |
| L2 执行 | 从源码启动，使用实际加载的实现完成编译、执行、正负检查与回归 | 独立装入上一阶段全部产物的自举已完成 |
| L3 类型检查 | 所有适用的工程输入获得分析证据。严格达标要求零诊断和独立正反例 | 未经由任何检查的分支、跳过检查的函数体均正确 |
| L4 一致性 | 连续自举实际消费上轮产物，在一致的输入和环境下复现约定结果 | 不同源码或不同平台的原生可执行文件天然逐字节相同 |

## 清单和观测范围

[静态扫描](../../bootstrap/scripts/inventory.py)记录模块名、路径、角色、源码摘要、是否嵌入、是否需编译、字面量依赖和复核行号。实际加载与检查只在[观测程序](../../bootstrap/scripts/observe.lua)完成后标注。`loaded` 指观察到对应的内嵌源码实现由检查器进程加载。原生替代模块单独记录。`checked` 区分磁盘输入、编译器的虚拟声明和未观测。

[批量编译](../../bootstrap/scripts/compile.lua)用与 CLI 相同的 ParseEnv.compile 逐个转换，再用 Lua 文本模式 load 验证。每份结果保存独立字节和 SHA-256。这里不执行任意模块的初始化。声明文件仅参与分析。throot.thlua 也参与编译。即使存在由宿主替代的 .thlua 实现，仍检查其语法和生成结果。

动态覆盖通过另一进程重走工程入口。当前 Stage 0（003）与 Dev 都在主线程调用 `startCheck`，向返回的 Future 登记完成和失败回调，然后驱动事件循环。为复验 001，[观测脚本](../../bootstrap/scripts/observe.lua)仍保留 `promiseMain` 分支，按所选二进制内的检查器接口选择入口，与磁盘源码版本无关。两条路径都要求收到且只收到一次成功通知，并核对就绪状态以及已加载文件的 codeEnv、openFn、stack 和 term。若内部接口发生变化，先恢复等价的观测途径。禁止用空数组或减少覆盖要求来绕过探针故障。
