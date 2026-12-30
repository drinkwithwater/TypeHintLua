# TypeHintLua 自举演进与内部稳定工具链

当前内部 Stage 0 为 `bootstrap/003`，对应源码提交 `b02ec7726e835ac33344f4165ca8b8abe9e6c5e6`。Windows x64 MSVC 的 release 原件由 Git 导出的原始字节构建。编译器版本仍为 `0.0.1`，引导协议仍为 1，尚未公开发布。标签身份、原件摘要和复验记录见 [003 晋升审查](audits/003.md)。

稳定版与本次 Dev 都使用 Future。两份源码的[自身诊断](05-self-check.md)均按完整的 6 条或 8 条组合核对。001 与 Future 候选间的 12 项差异作为[历史证据](04-compatibility.md#已审查的版本差异)保留。003 的双版本比较没有预先放行的版本差异。首次审查见[初始审计](audits/initial.md)和[B1–B4 验收](audits/b1-b4.md)，历次切换及 002 的单次清理授权见[版本记录](02-versioning.md#回退记录)。

## 日常使用

从仓库根目录运行。需要 Python 3.10 及以上版本、Git、现有 Rust 与 C 工具链。使用稳定版做日常检查不要求重新构建 Dev。已有 **003** 本地归档时可直接运行下列命令。首次切换见[安装与复验](03-toolchain.md#从-001-切换到-003)。

```sh
python bootstrap.py info
python bootstrap.py install
python bootstrap.py verify
python bootstrap.py inventory
python bootstrap.py check-self
python bootstrap.py build-dev
python bootstrap.py check-self --compiler dev
python bootstrap.py compare
python bootstrap.py verify-all
python -m unittest discover -s test/bootstrap
```

- `info` 给出归档、Stage 0、Dev 的绝对路径和实际摘要，不代表验收通过。首次在其他机器安装见[恢复工具链](03-toolchain.md)。
- `check-self` 默认使用 Stage 0。加 `--strict` 要求零诊断，当前预计退出 1。诊断回归与规范严格测试各有独立入口。
- `compare` 在两个编译器和两份源码间运行四项对照，另查生成代码。`verify-all` 追加两次完整 `test.py --binary` 回归，分别保留性质、语言、CLI、LSP 报告。工具自身的单测另跑，避免套件递归调用。
- `build-seed` 从冻结提交的构建输入独立重建，`--debug` 选择调试构建。不会升级 Stage 0。
- `inventory` 生成静态清单到 `target/bootstrap/inventory.json`。自检或比较时的动态清单放在各报告目录。不要把静态扫描当作执行证据。

报告保存在 `target/bootstrap/reports/<当前提交>/<UTC 时间>/`。同一次矩阵的 S0 和 S1 是互相隔离的副本。每格各有输入身份、原始和规范化诊断、实际覆盖、编译结果及产物。`summary.md` 用于定位失败，`summary.json` 用于自动读取。输出目录可清理。长期证据应另行保存。

## 规范索引

| 主题 | 使用场景 |
| --- | --- |
| [01 自举模型](01-model.md) | 理解 Seed、Stage 0、Dev 和后续阶段的来源 |
| [02 版本与标签管理](02-versioning.md) | 核验附注标签，区分 B6a 内部晋升与 B6b 对外发布 |
| [03 工具链](03-toolchain.md) | 校验、恢复、构建、配置编辑器及回退 |
| [04 兼容性](04-compatibility.md) | 判断新语言特性能否用于实现，理解双版本比较 |
| [05 自身检查](05-self-check.md) | 处理诊断变化、覆盖变化与工具错误 |
| [决策记录](decisions.md) | 五项原则、工作优先级及后续阶段的启动条件 |

当前 Rust 宿主仍通过普通 Lua 直接引导，尚未装入 Stage 0 批量生成的 Lua 模块。双版本回归能帮助判断开发版是否引入了新问题，连续自举的一致性留到 B5 验证。
