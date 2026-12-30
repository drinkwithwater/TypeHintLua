# 从 TypeScript 案例到 TypeHintLua 测试

参照基线是 TypeScript 4.9.5，提交 `ccf3d3c5f9b4bc2883d700870ed2dac454050f1f`。本表记录选题与适配理由。下面的路径相对于上游 [tests/cases/conformance/types](https://github.com/microsoft/TypeScript/tree/v4.9.5/tests/cases/conformance/types)。本地 `TypeScript/` 和 `tinyts/` 仅供对照阅读，运行测试不需要 Node.js 或上述目录。

| 章 | 上游案例 | 可借鉴的问题 | 本项目的选择 |
| --- | --- | --- | --- |
| 01 | `literal/literalTypes1.ts` | 同时检查真假分支中的字面量 | 适配。Lua 的 0 和空字符串为真，不能沿用 JS 的假值表 |
| 01、03 | `never/neverUnionIntersection.ts` | 空类型作为并、交的单位元或吸收元 | 直接参考空集规律。单独验证本项目的 Any |
| 02 | `typeRelationships/typeAndMemberIdentity/objectTypesIdentity.ts` 和 `subtypesAndSuperTypes/subtypingWithObjectMembers.ts`（同属 typeRelationships） | 形状相同与可赋值分别测试 | 适配。区分成员身份、双向包含和名义类 |
| 02 | `typeRelationships/comparable/equalityWithIntersectionTypes01.ts` | 同一对象可经两种接口比较，交换左右操作数 | 适配。比较允许交叠，不要求能构造交叉类型 |
| 03 | `union/unionTypeEquivalence.ts`、`stringLiteral/stringLiteralTypesInUnionTypes01.ts` | 顺序、结合、吸收与成员资格 | 直接参考代数问题，补充创建顺序、缓存和类别位图 |
| 04 | `union/unionTypeReadonly.ts` | 写入时逐一检查候选的权限 | 适配。Interface 整体作为浅只读视图，验证别名写入 |
| 04 | `intersection/intersectionWithIndexSignatures.ts` | 具体字段与宽键域的约束能否同时满足 | 适配。必须区分允许缺键和必须出现的字段 |
| 05 | `typeRelationships/assignmentCompatibility/assignmentCompatWithCallSignaturesWithRestParameters.ts` | 单独改变必填参数、可选参数和尾部 | 适配。Lua 缺参得到 nil，返回值会按位置调整 |
| 05 | `typeRelationships/assignmentCompatibility/assignmentCompatWithCallSignatures.ts` | 返回值约束是否可忽略 | 适配。不能套用 JS 的 void 约定，按声明的 Ret 分支检查 |
| 06 | `typeAliases/circularTypeAliasForUnionWithInterface.ts` | 递归别名通过什么位置引用自身 | REC-01、02 对照可延后的字段和必须立即展开的联合，另测混合环 |
| 06 | `typeRelationships/recursiveTypes/recursiveTypeReferences1.ts` | 一至多层包装后能否双向赋值 | REC-03 用只读链改变环长，再只改第二层载荷。REC-05 单测写权限 |
| 06 | [recursiveTypeComparison.ts](https://github.com/microsoft/TypeScript/blob/v4.9.5/tests/cases/compiler/recursiveTypeComparison.ts)、[deeplyNestedCheck.ts](https://github.com/microsoft/TypeScript/blob/v4.9.5/tests/cases/compiler/deeplyNestedCheck.ts) | 重复分支的比较成本和深处才暴露的字段错误 | GRAPH-06 用有限共享图和第 20 层的冲突对照，不移用泛型展开策略或时间阈值 |
| 07 | [callWithWrongNumberOfTypeArguments.ts](https://github.com/microsoft/TypeScript/blob/v4.9.5/tests/cases/compiler/callWithWrongNumberOfTypeArguments.ts) | 类型实参多给或少给时在哪里拒绝 | GEN-03 固定值实参，只修改类型实参数量。另测显式语法、遗漏和变长前缀 |
| 07 | `namedTypes/genericInstantiationEquivalentToObjectLiteral.ts` | 实例与直接写出的记录是否彼此满足 | GEN-05、INST-05 同时查两向，区分可读和可写，不假定模板都按结构计算 |
| 07 | `typeParameters/typeParameterLists/innerTypeParameterShadowingOuterOne.ts` | 内外层同名引用指向谁 | GEN-02 通过 Lua 词法作用域保留外层绑定，另测同步换序 |
| 07 | `typeRelationships/recursiveTypes/objectTypeWithRecursiveWrappedProperty.ts` | 实参进入递归字段后如何比较 | GEN-07 在有限图中跟踪每层实际载荷和参数方向。类型包装和异步组件分别记录 |
| 07 | `typeRelationships/recursiveTypes/infiniteExpansionThroughInstantiation.ts` | 实例反复展开时如何区分增长和重入 | INST-07 对照相同请求、环长变化、包装变化与结构增长，只观察有界前缀，不移用上游深度阈值 |
| 跨章 | 本语言特有 | 两种空间、提示擦除、多返回值关联、显式泛型实参 | 同时检查诊断、生成 Lua 与必要的运行行为 |

## 阅读与复核

- [checker.ts](https://github.com/microsoft/TypeScript/blob/v4.9.5/src/compiler/checker.ts) 的 `getUnionType`、`getIntersectionType` 处理类型构造，`isTypeRelatedTo` 区分关系，`propertiesRelatedTo` 与 `compareSignaturesRelated` 处理对象和签名。不要从同一对象地址推出跨检查生命周期的相等。
- [compilerRunner.ts](https://github.com/microsoft/TypeScript/blob/v4.9.5/src/testRunner/compilerRunner.ts) 分开验证诊断、输出、类型和符号。对照 [只读联合的诊断](https://github.com/microsoft/TypeScript/blob/v4.9.5/tests/baselines/reference/unionTypeReadonly.errors.txt) 和同名 `.types` 文件可以看到两种断言的差别。
- TypeHintLua 用 `conformance/` 表达规范问题，`regression/` 保留组合场景，`projects/` 保留真实文件边界。用赋值反例和真实类型 API 检验类型，另由 LSP 验证编辑器观察结果。规范目标、已知差异、本次输出分开审阅。
