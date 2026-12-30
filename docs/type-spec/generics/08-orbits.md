# 实参变化、非根回边与有界前缀

同一个泛型声明可以产出一串不同的请求，只有后半段在循环。若从第一次出现模板名的地方开始折叠，就会把不同的载荷混在一起。[GEN-07](../07-generics.md)沿用第 06 章有向比较的前提。先确认依赖可以发布，再比较已知结构。另见[首次递归实验](04-recursion.md)。

## GA6　先找回边指向哪一个实例

[先变后稳的程序](../../../test/cases/conformance/generics/orbit_stem.thlua)只在第一次调用传入 String。此后每个后继都用 Integer。

```lua
(@let.Stem = Template(function(T)
	return Interface {value=T, next=OrNil(let.Stem(Integer))}
end))
(@let.Loop = Interface {value=Integer, next=OrNil(let.Loop)})
(@let.Entry = Interface {value=String, next=OrNil(let.Loop)})
const x:Stem(String) = {value="a",next={value=2,next={value=3}}}
const view:Entry = x
print(view.value, view.next!.next!.value)
```

| 到根的 next 步数 | 实际请求 | 正确展开 | [错接根的展开](../../../test/cases/conformance/generics/orbit_stem_bad.thlua) |
| ---: | --- | --- | --- |
| 0 | Stem(String) | Entry 读 String | Entry 读 String |
| 1 | Stem(Integer) | Loop 读 Integer | Loop 读 Integer |
| 2 | Stem(Integer) | 回到 Loop | 回到 Entry，读 String，与 3 冲突 |

两个程序擦除后都打印 a 和 3。错误展开在第 7 行第 7 列报 `type not match`。若预期模型总把最后一条边接回根，它自己就会给出错误的答案。

### 令声明、实参和载荷逐项变化

- [A 与 B 互递归](../../../test/cases/conformance/generics/orbit_mutual.thlua)中 A 用 T，B 用固定的 String，两个模板都把 T 原样传给对方。若只保存实参而忽略声明，就会错误地略过 B。把 B(Integer) [改为 B(String)](../../../test/cases/conformance/generics/orbit_mutual_bad.thlua)，直读字段仍相同，沿下一步才会冲突。
- [三参数轮换](../../../test/cases/conformance/generics/orbit_three.thlua)每次按 B、C、A 继续请求。第三项允许小数，若[只改目标第三项](../../../test/cases/conformance/generics/orbit_three_bad.thlua)为 Integer，沿两条边才会拒绝 2.5。三个参数相同时周期一，四参数交替重复时周期二。判断重复需考虑整个有序实参列。
- [跨声明即时环](../../../test/cases/conformance/generics/orbit_immediate.thlua)中 A 要求 B 的结果，B 又要求 A 的结果。[混合环](../../../test/cases/conformance/generics/orbit_mixed.thlua)还含一条合法的可延后记录边。构造联合时仍要得知 B 的成员，未消除即时依赖。分别在第 5、7 行报告 `recursive build type`。内部另验未发布成员和结果。请求是否结束见[恢复专题](09-recovery.md)。

### 比较义务与编号无关

[参考模型](../../../test/properties/inst_cycles.py)把所属声明和已知的有序实参记为状态。每一步先写出载荷，再按固定规则前进。首次遇到重复状态时，保留第一次出现的序号。对照侧直接列出字段序列和所指序号。模型不使用实际对象身份、缓存键或检查器的包含结果。

[Lua 探针](../../../test/properties/inst_recursive.lua)一侧经真实模板构造，另一侧用异步占位直接连边。从字段、函数参数或结果回读每个节点。对比两个展开时同步向前走，直到同一对节点再次出现。周期一与载荷相同的周期二可等价，若回边改变未来某一位置的载荷则必须拒绝。此方法只对单一后继和这里限定的签名形状成立。图的相等不替代有向包含。

以下均用源序列 `String,Integer,Integer,…` 与目标序列 `String,Number,Number,…`。把根上的后继放在不同位置。正向表示源满足目标，反向表示目标满足源。

| 后继位置 | 正向 | 反向 | 区分依据 |
| --- | --- | --- | --- |
| 可空只读 next | 是 | 否 | 数值后继可能读出小数 |
| 可空可写 next | 否 | 否 | 一侧允许写入小数，另一侧承诺读到整数 |
| 仅在函数结果 | 是 | 否 | 沿结果保持方向 |
| 仅在函数参数 | 否 | 否 | 一次参数边反向，第二次再次反向。两个方向分别在第一、第二步暴露冲突 |
| 同时在形参与结果 | 否 | 否 | 两种义务均须满足 |

字段方向由[记录模型](../../../test/properties/graph_model.py)计算，形参和结果方向由[签名模型](../../../test/properties/graph_signatures.py)消去冲突节点对。每对再置于 `Ret(True,T):Ret(False,String)` 的第二位置核对，不能丢掉标签后的载荷。这里只判断结构关系，没有从互不包含推出不存在共同函数。

## 两种预算能看到什么

既有 INST-07 以不同包装请求相同外层模板。新增实验用显式阶段参数控制哪一步开始或停止包装。使用独立管理器分别构造 3 步与 6 步，创建最后一项时主动停止请求后继。每步沿必填 item 计深度，另查两次的公共载荷前缀。末端少了一条人为省略的边，不拿这个差异比较完整图。

| 变换 | 前三项 | 六项观测 |
| --- | --- | --- |
| stable，每步 Id | 0、0、0 | 0、0、0、0、0、0 |
| late，先 Id 后 Box | 0、0、0 | 0、0、0、1、2、3 |
| grow，每步 Box | 0、1、2 | 0、1、2、3、4、5 |
| plateau，前两次 Box 后改 Id | 0、1、2 | 0、1、2、2、2、2 |

这两对短前缀完全一样，却各自在第四项出现区别。对任意未知模板，观察到的前缀只能支持已读到的部分。对于这里手写的四个受控变换，可以从构造规则推导预期。预算截止时不能把任意后续部分解释成 Never，也不能据此宣告计算发散。回放不能提高固定预算。缺少阶段、越界、异常退出或超时均报执行错误。

## GA8　固定实验和生成实验

**INST-15**　20 个有限图样本覆盖 8 个非根回边和 14 个不成立的比较方向。每个核对实例、手写图、首次两向、标签两向、再次构造的形状及重查两向，共六项。两种即时环各两项。四组前缀各三项，合计 `20 × 6 + 2 × 2 + 4 × 3 = 136` 项。

**INST-17**　轮换三种请求、五种字段或签名位置，改变创建顺序和首次包含方向。每份至多四个参数，每侧最多四个节点，均受深宽中的较小者限制。每个样本单独创建管理器，外层回调上限八次，按最多 30 份分批启动探针，每个进程限时 30 秒。

| 种子 | 样本 | 每种创建与查询顺序 | 非根回边 | 不成立的包含方向 | 断言 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1729 | 12 | 3 | 3 | 11 | 72 |
| 527 | 120 | 30 | 24 | 112 | 720 |

表中不成立的方向是有反例的模型预期，只有检查器与它相反时才算失败。失败时先缩掉其他样本。若整个参数列含重复周期，再尝试缩短列，要求保留同一轨迹、手写展开、权限、签名、查询顺序与失败组合。故障注入另见[九项自测](../../../test/properties/test_inst_cycles.py)。

**旧证据的解释。** INST-07 的 12 项 `reuse`、即时环回调计数及两项前缀轨迹仍逐一精确核对。报告把它们单列为 15 项实现回归。旧图按原记录比对，若将来改变展开表示，需用本节的同步比较复核。INST-15、17 各次回调计数和重复查询的对象身份只写入 `trace`，不能用它们替代载荷和签名断言。

```sh
python test.py --filter GEN-07
python test.py --no-build --properties --filter INST-15
python test.py --release --generate 120 --seed 527 --depth 4 --width 4 --filter INST-17 --spec-strict
python -m unittest discover -s test/properties -t test -p test_inst_cycles.py
```
