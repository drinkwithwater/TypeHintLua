# 06 递归类型

链表的 next 可以指向另一条同样的链。只要每一步要读什么、能写什么都已明确，检查器就应能比较两个这样的声明，无须先把它们展开成无限长的文本。下面用两个节点演示。

```lua
(@let.Link = Struct {value=Integer, next=OrNil(let.Link)})
const head:Link = {value=1, next={value=2}}
print(head.value, head.next!.value)
```

它输出 1 和 2。`OrNil` 允许链在第二张表结束。若改成 `next=let.Link`，声明仍可以成立，但上面的两节点值不再满足它。**能声明这种类型、能给出这样的值、能用某种语法初始化它，是三个问题。**

本章讨论有限声明图、普通记录与已知签名。详细判据和证据见[递归类型索引](recursive/README.md)。目标规则说明程序应当如何检查，实测说明当前检查器及擦除后的 Lua 分别做了什么。两者有差异时保留[独立记录](differences.md)。

### REC-01 引用和别名

**目标规则**　同一作用域内可先取得一个明确的名字引用，再绑定它指向的类型。别名沿用原类型的要求。一个名字最终没有声明时应报告错误。即使该位置允许 nil，也需要知道非空值应满足什么要求。

```lua
(@do
	let.Alias = let.Link
	let.Link = Interface {value=Integer, next=OrNil(let.Link)}
end)
const function use(x:Alias):Ret(Link)
	return x
end
print(use({value=1}).value)
```

在这个[前向引用](../../test/cases/conformance/recursive/forward_alias.thlua)中，Alias 和 Link 都能按 Link 读取。若两个字段都引用同一个子类型，程序可以给它们同一张表，也可以分别给两张符合要求的表。共享类型声明不要求共享运行时对象。

**实现观测**　前向引用通过并输出 1。[共享子类型](../../test/cases/conformance/recursive/shared_child.thlua)的两次调用均通过，分别读到 4、4 和 3、4。只把字段引用换成最终未绑定的 [`let.Missing`](../../test/cases/conformance/recursive/unknown_name.thlua) 时，报告 `type not setted`。分析中暂时等不到结果与最终缺少定义要分开，见[名字与构造依赖](recursive/01-model.md)。

### REC-02 构造环与诊断

**目标规则**　沿任意一条引用回路，至少有一处能先确定外层结构，把内部引用的检查延后。例如具名字段可以指回当前记录，也可以由两种记录相互引用。去掉可以延后的边，剩余依赖不得成环。纯别名环和 `Union(Integer, let.X)` 直接定义 X 的写法都要拒绝。诊断应定位导致循环的引用，并保留不依赖该环的其他错误。

一个声明组可以既含可延后的字段，又含必须立即解开的循环。以下[混合环](../../test/cases/conformance/recursive/mixed_loop.thlua)中，A 的 next 可以留到稍后检查，但要知道 B 的成员就必须知道 C，C 又直接引用 B。应报告 B、C 之间的循环。

```lua
(@do
	let.A = Interface {next=OrNil(let.B)}
	let.B = Union(let.A, let.C)
	let.C = let.B
end)
```

**实现观测**　开篇的[自引用](../../test/cases/conformance/recursive/self_link.thlua)和[整数、字符串交替的互引用](../../test/cases/conformance/recursive/mutual_link.thlua)均通过。后者输出 1、tea、2。[别名环](../../test/cases/conformance/recursive/alias_loop.thlua)、[直接联合环](../../test/cases/conformance/recursive/union_loop.thlua)和混合环分别在第 2、1、3 行报告 `recursive build type`。三例擦除后均能输出 1，这不能证明检查器在报错后还检查了后面的声明。构造依赖错误也不判定两个已经构造好的记录是否相容。

把无关的类型错误放在[联合环之前](../../test/cases/conformance/recursive/independent_before.thlua)时，检查器同时报告类型不匹配和构造环。放在[联合环之后](../../test/cases/conformance/recursive/independent_after.thlua)时，只报告构造环。两种顺序中的赋值都不依赖循环类型，都应收到类型不匹配诊断。

对已经依赖这个环的查询，还要逐项传达构造失败或明确撤销等待。生产任务退出和查询完成分别验证。[等待者实验](recursive/07-recovery.md)发现，同一管理器中原请求、同时等待的请求、后到的重试以及共享依赖的另一对对象，都可能继续等待已经退出的生产任务。

### REC-03 结构等价和包含

**目标规则**　稳定的普通递归结构按展开后的字段要求比较。一个只读源接口满足目标，要求源允许的每次读取都符合目标。在本节只读记录域内，语义等价当且仅当两个方向都成立。改变节点名字、环长或共享方式，只要所有读取要求保持不变，就不应改变结论。类型对象身份和带名义要求的类另按其各自规则判断。

用三种只读链做对照。表中的 next 都允许 nil。

| 类型 | value | 非空 next 指向 |
| --- | --- | --- |
| A | Integer | A |
| B₀ | Integer | B₁ |
| B₁ | Integer | B₀ |
| C₀ | Integer | C₁ |
| C₁ | String | C₀ |

A 与 B₀ 的第一层一致，下一步要比较 A 与 B₁，再下一步回到最初的一对。所有层的要求都有依据，故二者等价。A 与 C₀ 则在 `next.value` 上冲突，第二层分别放整数和字符串即可推翻两个方向。回到已比较过的一对也不能忽略同层其他字段，完整推导见[结构关系](recursive/02-relations.md)。

若回边经过函数参数，应将源和目标交换后另立比较要求。在[四种固定签名](recursive/05-signatures.md)组成的有限、已就绪且有成员的记录图中，可把两个方向的有序对放入同一候选集，反复剔除不满足局部条件或依赖的对。此处求的是结构包含的最大解，不能据此断言负位置递归的值集合有唯一解。

**实现观测**　[一环和二环互赋](../../test/cases/conformance/recursive/period_equivalent.thlua)通过。[第二层发生冲突](../../test/cases/conformance/recursive/deep_conflict.thlua)时，两处赋值均报告 `type not match`。把整条链的 Integer 改成 Number 后，[只读方向对照](../../test/cases/conformance/recursive/readonly_direction.thlua)只拒绝从 Number 链赋给 Integer 链。调用者可以传入含小数的链。

### REC-04 成员和共同值

**目标规则**　允许用有限张 Lua 表组成环来满足必填的递归引用。要逐一核对字段值和回边，缺少必填边必须拒绝。判断两个只读类型能否有共同值时，任何一张确实满足双方的表都足以证明交叠。求精确交集还要覆盖全部这样的表。

对带写入能力的对象，当前能从同一张表读到合适的值，仅证明这次读取。要证明共同契约，须存在一个共同状态，使任一侧获准的操作都能保持两侧保证。即使契约能共存，也不一定能从任一侧取得另一侧的写权限。见[四种视图的有序对](recursive/06-permissions.md)。

A 与 C₀ 互不包含，却共享短链 `{value=1}`。若 next 存在，它的 value 就得同时是整数和字符串，所以共同表的 next 必须缺失。若将每个 next 都改成必填，第二层的冲突已无法避开，两种链不再有共同表。单独看必填的整数链，一张表就能满足它。

```lua
local cell = {value=1}
cell.next = cell
assert(cell.next == cell and cell.value == 1)
```

**实现观测**　[同一短表赋给两个接口](../../test/cases/conformance/recursive/short_leaf.thlua)通过。[把它同时交给相等比较](../../test/cases/conformance/recursive/short_witness.thlua)在 Lua 中得到 true，检查却因 `non-representable overlap` 报错。这一比较应可返回 Boolean，无需先构造精确交集。

[缺少必填回边](../../test/cases/conformance/recursive/missing_backedge.thlua)的初始化报 `type cast fail`。[自指的整数链](../../test/cases/conformance/recursive/required_cycle.thlua)和[两种必填链的冲突](../../test/cases/conformance/recursive/required_conflict.thlua)先在程序中构造并核对具体值，再用 `@?` 指定类型。前者能通过后续普通赋值，读回自身及整数 1。后者的比较可声明为 False，执行也得到 false。`@?` 跳过了构造结果进入声明类型时的证明，这两例不验证自动推导能否认出这些环。

### REC-05 写权限和函数方向

**目标规则**　读取可协变，写入须保护原有别名。可写字段既要按源到目标检查读取，也要按目标到源检查写入。接口只限制通过这个视图直接写字段，不会冻结它返回的可写子对象。把一条可写整数链用于只读数值链是允许的，通过这个只读视图把 value 改成小数则应拒绝。

已声明函数的参数按相反方向检查，正常结果按原方向检查。令 Wide 为每层 value 都是 Number 的只读链。`Fn(Wide):Ret(A)` 可以赋给 `Fn(A):Ret(Wide)`，因为它能接收所有整数链，也能交付数值链。方法还须能接收调用它的对象。详见[递归位置与方向](recursive/03-composition.md)。

**实现观测**　[扩大可写字段](../../test/cases/conformance/recursive/writable_alias.thlua)在建立别名处被拒绝。[通过只读视图写入](../../test/cases/conformance/recursive/readonly_write.thlua)却漏报，原引用读出浮点数。两例擦除后都确认 next 指回自身。[经接口读取可写的 next 再写 value](../../test/cases/conformance/recursive/nested_write.thlua)通过并读到 2，这次写入的接收者有写权限。

[参数逆变与结果协变](../../test/cases/conformance/recursive/function_direction.thlua)通过。[分别反转一个方向](../../test/cases/conformance/recursive/function_parts.thlua)的两次赋值均被拒绝。[递归接收者](../../test/cases/conformance/recursive/receiver.thlua)通过，调用 `view:read()` 得到 3。这些例子不覆盖任意递归函数的精确交集。

把签名放进记录内部，令 X、Y 的 value 分别为 Integer、Number。字段 `apply=Fn(Self):Ret(Self)` 的 Self 表示所属记录。判断 `X <: Y` 时，结果需要 `X <: Y`，参数还需要 `Y <: X`，后者被小数推翻。两边仍可以共用一个忽略参数、返回这张共同表的闭包。只保留参数时也有共同实现。[把相等结果声明成 False](../../test/cases/conformance/recursive/cycle_neg_false.thlua)却通过了检查，同一张表实际比较为 true。见[签名方向与共同实现](recursive/05-signatures.md)。

从只读链取得的后继仍只读。通过后继写 value 或删除 next，以及直接替换根的 next，都应拒绝。当前三例均漏报。[经 `@>` 转为可写数值链](../../test/cases/conformance/recursive/via_reverse.thlua)也漏报。即使反向包含成立，仍须单独证明写权限。显式跳过检查可用 [`@?`](../../test/cases/conformance/recursive/via_unchecked.thlua)。

### REC-06 递归元素与完整元组

**目标规则**　[第 05 章](05-functions.md)的完整元组联合也适用于递归元素。固定返回严格匹配数量，可以有相同或重叠首项。每个可能的源序列都需要由目标中的某个完整分支接纳。不同序列可以由不同分支覆盖。

| 输入 | 目标与实测 |
| --- | --- |
| [首项相同、长度不同](../../test/cases/conformance/recursive/same_head.thlua) | `Ret(Integer):Ret(Integer,A)` 应允许。实际在签名构造处报首项不独立，后续比较受阻。运行时两条分支各返回 1 项和 2 项 |
| [互斥首项](../../test/cases/conformance/recursive/distinct_tags.thlua)与[第二项冲突](../../test/cases/conformance/recursive/payload_conflict.thlua) | `Ret(True,A):Ret(False,String)` 的成功分支改成 B₀ 后赋值通过，改成 C₀ 后被拒绝。两例都能实际检查第二项 |
| [第二项含签名回边](../../test/cases/conformance/recursive/tag_loop_ok.thlua)与[反向冲突](../../test/cases/conformance/recursive/tag_loop_bad.thlua) | 仅改变 True 分支第二项内的 value。相同的递归签名通过，改成会使参数方向冲突的载荷后被拒绝。方法参数与结果权限的独立对照见[组合实验](recursive/08-composition-tests.md) |
| [固定可空尾项](../../test/cases/conformance/recursive/nullable_tail.thlua) | `Ret(Integer,OrNil(A))` 必须有两项。只返回整数却未报错。擦除后分别测得缺位为 1 项、显式 nil 为 2 项 |
| [可变尾部](../../test/cases/conformance/recursive/repeat_tail.thlua) | `RetDots(Integer,B₀)` 可在整数后接零个或多个 A。检查通过，运行分别得到 1 项和 3 项 |
| [多个目标共同覆盖](../../test/cases/conformance/recursive/split_coverage.thlua) | `Ret(Boolean,A)` 应满足 `Ret(True,A):Ret(False,A)`。现有签名比较误报 `type not match` |

直接转发保留结果个数。拆成两个变量再返回时，原本缺少的第二项可能变成显式 nil。判断成功标志后要读取对应的递归对象，还须确认结果来自同一次调用。元组自身的运算见[元组规范](tuples/README.md)，递归比较的等待与复用边界见[计算状态](recursive/04-state.md)。
