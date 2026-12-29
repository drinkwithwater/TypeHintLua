# TypeHintLua 自举演进与内部稳定工具链

目标是让正在修改的检查器始终有一份独立参照。当前完成 B1–B4。首个 Stage 0 是 Windows x64 MSVC 内部开发基准，版本 `0.0.1`，本地附注标签 [`bootstrap/001`](02-versioning.md#首个基准) 指向源码提交 `b28ac156`。该基准尚未公开发布。首次审查见[初始审计](audits/initial.md)，实测结论见[专项验收](audits/b1-b4.md)。

## 日常使用

从仓库根目录运行。需要 Python 3.10 及以上版本、Git、现有 Rust 与 C 工具链。使用稳定版做日常检查不要求重新构建 Dev。已有本地归档时可直接运行下列命令。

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
| [02 版本与标签管理](02-versioning.md) | 区分内部基准和公开版本，核验附注标签，审查工具链晋升与回退 |
| [03 工具链](03-toolchain.md) | 校验、恢复、构建、配置编辑器及回退 |
| [04 兼容性](04-compatibility.md) | 判断新语言特性能否用于实现，理解双版本比较 |
| [05 自身检查](05-self-check.md) | 处理诊断变化、覆盖变化与工具错误 |
| [决策记录](decisions.md) | 已取舍的五项原则及 B5–B7 交接 |

本轮保留通过普通 Lua 直接引导的能力。当前 Rust 宿主没有接入 Stage 0 生成的 Lua 打包路径。多阶段自举、版本晋升、自动发布和性能门槛留到后续阶段。
