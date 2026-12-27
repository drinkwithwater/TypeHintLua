# 历史实验与计数记录

本目录保留原 `test/` 下的 11 份实验材料，文件内容和 `count/` 相对结构维持原样。它们没有登记到正式清单。下表列出各材料探索的问题及当前最接近的检查，关联场景只覆盖所列行为。

| 原相对路径 | 保留原因 | 相关验证 |
| --- | --- | --- |
| [calcPos.thlua](calcPos.thlua) | 打印空行和越界偏移的行列位置，调用的 `lcToPos` 已不存在。 | [LSP 集成](../integration/test_lsp.py)核对诊断范围。空行和越界偏移还需要按当前 `SplitCode` 的位置接口重新设计。 |
| [dosth.thlua](dosth.thlua) | 将无参数提示的具名函数赋给 `Fn(Integer)`，打印形参类型。注释还列出多种未实现的组合。 | [函数字段上下文](../cases/regression/function_field_context.thlua)覆盖匿名函数接受目标签名。原脚本中具名函数的提示会输出 Integer 信息诊断。 |
| [moreCls.thlua](moreCls.thlua) | 自带一套类工厂，探索父类构造器、继承、泛型分支和 `Self`。末尾仅实例化非泛型子类。 | [类方法接收者](../cases/regression/class_receiver.thlua)检查实例字段及接收者类型。 |
| [runtype.thlua](runtype.thlua) | 用字段映射和带点名称生成组件，依赖未提供的 `ref` 及命名空间初始化。 | [模板生成字段](../cases/hints/template_pair.thlua)检查从 Lua 代码构造结构类型。 |
| [temp.lua](temp.lua) | 文件后缀为 Lua，仍含 `@<T1>` 语法。嵌套函数捕获同名局部变量，未给出调用或预期。 | [泛型调用](../cases/hints/generic_identity.thlua)和[闭包作用域](../cases/syntax/closure_scoping.thlua)分别检查两项行为。 |
| [temp.thlua](temp.thlua) | 声明 open 方法后用点语法显式传入数字接收者。空方法没有使用接收者。 | [方法调用](../cases/syntax/method_calls.thlua)比较冒号与点调用，并实际读取和写入接收者字段。 |
| [testskynet.thlua](testskynet.thlua) | 尝试用服务类型查找命令表和参数包，依赖当前提示环境未定义的 `SubType`。 | [可变参数](../cases/regression/call_typed_varargs.thlua)覆盖整数参数包和错误实参，未复现旧服务注册表。 |
| [count/more.thlua](count/more.thlua) | 在空表逐个添加 24 个字段，在 `pairs` 循环内重复构造。 | [索引赋值](../cases/syntax/index_assignment.thlua)检查表赋值。 |
| [count/one.thlua](count/one.thlua) | 在表字面量中一次写入相同的 24 个字段，循环内也用字面量构造。 | [表构造](../cases/syntax/table_fields.thlua)检查字段与构造结果。 |
| [count/more.txt](count/more.txt) | 旧环境的数值及函数调用记录，含旧源码路径。 | 对照 `more.thlua` 阅读。当前 [G06](../internal/probes/06_intern_hit_allocation.lua) 独立检查驻留分配次数。 |
| [count/one.txt](count/one.txt) | 另一份历史调用记录，缺少可复现实验所需的构建和运行配置。 | 对照 `one.thlua` 阅读。两份日志均不作为性能门槛或当前速度的依据。 |

从这些材料中提取了[具名函数的目标签名](../cases/regression/extensions/named_function_context.thlua)、[点号传入接收者](../cases/regression/extensions/open_receiver.thlua)和[两种建表方式](../cases/regression/extensions/table_construction.thlua)。最后一项仅对照字段和运行结果。

新增语言回归时应提取可独立运行的最小示例，在 [cases/manifest.json](../cases/manifest.json) 登记应有的诊断或输出。内部 API 和真实进程的检查方式见[测试指南](../README.md)。
