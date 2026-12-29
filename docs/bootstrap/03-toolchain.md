# 03　固定、验证和恢复工具链

## 本地归档

[toolchain.json](../../bootstrap/toolchain.json)是身份依据。首次安装需要取得内部归档的**原始文件**。仅克隆仓库不会取得二进制。以下示例中的路径须换成已归档的原件。

```powershell
python bootstrap.py install --from-file "D:\archive\thlua.exe"
python bootstrap.py info
python bootstrap.py verify
```

当前机器已有一份独立于 Cargo 的归档。清理 target 后执行 `python bootstrap.py install` 即可恢复。当两份文件都丢失时，需要从备份取得锁定原件。没有原件时仍能用 `build-seed` 从提交重建候选，但不能将新摘要自动写回清单。归档和工作副本都位于仓库所在磁盘，正式发布前还需要独立的外部备份。

| 位置 | 用途 |
| --- | --- |
| `.bootstrap-cache/<平台>/<SHA-256>/thlua.exe` | 经校验的本机归档，Git 忽略，不随 Cargo 清理 |
| `target/bootstrap/stage0/<平台>/<SHA-256>/thlua.exe` | 实际使用的 Stage 0 |
| `target/bootstrap/dev/release/thlua.exe` | 当前开发构建，与日常 target/release 分离 |
| `target/bootstrap/dev/release.json` | 当前工具链、构建输入和产物摘要 |
| `target/bootstrap/reports/<提交>/<时间>/` | 独立源码重建、矩阵和自检报告 |

引导协议 1 只接受内部 thlua、完整 40 位提交、已登记目标、与平台匹配的文件名以及 64 位十六进制 SHA-256。当前仅登记 `x86_64-pc-windows-msvc`。未知平台不能降级到 PATH 搜索。校验归档和工作副本后，在临时目录验证版本、编译、执行、合法检查和非法检查。校验摘要用于比对已审核原件，来源仍需可信。

安装遇到损坏的同名文件会停止，保留现场。先查明损坏位置，单独隔离损坏副本。原件完好时再恢复。版本号相同的其他构建不能补位。`verify` 依赖这两份文件，不读取 Dev。

## 源码构建

```sh
python bootstrap.py build-seed
python bootstrap.py build-seed --debug
python bootstrap.py build-dev
```

`build-seed` 通过 git archive 导出锁定提交的 Cargo 配置、依赖锁、宿主、语言实现、声明、LPeg 和 Lua 头文件。要求本地 Git 已有该提交。按原始字节核对工程源码摘要，使用独立的构建目录。`build-dev` 使用本地工作区及独立 Cargo 目录。两者都运行带 `--locked` 的 Rust 单测和构建，并对真实产物做冒烟测试。首次构建可能需要 Cargo 依赖。保留 release 的 `panic = "unwind"`。

Dev 的源码、构建脚本或宿主变动后需重跑 `build-dev`。脚本在构建前后比较输入，拒绝过期或与 Stage 0 指向同一文件的 Dev。Dev 的失败不得影响 `check-self --compiler stable`。

## 编辑器隔离和回退

1. 从 `python bootstrap.py info` 复制 Stage 0 的绝对路径，核实 `verify` 成功。日常 VS Code 配置可将 `TypeHintLua.executablePath` 指向它，在独立的开发配置中指向 Dev。切换后重新加载窗口。
2. 同时记录工作区、二进制摘要、扩展版本、实际使用的 global 路径以及日志。比较 LSP 行为时保持声明来源和编辑事件序列一致。协议 stdout 只承载 LSP 帧。
3. Dev 无法启动时，回到已验证的稳定路径。确认待编辑源码仍属于稳定版可解析的子集。若新语法已被使用，先恢复兼容源码或选用经过审查的过渡版本。
4. 工具不会自动修改编辑器配置、重启用户会话、发布产物或覆盖冻结文件。CLI/LSP 的功能验收由隔离的集成套件完成。
