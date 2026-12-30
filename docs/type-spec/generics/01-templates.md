# 模板实参、返回与位置替换

[第 07 章](../07-generics.md)的 GEN-01、02 适用于提示空间中登记的 `Template`。名称查找可能延迟。一个回调可以执行普通 Lua 计算，本节只对明确给出的结构子集要求替换律。

## 从名字到类型

| 阶段 | 目标 | 实现路径与语言证据 |
| --- | --- | --- |
| 找到被调用者 | 可等待名字，最终须得到模板。普通类型不能充当模板 | [triggerCall](../../../thlua/space/NameReference.thlua) 对内建函数和 EasyMap 另走直接调用。已绑定模板直接进入 cacheCall，尚未绑定时经异步组件等待。[先用后定义](../../../test/cases/conformance/generics/template_forward.thlua)、[未定义](../../../test/cases/conformance/generics/template_unbound.thlua)、[种类错误](../../../test/cases/conformance/generics/template_wrong_kind.thlua)分别对照 |
| 传入有序实参 | 固定 n 项要求长度等于 n，带尾部要求长度至少 n。每项都要能转为类型 | [cacheCall](../../../thlua/space/TemplateCom.thlua) 先核对元数。请求中取得实参组件并查询已有登记。[固定多一项](../../../test/cases/conformance/generics/template_arity.thlua)、[缺前缀](../../../test/cases/conformance/generics/template_missing.thlua)、[未用的普通表](../../../test/cases/conformance/generics/template_invalid_argument.thlua)均被拒绝 |
| 执行回调 | 绑定的实参可以是尚待发布的类型组件。需要结果时再履行相应等待义务 | [回调转换](../../../thlua/type/TypeManager.thlua)按 Lua 形参数和变长标志登记，用 `buildNowaitPolyArgs` 取得实参。即使不要求最终类型，取得名字对应的组件仍可能等待。[抛错](../../../test/cases/conformance/generics/template_throw.thlua)与等待后成功分开记录 |
| 转换结果 | 取第一个结果。无项视为 Lua nil，后续项不能修复首项 | `pcall` 的成功标志后只接收一个值。[spaceToMustType](../../../thlua/space/SpaceManager.thlua)可以接收类型、可解析的类型引用及数字、字符串、布尔字面量。[普通表](../../../test/cases/conformance/generics/template_table.thlua)即使长得像字段表也没有自动构造记录的含义 |
| 发布 | 转换成立后还可能有未完成的依赖。失败不得发布伪造类型，已登记的请求均须有结局 | 可访问包装、可取得成员、可读取最终类型、请求协程退出分别观察。失败如何传达给各个读者见 [INST-09](05-state.md) |

同一输入可能同时有多个错误。上表给出各阶段义务，复合错误之间的诊断优先级留待另外规定。

## GEN-01 的首项对照

令 `T=Integer`，`U=String`。以下都是提示回调内的 Lua 表达式。

| 回调 | 作为类型的结果 | 判别例 |
| --- | --- | --- |
| `return T` 或 `return T,U` | Integer | [7 可以初始化](../../../test/cases/conformance/generics/template_first.thlua)，[字符串不行](../../../test/cases/conformance/generics/template_first_bad.thlua) |
| `return 7` | 字面量 7 | [字面量](../../../test/cases/conformance/generics/template_literal.thlua) |
| `return Nil` | Nil | [允许 nil 值](../../../test/cases/conformance/generics/template_nil.thlua) |
| `return nil,T` 或无返回 | 拒绝 | [首项为空](../../../test/cases/conformance/generics/template_lua_nil.thlua)、[零项](../../../test/cases/conformance/generics/template_empty.thlua) |

若要求返回恰好一个结果，第一行的双返回会失败。本章采用首项语义。值程序中 `Ret(T,U)` 仍承诺两个位置。

INST-01 的两个真实模板分别声明两个固定参数和一个固定参数加尾部，各传 0 到 3 项。成功时读回有序实参和末项。另七例直接经过回调转换入口，以便在调度器外定位首项和异常。共 15 项。固定实参拒绝、名字诊断和调度失败的覆盖来自不同入口，不用一次单独转换替代完整请求。

## GEN-02 的绑定模型

可把一个声明的第 i 个形参写作 `(声明,i)`。建立有序绑定后，遇到引用就按其所属声明取对应实参。进入内层声明时只增添该层的绑定。常量保持原值。下列例子可以手算。

- [同名遮蔽](../../../test/cases/conformance/generics/binding_shadow.thlua)中，外层 T 在调用内层前保存为 saved。内层 T 是 String，saved 仍为 Integer。若按名字覆盖外层，会把 `outer` 错改成 String。
- [嵌套调用](../../../test/cases/conformance/generics/binding_nested.thlua)把外层实参的第二项和第一项依次交给 Pair。只交换实参可能改变结果。若同时重排位置且同步调整引用，[别名和重命名](../../../test/cases/conformance/generics/binding_rename.thlua)仍得到同形字段。
- [不同模板](../../../test/cases/conformance/generics/binding_distinct.thlua)可有相同的形参名和实参，却赋予不同字段要求。固定返回字符串字段的模板不读取实参。相同结果也不能反推两个模板或实参相同。

对稳定且只读结构的模板，逐位置替为等价实参应得等价结果。若代码用 `rawequal` 检查两个实参是否同一对象，或捕获之后可变的变量，替换可能改变分支。这两类样本保留在[状态实验](05-state.md)，不套用上述性质。

## INST-02 与 INST-10 怎样检验

[Python 模型](../../../test/properties/inst_templates.py)只读取实参数组、引用位置或常量及由内向外的结构层。它独立算出字段或签名，不读取对象编号、缓存或包含查询。[Lua 探针](../../../test/properties/inst_templates.lua)用同一结构描述分别构造模板实例和绕过模板的直接类型。两条路径共享基础构造器和回读代码，因此还必须分别符合 Python 的具体形状。语言用例另查真实名字解析。

每份样本七项，分别为初次实例、直接构造、反转参数布局并还原引用、只反转实参、再次取原实例，以及与直接类型的两个包含方向。`capture` 额外保存原声明的第一项。`node` 的 next 是包含自身和 Nil 的并集，回读验证实际回边。`tags` 同时检查 True 的载荷与 False 的字符串载荷。签名还检查默认错误类型与固定数量。

| 批次 | 限制 | 有效对照 |
| --- | --- | --- |
| INST-02 | Integer、Number、String 的 9 个有序对，加上重复引用、忽略实参、内层捕获、嵌套和再次遮蔽 | 9 对中有 6 对只换实参就会改变结果。14 份共 98 项 |
| INST-10 日常 | 种子 1729，12 份，深度和宽度 3 | 7 份换序可区分，4 份重复引用，84 项 |
| INST-10 扩大 | 种子 527，120 份，深度和宽度 4 | 82 份换序可区分，50 份重复引用，840 项 |

每份生成输入至少有一个实参、一个引用或常量、一个结构层。宽度分别限制实参和使用位置数量，深度限制额外结构层数。最内层轮换只读、可写、返回、形参、双向、捕获、标签和有限自环，再叠加随机层。同一节点的回边不继续生成。样本最多 120 份。小批次可只命中部分形状，具体分布由报告的 `evidence` 给出。这里没有生成任意 Lua 闭包或无界递归。

缩减先选出仍保留相同失败的样本，再尝试缩短实参名。替换须保留引用位置、相等关系、常量、嵌套层和整组查询。回放以受限数据描述为输入，详见[性质测试指南](../../../test/properties/README.md)。
