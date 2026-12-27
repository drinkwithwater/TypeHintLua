# Subtype · 子类型

**判断**　`Subtype(S, T)` 问源类型 S 的每个值能否满足目标类型 T 的全部使用要求。成立时记 `S <: T`。内部对应 `T:includeAll(S)`，目标作接收者。只要有一个合法的源值不能满足目标，就可以回答假。没有找到反例本身不足以回答真。

## 按类型给出依据

| 已定型输入 | 判定方法 | 有方向的例子 |
| --- | --- | --- |
| 基础值与单值 | 比较允许的值和数值表示 | `Literal(1) <: Integer <: Number`。浮点单值 `Literal(1.0)` 不属于 Integer |
| 空类型与全部值 | 空集不提供反例，全部值覆盖所有输入 | `Never <: T <: Any`，但不保证 `Any <: T` |
| 源为联合 | 每个分支都必须满足目标 | `Union(Integer, Nil)` 不能用于要求 Number 的位置 |
| 目标为联合 | 每个源值至少满足一个目标分支，所选分支可不同 | `Boolean` 满足 `Union(True, False)`，单独的 True 或 False 都覆盖不了它 |
| 只读接口，必填具名字段 | 目标所需的每个字段在源中都有保证，源字段类型满足目标的读取要求 | Pixel 满足 Point，详见[总览](00-foundations.md) |
| 同键形状的可写记录 | 读出需满足目标，按目标写回也要满足源，故对应字段类型须等价 | `Struct {x=Integer}` 不能用作 `Struct {x=Number}` |
| 已定型函数 | 目标允许的参数元组均为源可接受的输入，源可能返回的整个元组均满足目标 | `Fn(Number):Ret(Integer)` 满足 `Fn(Integer):Ret(Number)` |

例如把只收整数的函数用于允许传入 Number 的位置，调用者便可传入 1.5。这个合法的目标调用足以否定包含。返回值的方向相反，声明返回 Number 的函数未承诺一定返回整数。按位置比较固定元组时应保留元组边界，多分支返回不能把不同分支的各位置自由组合。详见[对象](../04-objects.md)和[函数](../05-functions.md)。

## 性质与反例

对稳定描述，子类型关系自反、传递。若两个方向都成立，得到[语义等价](02-equivalence.md)，不能推出同一身份。只有一个共同成员也不能推出包含，例如 `Union(Integer, Nil)` 和 `Union(String, Nil)` 都接受 nil，却互相都不包含。

检查传递性时，应独立确认两项前提成立，再要求第三项成立。若仅依据被测实现的结果选择前提，漏判一条边就会连带跳过本应执行的验证。

## 当前实现与边界

[BaseReadyType:assumeIncludeAll](../../../thlua/type/basic/BaseReadyType.thlua) 逐个访问源分支。`containsAtom` 回答布尔问题，`findCoveringAtom` 返回覆盖该分支的目标原子，供调用者找回对应事实。找到一个见证不承诺它唯一，也不证明整个源都已覆盖。详见 [G07](../../../test/internal/probes/07_containment_witness.lua)、[G19](../../../test/internal/probes/19_function_union_relations.lua) 和 [G20](../../../test/internal/probes/20_interface_relations.lua)。

结构验证先限于明确的必填具名字段和固定长签名。不从有限样例推断任意索引、重载、推导中对象或递归结构的完备判定。依赖未就绪时按[等待协议](09-resolution.md)处理，不能因尚未找到见证就判假。复用结论须保留方向和影响判断的接收者信息。对调实参时应读取反向结论。
