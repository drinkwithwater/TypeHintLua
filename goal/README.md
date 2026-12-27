# 内部类型 API 回归探针

[统一测试指南](../test/README.md)介绍语言用例、诊断和命令行回归。本页说明如何直接验证[类型运算契约](../docs/type-algebra.md)。G01–G19 保留原编号和脚本名，全部脚本已迁到 [test/internal/probes](../test/internal/probes/)。[登记表](../test/internal/cases.json)与 [unittest 实现](../test/internal/test_type_algebra.py)由两个入口共用。

## 运行与定位失败

在仓库根目录运行。修改 `thlua/` 后要重新构建，因为 `thlua` 可执行文件嵌入了实现源码。`--list` 只验证登记和列出匹配项，无需可执行文件。

```sh
python goal/run.py --list
cargo build --locked
python goal/run.py --strict
python goal/run.py --filter G10
python test.py --no-build --filter test_type_algebra
python test.py --no-build --filter test_g10
```

兼容入口 [run.py](run.py) 接受 `--binary`，例如构建发布版本后可用 `python goal/run.py --binary target/release/thlua.exe --strict`。Linux 和 macOS 使用 `python3` 与 `target/release/thlua`。未指定时先读取 `THLUA_TEST_BINARY`，再回退到 debug 构建。`--filter` 在编号、脚本名和标题中匹配，不区分大小写，零命中会报错。所有探针默认严格检查，`--strict` 保留兼容性。

每条探针都在独立的临时目录中起一个 `thlua run` 进程。目录内只复制该探针和两份支持脚本，清空 Lua 模块搜索环境变量。[goal/support.lua](support.lua) 保持 `require "goal.support"` 可用，转到 [test/internal/support.lua](../test/internal/support.lua)。它用空的单文件检查初始化标准声明，再在真实的 `HintTask` 中执行断言，排空衍生任务，检查完成状态和诊断。超时 25 秒、进程异常、stderr 非空或 stdout 不完全等于单行 `PASS Gxx` 都会失败。

## 编号与验证依据

| 探针 | 检查内容 | 如何发现偏差 |
| --- | --- | --- |
| [G01](../test/internal/probes/01_stale_atom_result.lua) | 原子初始化后追加成员 | 保留旧快照，验证添加 String 后同时覆盖 Integer 和 String，重复添加不增数。 |
| [G02](../test/internal/probes/02_stale_union_result.lua) | 联合初始化后添加 Nil | 对比可空结果、去 Nil 投影和原快照，交换添加与初始化顺序。 |
| [G03](../test/internal/probes/03_frozen_members_escape.lua) | 快照与迭代器隔离 | 删除、覆盖、插入公开字典的条目，再核对成员、计数、哈希、迭代返回值与缓存。 |
| [G04](../test/internal/probes/04_set_identity_vs_union.lua) | 集合身份与类型化简 | 分别使用整数、字符串和浮点字面量。添加被吸收的字面量改变成员集合，规范化类型仍相同。 |
| [G05](../test/internal/probes/05_hash_collision_guard.lua) | 哈希碰撞 | 只对探针的构造器强制返回同一哈希。独立驻留表必须区分同数量不同成员、不同数量，并复用重排后的同集合。 |
| [G06](../test/internal/probes/06_intern_hit_allocation.lua) | 命中时的冻结分配 | 对真实构造函数计数，首次未命中一次，随后正序和逆序共十次命中不新增分配。 |
| [G07](../test/internal/probes/07_containment_witness.lua) | 覆盖见证 | 用见证取回 Lua 表里的分支事实，分别断言布尔接口、兼容别名和未命中。 |
| [G08](../test/internal/probes/08_intersection_protocol.lua) | 三态交集 | 用不相交的基础类型、字面量和互补字段接口分别核对 empty、exact、overlap 以及兼容调用的返回和拒绝。 |
| [G09](../test/internal/probes/09_union_intersection_drops_overlap.lua) | 联合中的 overlap | 对 Nil、False 和 Integer 分支分别交换两侧，验证共同的精确分支不会掩盖不可表示的部分。 |
| [G10](../test/internal/probes/10_union_can_wait.lua) | 等待契约 | 记录解析先后，比较普通协程、HintTask、SealTask，覆盖两类待决组件、隐藏字段依赖、禁止等待状态清理与解析后重试。 |
| [G11](../test/internal/probes/11_recursive_relation_guard.lua) | 递归关系 | 比较单节点自环和两节点环，改变最深一层字段，交替查询等价与不兼容结果并直接读取双向关系缓存。 |
| [G12](../test/internal/probes/12_union_laws_guard.lua) | 联合性质 | 在六种输入上枚举三元组合，验证交换、结合、重排与重复成员，再单独核对 Nil 和 False 投影。 |
| [G13](../test/internal/probes/13_cross_manager_identity.lua) | 管理器边界 | 构造两个运行环境的同编号原子，验证插入、解析、关系、集合运算的拒绝和失败后状态。 |
| [G14](../test/internal/probes/14_proxy_identity_guard.lua) | 表键与名义类守卫 | 以真实驻留字面量作对照，模拟两个具有相等元方法的代理，检查表键身份和真实类守卫。 |
| [G15](../test/internal/probes/15_mutated_relation_cache.lua) | 结构发布与缓存 | 分别改写传入 lateInit 的原字典和取出的快照，核对缓存与新上下文比较，拒绝重复发布，验证新描述取得新 ID。 |
| [G16](../test/internal/probes/16_identity_set_algebra.lua) | 身份集合代数 | 四个原子各占一位，独立用位运算枚举 16 个子集的 256 个有序对，校验并、交、差、包含和拆分重组。 |
| [G17](../test/internal/probes/17_intersection_algebra.lua) | 语义交集代数 | 在 11 种基础输入上核对对称、包含与吸收，在五种输入上枚举分配律，再检查接口分支交叠。 |
| [G18](../test/internal/probes/18_query_context_isolation.lua) | 临时假设 | 验证包含有向、相交对称、两种关系独立。嵌套异常后在同一上下文重试，并对真实递归字段复查。 |
| [G19](../test/internal/probes/19_function_union_relations.lua) | 函数和联合 | 分别改变参数与返回类型后再组合，验证函数联合的空交集、AnyFunction 吸收、拒绝发布后写入，以及单成员化简。 |
| [G20](../test/internal/probes/20_interface_relations.lua) | 接口身份与关系方向 | Point 只需整数字段 x，Pixel 另需字符串字段 color。两对接口分别从相反方向首次比较，再检查已缓存的双向结果、新上下文比较和不同身份的同形接口。 |
| [G21](../test/internal/probes/21_literal_kinds.lua) | 数值与字面量类型 | Lua 比较 1 与 1.0 相等，检查器保留两种字面量身份。分别验证 Integer 和 Number 的覆盖、真假投影、Never 的空集合与并交运算。 |

## 扩展范围

新探针在 `test/internal/probes/` 下使用两位编号的 Lua 文件名，在登记表增加 `id`、`script` 和 `title`，脚本通过 `H.probe("Gxx", function(manager, node, runtime) ... end)` 执行。登记检查先于任何筛选，拒绝缺失的 G01–G21、重复编号、脚本与编号不匹配、缺少文件及未登记脚本。

G05 验证冲突处理，G06 记录特定分配次数，两者都没有测量实际速度。G14 的代理是模拟对象。G16 穷举的是给定四个成员的身份集合，G17 的语义关系只覆盖列出的样本。探针直接使用内部 API，普通程序的诊断、擦除后的执行行为及编辑器响应需用对应入口另行验证。
