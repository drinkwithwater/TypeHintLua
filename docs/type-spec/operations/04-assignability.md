# Assignable · 赋值兼容

**判断**　`Assignable(S, T, C)` 问在上下文 C 中能否把源表达式交给要求 T 的位置。S 是该位置的源类型。C 至少区分初始化和再次写入、绑定或字段的写权限、是否存在显式转换，以及调用或返回时的元组位置。若需要接收者或分支事实，也须一并保留。

一次判断要记录写入是否许可、类型要求是否满足和相应诊断。带警告继续检查与无诊断通过应可区分。未能完成判定时，保留缺少的依赖。检查器为了继续报告其他问题而给出的恢复类型，不能充当本次赋值合法的凭据。

## 已定型普通值的判定

1. 确认目标位置允许本次操作。常量可以初始化，不能再次绑定。接口视图的目标约定是浅只读，不能从该视图直接写字段。
2. 没有显式提示转换时，要求 `S <: T`。在函数调用与返回位置，先按 Lua 规则进行元组调整，再检查对应的参数或返回契约。
3. 有显式转换时，先检查转换本身，再以转换后的静态类型检查目标。即便强制断言绕过了类型比较，也不会获得新的绑定或字段写权限。

下面从声明为 Integer 的参数 i 取值，目标类型也为 Integer，只改变写入位置。

| 位置 | 目标判断 | 依据 |
| --- | --- | --- |
| `const n:Integer = i` 的初始化 | 允许 | 初次绑定可接受整数 |
| 已初始化的常量 n，再写入整数 | 拒绝 | 名字不可重绑 |
| `local n:Integer` 再写入整数 | 允许 | 可写且满足声明 |
| `Struct {x=Integer}` 的字段 x | 允许 | 对应字段可写 |
| `Interface {x=Integer}` 的字段 x | 拒绝 | 当前引用只有读权限 |

固定一个目标为 Integer 的可写位置，写入字符串也要拒绝。只看绑定权限或只做子类型查询都会漏掉一类错误。

## 显式转换与普通赋值

设转换目标为 U。对已定型的源，`S @ U` 所表示的检查要求 `S <: U`，不满足时报告警告。`@>` 要求 `S <: U` 或 `U <: S` 至少一个方向成立，否则报告错误。`@!` 先排除 nil 再检查，`@?` 跳过对应的包含证明。这里的 S 代表表达式类型，实际写法及示例见 [REL-03](../02-relationships.md)。

例如 `Integer` 经 `@>` 可断言为 `Number`，`Number` 经 `@>` 又可断言为某个浮点单值。不能因此推断 Integer 与这个浮点单值也能直接按 `@>` 转换。对不同转换、权限或推导状态组合起来的赋值关系，不能无条件使用传递律。

## 当前实现与验证边界

[SymbolVisitor](../../../thlua/code/SymbolVisitor.thlua) 检查常量重绑，[AssignContext](../../../thlua/stack/context/AssignContext.thlua) 处理类型约束与待定型函数和表的匹配，[InstStack](../../../thlua/stack/InstStack.thlua) 解释转换。比较[普通局部变量](../../../test/cases/conformance/relationships/mutable_local.thlua)、[常量重绑](../../../test/cases/conformance/relationships/const_reassignment.thlua)和[数值转换](../../../test/cases/conformance/relationships/cast_directions.thlua)时应保留警告与错误的级别。接口[直接写入](../../../test/cases/conformance/objects/readonly_write.thlua)和[别名写入](../../../test/cases/conformance/objects/alias_write.thlua)目前仍有漏报，见[已知差异](../differences.md)。

只有在权限、操作方式和全部相关类型都稳定时，才可复用相应判断。不能仅凭一对 TypeId 缓存整次赋值。需要目标类型来推导形参或表字段时，按[就绪协议](09-resolution.md)区分继续推导与确定的拒绝。完整的自动推导顺序留待后续章节。
