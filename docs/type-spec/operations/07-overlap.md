# Overlap · 是否存在共同值

**判断**　`Overlap(A, B)` 问能否找到同时符合两个约束的值。给出一个这样的值就能证明真。要判假，须证明两边不可能同时满足。尝试了若干候选都失败，只能否定这些候选。

**对象和调用的证据**　对可写对象，同时符合要求还包括维持两边获准操作的保证。[可写数值链与只读整数链](../recursive/06-permissions.md)可以从同一张表读到 1，但前者获准写入 1.5，任何共同初态都无法保护后者。对函数，即使两个方向的包含都失败，仍应核对是否存在同一实现满足双方调用。[递归签名](../recursive/05-signatures.md)给出可以忽略参数的共同闭包。这两种判据都不要求先构造精确交集。

## 证据怎样使用

| 输入 | 答案 | 证据 |
| --- | --- | --- |
| `Never` 与任意类型 | 假 | 左侧没有成员 |
| `Integer` 与 `Number` | 真 | 整数 1 |
| `Interface {x=Integer}` 与 `Interface {y=String}` | 真 | `{x=1, y="a"}` |
| `Interface {[String]=Integer}` 与 `Interface {x=String}` | 假 | 必填键 x 满足宽索引的键约束，却无法同时保存整数与字符串 |
| 同一宽索引与 `Interface {x=OrNil(String)}` | 真 | 空表，两边都允许 x 缺失 |

最后两行的区别在于是否强制键出现，详见 [OBJ-04](../04-objects.md)。最后一行给出目标推导依据，不能凭此宣称检查器已经通过相应用例。具名字段与宽索引的联合约束需要分别判断必填性和出现时的值域。

## 与其他查询的关系

按规范，正确完成的[交集](06-intersection.md)返回 `exact` 或 `overlap` 都能证明真，返回 `empty` 能证明假。只要求布尔答案时，一个与两边都兼容的具体对象就够了。若 `A <: B` 且 A 非空，也可推出交叠。少了非空前提，取 A 为 Never 即可推翻结论。

交叠对称，在任一侧扩大值域后会保留原来为真的结论。对联合有 `Overlap(A ∪ B, C) = Overlap(A, C) 或 Overlap(B, C)`。任意一个已证明为真的分支即可判真，判假需要全部分支都不相交。交叠不传递。Integer 与 `Union(Integer, String)` 交叠，这个联合与 String 也交叠，Integer 与 String 却不相交。

**相等表达式的边界**　同一张普通表可以通过不同的接口被观察，存在共同值说明两个引用有可能相等。它不承诺任取两个值一定相等。Lua 整数和浮点表示可以在数值上相等，见 [BASIC-01](../01-basic.md)。有自定义相等元方法时也需要另行判断。不能把 `Overlap` 无条件等同于 `==` 的可能结果。

## 当前观测与复用

[G08](../../../test/internal/probes/08_intersection_protocol.lua) 直接检查 `intersectSome` 和精确交集的区别。[ALG-03](../03-algebra.md) 的两个接口比较在源码层仍要求精确结果。宽索引[先创建](../../../test/cases/conformance/objects/index_first.thlua)与[后创建](../../../test/cases/conformance/objects/field_first.thlua)又会产生不同的检查结果。验证此差异要保持查询方向不变，在各自的新会话里交换构造顺序。

固定解释环境中的最终布尔结论可以交换操作数复用。不能把临时假设、未就绪或查询失败缓存为否定答案。互不包含的两个函数签名能否由同一实现满足依赖调用约束，两次包含失败不能证明交集为空。

[STR-04](10-algebraic-laws.md#str-04-互不可比签名的共同函数)给出一个明确的反例。接受 Number、返回 Integer 的同一个函数，既可服务只传 Integer 的调用者，也可服务接受 Number 返回值的调用者。当前两个签名都接纳它，双向 `intersectSome` 却都返回假。参数域互斥的签名也可以共用一个接受两者联合的函数。两个方向的结果一致，只能验证对称性。见[签名对照和待决的非正常返回](function-intersections.md)。
