# Hint Space 案例与性质对照

[语义规则](README.md) · [性质索引](properties.md) · [当前基准](../README.md#统一调度后的性质基准)

以 [manifest](../../../test/cases/manifest.json) 为目标，[gaps](../../../test/baselines/gaps.json) 只记录已核验的精确偏差。表中一致表示该输入的全部诊断与目标相符，不保证同主题的所有性质成立。用 `python test.py --filter HS-02` 同时选中语言步骤和关联性质，按文件名可复查特定程序。

## HS-01　两种空间与程序点

关联性质为SPACE-10、SPACE-17。

| 输入 | 验证目标 | 目标诊断数 | 当前匹配目标 |
| --- | --- | ---: | --- |
| [space_erasure](../../../test/cases/conformance/hint_space/space_erasure.thlua) | 提示代码可运行 Lua 计算但其内容不进入使用者代码 | 0 | 一致 |
| [space_global_write](../../../test/cases/conformance/hint_space/space_global_write.thlua) | 未声明的裸名赋值不得隐式建立提示全局变量 | 1 | 一致 |
| [space_point](../../../test/cases/conformance/hint_space/space_point.thlua) | 同名值与提示名字相互独立，$ 在赋值前后分别读取当前类型 | 0 | 一致 |
| [space_point_bad](../../../test/cases/conformance/hint_space/space_point_bad.thlua) | 在字符串赋值之前取得的 $item 不能代替后续字符串类型 | 1 | 一致 |
| [space_type](../../../test/cases/conformance/hint_space/space_type.thlua) | 同名值不改变提示的字符串约束 | 1 | 一致 |

## HS-02　名字、符号、作用域与名字空间

关联性质为SPACE-01、SPACE-02、SPACE-03、SPACE-05、SPACE-06。

| 输入 | 验证目标 | 目标诊断数 | 当前匹配目标 |
| --- | --- | ---: | --- |
| [bare_missing](../../../test/cases/conformance/hint_space/bare_missing.thlua) | 预留引用不让裸名提前可见 | 1 | 有偏差 |
| [bare_outer](../../../test/cases/conformance/hint_space/bare_outer.thlua) | 外层名字已存在时，内层预留不能改变裸名查找 | 0 | 有偏差 |
| [dispatch_map](../../../test/cases/conformance/hint_space/dispatch_map.thlua) | 保留内建函数调用与 EasyMap 非字符串键协议 | 0 | 一致 |
| [lexical_shadow](../../../test/cases/conformance/hint_space/lexical_shadow.thlua) | 先读外层、预留本层、再遮蔽，已取得的外层引用保持不变 | 0 | 有偏差 |
| [namespace_alias](../../../test/cases/conformance/hint_space/namespace_alias.thlua) | 两个名字空间同名成员独立，空间别名共享同一成员 | 0 | 一致 |
| [path_explicit](../../../test/cases/conformance/hint_space/path_explicit.thlua) | 先建立中间空间后可向前引用末级成员 | 0 | 一致 |
| [path_read](../../../test/cases/conformance/hint_space/path_read.thlua) | 读取路径时不得隐式创建缺失的中间空间 | 1 | 有偏差 |
| [path_write](../../../test/cases/conformance/hint_space/path_write.thlua) | 写入路径同样要求明确建立中间空间 | 1 | 有偏差 |
| [scope_shadow_late](../../../test/cases/conformance/hint_space/scope_shadow_late.thlua) | 内层先定义同名不影响后续外层定义 | 0 | 一致 |
| [type_alias_local](../../../test/cases/conformance/hint_space/type_alias_local.thlua) | 同名 Lua 局部先于 _ENV 解析，显式 let 仍指原名字 | 0 | 一致 |

## HS-03　前向引用、定义、别名和关闭

关联性质为SPACE-02、SPACE-04、SPACE-05、SPACE-06。

| 输入 | 验证目标 | 目标诊断数 | 当前匹配目标 |
| --- | --- | ---: | --- |
| [alias_chain](../../../test/cases/conformance/hint_space/alias_chain.thlua) | 多级前向别名保留独立引用，最终共用同一类型 | 0 | 一致 |
| [alias_fill_twice](../../../test/cases/conformance/hint_space/alias_fill_twice.thlua) | 已绑定到前向引用的名字不能再次写入 | 2 | 有偏差 |
| [alias_missing](../../../test/cases/conformance/hint_space/alias_missing.thlua) | 使用未解析的多级别名时只报告一次真正缺失的名字 | 1 | 有偏差 |
| [class_key](../../../test/cases/conformance/hint_space/class_key.thlua) | 不同 open 调用通过推导出的字符串键在同一空间注册独立类 | 0 | 一致 |
| [duplicate](../../../test/cases/conformance/hint_space/duplicate.thlua) | 重复定义即使目标完全相同仍报告两处定义位置 | 2 | 有偏差 |
| [frame_duplicate](../../../test/cases/conformance/hint_space/frame_duplicate.thlua) | 同一分析帧的两个分支不能分开定义同名类型 | 2 | 有偏差 |
| [frame_fresh](../../../test/cases/conformance/hint_space/frame_fresh.thlua) | 多次 open 调用分别拥有新的词法层与定义 | 0 | 一致 |
| [proxy_truth](../../../test/cases/conformance/hint_space/proxy_truth.thlua) | 代理的 Lua 真值和 rawget 并不能证明名字已经定义 | 0 | 一致 |
| [reserved_only](../../../test/cases/conformance/hint_space/reserved_only.thlua) | 预留的未用名字不要求定义 | 0 | 一致 |
| [unused_missing](../../../test/cases/conformance/hint_space/unused_missing.thlua) | 已提交的别名即使未被使用也须有目标 | 1 | 有偏差 |

## HS-04　需求与发布

关联性质为 SPACE-07、SPACE-13、SPACE-16、SPACE-18。

| 输入 | 验证目标 | 目标诊断数 | 当前匹配目标 |
| --- | --- | ---: | --- |
| [early_demand](../../../test/cases/conformance/hint_space/early_demand.thlua) | 同步需求不能等待后续定义而阻塞它的执行 | 1 | 有偏差 |
| [late_demand](../../../test/cases/conformance/hint_space/late_demand.thlua) | 先保存引用，目标就绪后再检查类型 | 0 | 一致 |

## HS-05　递归依赖与合法性

关联性质为SPACE-08、SPACE-13。

| 输入 | 验证目标 | 目标诊断数 | 当前匹配目标 |
| --- | --- | ---: | --- |
| [alias_cycle](../../../test/cases/conformance/hint_space/alias_cycle.thlua) | 没有结构保护的纯别名环不是合法递归类型 | 1 | 一致 |
| [recursive_field](../../../test/cases/conformance/hint_space/recursive_field.thlua) | 不能用递归回边掩盖下一层字段类型错误 | 1 | 一致 |
| [recursive_record](../../../test/cases/conformance/hint_space/recursive_record.thlua) | 别名引用包含递归字段的类型，读取公开字段不展开整棵树 | 0 | 一致 |

## HS-06　泛型实例与捕获

关联性质为SPACE-09、SPACE-13、SPACE-16。

| 输入 | 验证目标 | 目标诊断数 | 当前匹配目标 |
| --- | --- | ---: | --- |
| [template_capture](../../../test/cases/conformance/hint_space/template_capture.thlua) | 模板体的裸名从定义环境读取，不回退到调用方的局部名 | 0 | 一致 |
| [template_chain](../../../test/cases/conformance/hint_space/template_chain.thlua) | 前向调用和已定义模板的直接调用产生兼容的递归实例 | 0 | 一致 |
| [template_kind](../../../test/cases/conformance/hint_space/template_kind.thlua) | 等待中的模板调用在名字绑定到普通类型时定位调用点 | 1 | 一致 |
| [template_order](../../../test/cases/conformance/hint_space/template_order.thlua) | 不同的有序实参不能错误命中相同模板实例 | 1 | 一致 |
| [template_param](../../../test/cases/conformance/hint_space/template_param.thlua) | 模板形参优先于同名外层，闭包捕获来自定义环境 | 0 | 一致 |

## HS-07　副作用与重复执行

关联性质为SPACE-10、SPACE-13。

| 输入 | 验证目标 | 目标诊断数 | 当前匹配目标 |
| --- | --- | ---: | --- |
| [effects_fail](../../../test/cases/conformance/hint_space/effects_fail.thlua) | 未被使用的定义也要执行右侧并报告执行失败 | 1 | 一致 |
| [effects_once](../../../test/cases/conformance/hint_space/effects_once.thlua) | 普通右侧立即求值一次，动态键只计算一次，重复读取不重算 | 0 | 一致 |
| [effects_template](../../../test/cases/conformance/hint_space/effects_template.thlua) | 同一模板实例的重复需求不能重复执行回调 | 0 | 一致 |

## HS-08　失败、等待、取消和恢复

关联性质为 SPACE-11、SPACE-13、SPACE-14、SPACE-16、SPACE-18。

| 输入 | 验证目标 | 目标诊断数 | 当前匹配目标 |
| --- | --- | ---: | --- |
| [failed_call](../../../test/cases/conformance/hint_space/failed_call.thlua) | 模板计算失败不得发布无条件可用的结果 | 1 | 一致 |
| [retry_rhs](../../../test/cases/conformance/hint_space/retry_rhs.thlua) | 捕获右侧失败之后可以首次绑定该名字，其他名字仍可用 | 0 | 一致 |

## HS-09　模块与跨环境身份

关联性质为SPACE-05、SPACE-12、SPACE-13、SPACE-14。

| 输入 | 验证目标 | 目标诊断数 | 当前匹配目标 |
| --- | --- | ---: | --- |
| [closed_let](../../../test/cases/projects/hs_closed_let/main.thlua) | 导入模块的词法层关闭后拒绝借已有的预留名补写 | 1 | 有偏差 |
| [closed_new](../../../test/cases/projects/hs_closed_new/main.thlua) | 导入模块的词法层关闭后拒绝预留新名字 | 1 | 一致 |
| [cycle_import](../../../test/cases/projects/hs_cycle_import/main.thlua) | 导入尚未完成的模块时拒绝立即需要其导出空间的依赖环 | 2 | 一致 |
| [shared_import](../../../test/cases/projects/hs_shared_import/main.thlua) | 按名字导入、重命名和两种 import 入口共享扩展后的成员 | 0 | 一致 |
| [shared_wrong](../../../test/cases/projects/hs_shared_wrong/main.thlua) | 后注册的跨模块成员依然检查其字段类型 | 1 | 一致 |

## HS-10　依赖与增量计算

关联性质为SPACE-14、SPACE-15、SPACE-17。

[多版编辑与逐版检查](../../../test/integration/test_lsp.py)使用真实 stdio 服务。另见 [SPACE-17 的顺序后缀](../../../test/properties/space_points.py)和[有限编辑模型](../../../test/properties/space_edits.py)。版本之间的差异无法由单次编译表达。
