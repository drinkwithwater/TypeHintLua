# 内部自举工具

在仓库根目录执行 `python bootstrap.py --help`。首次使用请阅读[自举规范与常用命令](../docs/bootstrap/README.md)。

- [工具链锁](toolchain.json)固定已有 Windows x64 MSVC 原件。[构建记录](manifests/b28ac156-windows-x64.json)保存构建身份和测试摘要。
- [自身诊断](baselines/self-check.json)与[工程覆盖](baselines/compatibility.json)独立登记。验证命令不会自动更新它们。
- [脚本](scripts/)使用 Python 标准库和编译器已有的 Lua 宿主。工具自测运行 `python -m unittest discover -s test/bootstrap`。
- 冻结的二进制放在本地忽略目录。其他机器首次安装需取得经校验的原件，详见[恢复说明](../docs/bootstrap/03-toolchain.md)。
