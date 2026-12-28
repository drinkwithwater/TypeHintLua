# 02 类型关系、赋值与显式转换

本章用 S 表示表达式在当前位置的源类型，用 T 表示要求的目标类型。写作 `S <: T` 时，表示每个符合 S 的值都符合 T，也就是 T 包含 S。对应的内部调用是 `T:includeAll(S)`，目标在左。这个方向也适用于检查函数返回值。

## 从 TypeScript 案例取舍

[对照索引](references.md)中的对象身份、成员子类型和交叉类型比较案例分别改变对象形状或交换操作数。这里固定一对接口，逐项观察语义等价、赋值和转换，再用另一对同形接口作对照。Lua 表可以被多个名字引用，提示擦除后仍指向同一个表。把值作为较窄的接口使用，不会在运行时给它补字段。

## 规则

### REL-01 类型身份、包含与语义等价

**目标规则**　分别构造的两个类型可以有不同的对象身份，同时规定相同的值域。`Equal(S, T)` 同时要求 `S <: T` 与 `T <: S`。只满足一个方向时，较小的值域是较大值域的真子集。联合用作源类型时，目标必须覆盖源的全部分支。

```lua
(@let.Point = Interface {x=Integer})
(@let.Pixel = Interface {x=Integer, color=String})
const same:Equal(Point, Pixel) = false
```

两个接口都要求整数字段 `x`。满足 Pixel 的对象还必须具有字符串字段 `color`。多一项要求会减少符合条件的值，因此 `Pixel <: Point` 成立，反向不成立。

| 源 S | 目标 T | S 可用作 T | S 与 T 等价 |
| --- | --- | --- | --- |
| Pixel | Point | 可以，所需的 x 已存在 | 否 |
| Point | Pixel | 不保证有 color | 否 |
| Point | 另一个 `Interface {x=Integer}` | 可以，两者要求一致 | 是 |

**实现观测**　[同形接口](../../test/cases/conformance/relationships/equivalent.thlua)可以双向赋值并往返转换。[真子集](../../test/cases/conformance/relationships/proper_subset.thlua)中，Pixel 可作为 Point 返回，反向赋值报一条 `type not match`。[G20](../../test/internal/probes/20_interface_relations.lua)用独立构造的两组 Point 和 Pixel 从相反方向发起首次查询，再检查缓存命中和新上下文的结构比较，确认同形接口即使 TypeId 不同也能相互包含。

**边界**　是否相交是另一个问题。例如 `Interface {x=Integer}` 与 `Interface {y=String}` 可以由同一张表同时满足，彼此却没有完整包含关系。两种视图指向同一对象时，Lua 的相等比较可以成立。仅凭这一点不能证明两者可相互赋值或按 `@>` 转换。这个例子也不能推广为所有名义类都按字段形状判等，参见[类守卫与结构接口](../architecture.md)。

### REL-02 赋值兼容与绑定权限

**目标规则**　对已经定型的普通值，初始化和重新赋值都要求源符合目标。重新赋值还要求当前绑定允许修改。`local` 可以重新绑定，声明中的类型继续约束每一次写入。`const` 只允许初始化一次，即使新值的类型完全相同也不能重绑。

```lua
local retries:Integer = 2
retries = retries - 1
const left:Integer = retries
```

若把第二行改为 `retries = "one"`，绑定可写，写入类型不合要求。若把第一行改为 `const retries:Integer = 2`，减法仍能产生整数，重新绑定本身却不合法。这两种失败应分别定位到类型约束和绑定权限。

**实现观测**　[可变局部变量](../../test/cases/conformance/relationships/mutable_local.thlua)通过检查，[常量重绑](../../test/cases/conformance/relationships/const_reassignment.thlua)在第二行得到一条 `cannot assign to const variable 'retries'`。[SymbolVisitor](../../thlua/code/SymbolVisitor.thlua) 处理常量重绑，[Branch:mutSet](../../thlua/stack/Branch.thlua) 使用符号的声明类型校验写入，再更新当前分支中的变量事实。[有限联合的状态切换](../../test/cases/conformance/basic/literal_union.thlua)展示了声明类型可允许多个写入值。

**边界与待决**　`const` 约束名字重新绑定，不能据此推导表的全部字段都不可写。对尚未定型的函数字面量和表字面量，[AssignContext:tryIncludeCast](../../thlua/stack/context/AssignContext.thlua) 还会使用目标类型检查形参或字段。如何使这种推导不依赖不同调用点的处理顺序，需要另外验证。已定型接口的双向包含规则不能直接替代这个过程。

### REL-03 显式转换的方向、诊断与擦除

**目标规则**　转换作用于分析得到的类型。对于已经定型的表达式 `v`，先确定源 S 和目标 T，再按所写的操作检查。通过检查也不保证运行时执行了任何转换或验证。

| 写法 | 检查条件 | 条件不满足时 |
| --- | --- | --- |
| `v @ T` | 正向包含，即 `S <: T` | 报警告，级别 2 |
| `v @> T` | `S <: T` 或 `T <: S`，另须满足下述写权限要求 | 报错误，级别 1 |
| `v @! T` | 先从 S 排除 Nil，再检查剩余类型是否符合 T | 仍检查剩余成员，排除 Nil 的假设由使用者保证 |
| `v @? T` | 跳过包含检查 | 不以类型不匹配为由报告转换失败 |

**写权限的独立要求**　表中的方向和诊断适用于普通类型匹配。`@`、`@!`、`@>` 都不能授予没有证明的写权限，包括扩大其他别名必须接受的写入范围。仅有反向包含不构成证明。显式 `@?` 可以跳过检查，使用者承担别名失效的风险。见[写入反例](operations/04-assignability.md)和[返回元素传递](tuples/04-contexts.md)。

**同一对接口的四次转换**　沿用 REL-01 中的定义，令 `p:Point`、`v:Pixel`。在 [interface_casts](../../test/cases/conformance/relationships/interface_casts.thlua) 中，只有第三项产生诊断。

| 表达式 | 结果 | 原因 |
| --- | --- | --- |
| `v @ Point` | 通过 | Pixel 满足 Point 的全部要求 |
| `p @> Pixel` | 通过 | Point 包含 Pixel，使用者承担补充断言的风险 |
| `p @ Pixel` | 警告 | Point 不保证有 color |
| `v @> Point` | 通过 | 正向包含也满足 `@>` |

**实现观测**　[数值转换](../../test/cases/conformance/relationships/cast_directions.thlua)中，`Number` 经 `@` 转为 `Integer` 得到 `type not match when @` 警告。`Integer` 经 `@>` 转为 `Number` 通过，`Number` 经 `@>` 转为 `String` 得到 `@> cast fail` 错误。[普通扩大](../../test/cases/conformance/relationships/safe_cast.thlua)与[显式断言为单值](../../test/cases/conformance/relationships/contravariant_cast.thlua)分别覆盖两个方向。[InstStack:CAST_HINT](../../thlua/stack/InstStack.thlua) 实现这些分支，[AssignContext:includeAndCast](../../thlua/stack/context/AssignContext.thlua) 为普通 `@` 不匹配选择警告级别。

**运行边界**　[强制断言](../../test/cases/conformance/relationships/unsafe_cast_erases.thlua)将 `"seven" @? Integer` 赋给声明为整数的变量，运行输出仍为 `seven`。同理，`nil @! Point` 经擦除后还是 `nil`。若需要验证某张表确实有字符串字段 `color`，程序必须在使用前检查该字段，单独写 `p @> Pixel` 无法提供运行时保护。
