# 方法、返回分支和延迟字段的组合验证

## GRAPH-11 怎样让比较真正走到返回值

给一个只读接口 Source 添加字段 run，首参引用 Source 自己。在目标接口上用方法声明同名字段。下式是测试中两个签名的简写。

```text
Source.run = Fn(Source, Accept):Ret(True, Result):Ret(False, String)
Target.run = Mfn(Offer):Ret(True, Wanted):Ret(False, String)
```

[观测器](../../../test/properties/graph_combined.lua)把目标方法绑定到 Source，核对实际生成的首参、第二个形参和两个完整分支。再次绑定到 Source 得到同一签名对象，另取一个同形接收者时首参必须换成该对象。对象是否复用只记录当前实现。语言要求是首参和调用者相符。另见用不同接收者核验同一调用外观的[通过](../../../test/cases/conformance/recursive/receiver.thlua)与[拒绝](../../../test/cases/conformance/recursive/receiver_reject.thlua)程序。

**Source 能否满足 Target。** 调用方可以给出 Offer，因此须能从 Offer 取得 Accept 视图。成功分支给出 Result，因此须能从 Result 取得 Wanted 视图。失败分支固定为两项 `(False, String)`，两边均按完整分支比较。两个标签互斥，不能用失败分支代替成功分支的第二项。两个位置用不同的递归链，避免参数检查替返回位置预先求出关系。

[独立判据](../../../test/properties/graph_combined.py)按[读写权限](06-permissions.md)分别计算两项要求。下表 W、R 分别指可写与只读，i、n 分别指 Integer 和 Number。next 均可缺失，非空时指向同一种链。

| 样本 | Offer → Accept | Result → Wanted | 应成立的关系 |
| --- | --- | --- | --- |
| read | Wi → Rn | Wi → Rn | 两项都成立 |
| writable | Wi → Wi | Wi → Rn | 参数要求可写，调用方仍有权限 |
| require-write | Rn → Wi | Wi → Rn | 参数失败，返回通过 |
| return-view | Wi → Rn | Ri → Rn | 只读结果可以扩大读取范围 |
| return-cell | Wi → Rn | Wi → Wi | 返回相同写契约成立 |
| widen-write | Wi → Rn | Wi → Wn | 参数通过，结果不得扩大写入范围 |

从 read 到 writable 再到 require-write，每次只换一个形参视图。把 read 的结果改为只读得到 return-view。只改变 read 的目标结果权限得到 widen-write，再把其载荷改为整数得到 return-cell。每行分别检查接收者、形参元组、完整返回分支、函数包含、对象包含及重复查询。接收者和失败分支固定时，后三个判断都要求参数和结果两项同时成立。六行共 36 项。

**语言侧另测一条经过签名的回边。** [tag_loop_ok](../../../test/cases/conformance/recursive/tag_loop_ok.thlua) 和 [tag_loop_bad](../../../test/cases/conformance/recursive/tag_loop_bad.thlua) 的成功载荷含 `apply=Fn(Self):Ret(Self)`。只把目标载荷的 value 从 Integer 改为 Number，参数的反向要求就失败，后一个程序在赋值处被拒绝。两例擦除后都实际调用两条分支，成功时读到 1，失败时读到 false 和 missing。[相同首项](../../../test/cases/conformance/recursive/same_head.thlua)在签名构造时就报错，不能计作第二项比较。这里沿用[元组覆盖规则](../tuples/02-operations.md)，没有放松固定返回数量。

## 何时可以重新发问

将成功结果链的 value 留作未发布的 D。禁等时在同一个 QueryContext 试查对象包含，应因缺少依赖而拒绝本次查询。退出后核对禁等范围和 D 的状态，再用返回假的回调重查对象正反向、签名和交叠，排除因路径标记残留而直接返回真。此时不应有最终关系。

- `late`、`late-widen` 随后发布 Integer，分别重做 read、widen-write 的判断。二者各检查 8 项。发布使比较成为可能，不能赋予原先没有的写权限。
- `cycle` 改为生产 D 之前先要求上述对象关系。方法比较需要 D，因此应报告构造环。核对接收者、禁等、假设清理、错误、两向均未发布且 D 未就绪，以及同一管理器中另一对可写整数链到只读数值链的单向关系，共 6 项。没有计划在这条失败路径上检查已完成的结果。能查询无关对象不能证明原等待者已经结束，后者见 [GRAPH-10](07-recovery.md)。

九个样本合计 **58 项**。记录中的 `evidence.stages` 给出各样本的判据。缺少任一期待阶段时实验报错，不接受部分结果。这个实验没有在同一个查询里同时制造接收者不符和构造失败，不能由此规定两种诊断的优先级。

## GRAPH-12 生成与缩减的范围

[生成器](../../../test/properties/graph_generated.py)轮换 ret、param、mixed、double 四种[签名方向](05-signatures.md)，每对图共用一种形状。节点用 Integer、Number 或 String，沿唯一的签名后继到达一条环。两边具有相同的前缀长度和环长，右图重新编号。节点多于一个时右根不在首位。每 16 对中的前 4 对保持所有载荷，单节点时重编号可能不产生变化。其余各对改动一至 width 个不同位置，至多等于实际节点数。

- 节点上限为 `2 ** depth`。mixed 对一个后继同时产生两个方向的义务，另限最多 4 个节点。双重逆变只嵌套一层回调。现有生成器不生成任意嵌套、重载或效果。
- 每对用两种创建次序、两种初查方向、先查记录或先查函数，共八种会话。每次核对构造与四次有向查询，共 40 项。默认 12 对为 480 项，120 对为 4,800 项。`renamings` 记录载荷未变的对数，`failedDirections` 记录模型中不成立的方向数，均不是实测失败数。
- 两边的 value 可能完全没有共同值。生成组只查结构及两向包含，逐对保留 `path` 和 `fnPath`。固定组 GRAPH-08 另用满足双方要求的闭包和表验证交叠。两个组都不以实际比较结果筛选输入。
- 每个失败样本保留完整会话和相关断言。缩到单对后才尝试同步删除无环前缀，重新核对方向、路径、环长及根编号条件。对照[故障自测](../../../test/properties/test_graph_combined.py)，仅重复查询错误也不能被首次查询的结果掩盖。

```sh
python test.py --properties --filter GRAPH-11
python test.py --no-build --filter tag_loop
python test.py --no-build --generate 12 --seed 1729 --filter GRAPH-12
python test.py --release --generate 120 --seed 527 --depth 4 --width 4 --filter GRAPH- --spec-strict
python -m unittest discover -s test/properties -p test_graph_combined.py -t test
```

回放使用报告中的实际文件和输入，见[测试指南](../../../test/properties/README.md)。其他生成图的 next、fork 和联合分支属于 GRAPH-07，不能按本组的签名方向计数。
