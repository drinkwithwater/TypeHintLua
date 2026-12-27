# 单文件回归迁移索引

原来 `legacy/` 下的 20 个用例拆为 34 个独立场景。每个场景都验证编译、生成的 Lua 能被 `loadfile` 加载，以及完整的检查诊断。原套件没有运行这些程序的要求，其中包括无终止条件的构造器和仅用于制造源类型的强制转换。

[清单](../manifest.json) 的 `origin` 对应原用例名。下表的原路径相对于旧版 `test/`，省略 `.thlua` 后缀。行号为迁移时的位置，`13→9 ×2` 表示旧第 13 行的两条诊断迁到新第 9 行。共 70 处标记，保留 89 条错误、4 条信息，包括同一位置的重复诊断。每条的文件、行、列、级别和消息分别在清单中核对。

## 类、闭包和调用

| 原文件及行段 | 新场景 | 诊断行映射 | 覆盖和改动 |
| --- | --- | --- | --- |
| `caseClass/caseFillMember` 2–17 | [class_receiver](class_receiver.thlua) | 12→8 | 先定义构造器再补方法，实例局部变量遮蔽同名方法表。新增从 `self` 读取整数字段的检查。 |
| `caseClass/caseRecur` 2–20 | [mutual_constructors](mutual_constructors.thlua) | 无 | 两个 `__index` 自指的类通过构造器字段互相引用。新增从第一层读回第二层所有者的类型断言。 |
| `caseFlow/caseUpValue` 3–25 | [closure_capture](closure_capture.thlua) | 16→14、18→16、20→18 | 两条路径均建立即时 open 和普通闭包。真分支验证返回整数，假分支保留两个加法错误和一个调用点错误。 |
| `caseFunc/caseAutoFn` 2–6 | [auto_unused_parameter](auto_unused_parameter.thlua) | 3→3 ×2 | 保留空函数体和一次整数调用。无约束形参的两条同位置诊断都要核对。 |
| `caseFunc/caseAutoFn` 8–34 | [auto_forward_arity](auto_forward_arity.thlua) | 13→9 ×2、23→15、32→21 | 同一作用域中分别转发到零、一、二元目标，三组都先传错再传对。零元的多余实参触发两条诊断。 |
| `caseFunc/caseAutoFn` 36–62 | [auto_pack_position](auto_pack_position.thlua) | 41→7 ×3、51→14 ×2、60→20 | 依次测试前置固定值、后置固定值、后置与完整转发共用一包。第二组先传对，另两组先传错。 |
| `caseFunc/caseAutoFn` 64–86 | [auto_through_open](auto_through_open.thlua) | 73→10、79→16、85→22 | 同一二元 open 适配器分别接收固定值、整个包、首项和尾包。三组都先传整数再传字符串。 |
| `caseFunc/caseAutoFn` 89–98 | [auto_short_callback](auto_short_callback.thlua) | 91→3、94→6、97→9 | 二元回调只收到一项。保留回调调用、open 转发与第二次错误调用三处诊断。 |
| `caseFunc/caseAutoReturn` 2–6 | [unresolved_return](unresolved_return.thlua) | 4→3 | 保留直接返回未定型形参的错误。新增有整型签名的对照函数。 |
| `caseFunc/caseCall` 3–16 | [call_fixed_parameters](call_fixed_parameters.thlua) | 6→4、12→8、14→10 ×2 | 覆盖一元参数错误、二元的第二项错误和整数包转发至异型二元目标。前两种增加合法调用。 |
| `caseFunc/caseCall` 18–41 | [call_typed_varargs](call_typed_varargs.thlua) | 22→4 ×2、23→5、24→6、27→10、35→15 ×2、37→17、38→18 ×2 | 纯整数包覆盖空包、字符串、首尾 nil、前置与后置。固定前缀另测颠倒、缺省、完整包与合法展开。 |
| `caseFunc/caseCall` 45–61 | [call_open_arity](call_open_arity.thlua) | 49→4 ×2、55→8、60→12 ×3 | 三个实参传入 open 后依次调用二、三、四元函数和可空第四项的函数。保留目标重名、内部三条及外层三条诊断。 |
| `caseFunc/caseMixOpen` 2–32 | [mixed_actions](mixed_actions.thlua) | 23→14、31→21 | 未用的 open 参数不阻止空调用。新增字段分别测试带 `__newindex` 的表与普通表混合、两个普通表混合。 |
| `caseFunc/caseOpenAuto` 2–23 | [open_infers_callback_pack](open_infers_callback_pack.thlua) | 15→15、21→21 ×5 | 回调依次约束整包、与首项拆开的尾包、预填两项后的尾包。最后一组的首项类型错误且有两个多余实参，共产生五条诊断。 |
| `caseFunc/caseOpenAuto` 26–40 | [open_full_pack_first](open_full_pack_first.thlua) | 31→5 ×2、35→9 ×2、38→12 ×2 | 先完整转发再前置固定值。后续先传两个整数再传一个字符串。保留内部、外层和使用者的六条诊断。 |
| `caseFunc/caseOpenAuto` 42–53 | [open_prefixed_pack_first](open_prefixed_pack_first.thlua) | 46→5、49→9、51→11 ×2 | 交换上一例两次转发的先后顺序。两个整数触发多参错误，一个整数通过。 |
| `caseFunc/caseOpenAuto` 55–90 | [open_argument_offsets](open_argument_offsets.thlua) | 63→9 ×2、75→19 ×2、88→30 ×2 | 分别跳过零、一、两个固定参数，验证前两组只需再传一项，最后一组需要四项。 |
| `caseFunc/caseOpenAuto` 92–106 | [open_constructor_arguments](open_constructor_arguments.thlua) | 104→11 | 类构造器通过第二个 open 调用转发。先用错类型的第二项，再用两个整数。 |

## 返回值、表和类型关系

| 原文件及行段 | 新场景 | 诊断行映射 | 覆盖和改动 |
| --- | --- | --- | --- |
| `caseReturn/castReturn` 2–17 | [return_record_cast](return_record_cast.thlua) | 9→5 | 返回缺少计数字段的表应报错。完整表另加一次成员读取。 |
| `caseReturn/castReturn` 19–61 | [return_tagged_callback](return_tagged_callback.thlua) | 34→11、39→16、41→18 | 保留正确标签但回调返回错误、缺标签且回调不能定型、两种标签分别匹配各自返回签名。 |
| `caseReturn/returnCheck` 2–21 | [return_tuple_shape](return_tuple_shape.thlua) | 4→3、7→6、13→13、19→19 | 固定返回值缺一项或多一项。可变返回值覆盖仅首项、错误包、正确包与错误首项加正确包。 |
| `caseReturn/returnCheck` 23–33 | [return_alternatives](return_alternatives.thlua) | 25→3、31→9 | 两个返回分支都不接收整数。无提示返回 nil 与显式声明整数的函数形成对照。 |
| `caseReturn/returnCheck2` 2–15 | [return_correlated_tuple](return_correlated_tuple.thlua) | 无 | 把 `False` 或结构加布尔值拆开再转发。新增对转发结果的条件判断，检查第二项和首项的关联。 |
| `caseTable/caseAutoCast` 2–19、31–51 | [table_shape](table_shape.thlua) | 11→3、46→8 | 完整表与缺字段对照，内层整数字段与错误字符串对照。把中间的空列表情形独立测试。 |
| `caseTable/caseAutoCast` 21–28 | [empty_list_context](empty_list_context.thlua) | 无 | 两个函数分支分别要求整数列表和字符串列表，保留单次传入空表的零诊断预期。 |
| `caseTable/caseFnCast` 2–39 | [function_field_context](function_field_context.thlua) | 无 | 覆盖直接函数提示、结构、联合及再次构造相同结构。旧名 `wrong` 实际是正例。增加一次成员调用。 |
| `caseTable/caseFnCast` 41–81 | [nested_function_fields](nested_function_fields.thlua) | 77→24 | 前向引用子结构，保留两层函数字段。新增对子结构方法的调用，并在另一作用域保留缺形参负例。 |
| `caseTable/caseResurciveGetSet` 2–25 | [recursive_metatables](recursive_metatables.thlua) | 2→1、24→13 | 同时设置自指的 `__index`、`__newindex` 后读取。类代理先读合法字段，再访问原缺失键 `rewr`。 |
| `caseTable/caseTypeAfterCast` 3–18 | [assigned_optional_record](assigned_optional_record.thlua) | 无 | 可空联合先置 nil 后写空表，再按反序联合读取。新增字段类型检查，允许 nil。 |
| `caseType/fnInclude` 2–34 | [function_variance](function_variance.thlua) | 25→10、28→12、32→14 | 零参数与可空单参数函数双向赋值。成员函数分别双向验证返回协变和参数逆变。强制转换只用于造出源类型。 |
| `caseType/interfaceInclude` 2–40 | [method_receiver](method_receiver.thlua) | 31→12、36→15 | 接口需标签与方法。对照自引用接收者、缺标签、错误接收者三种结构，保留结构转换再赋给接口的两步。 |
| `caseType/objInter` 2–20 | [indexed_property_intersection](indexed_property_intersection.thlua) | 20→9 | 显式 `ExtendInterface` 合并具名字段和字符串索引，读取结果分别赋给正确和错误字面量。 |
| `caseType/unionRecursive` 2–4 | [unguarded_union](unguarded_union.thlua) | 3→3 | 联合无保护地引用自身。新增独立的普通联合作对照。 |
| `codeUnreachable` 4–13 | [literal_fallthrough](literal_fallthrough.thlua) | 6→3、9→6、12→10 | 保留两个提前返回和分支后的三个提示，分别打印 `Literal(1)`、`Literal(2)`、`Literal(2)`。 |

## 诊断与语义的边界

- `class_receiver` 中的构造器位置从第 4 行第 38 列移至第 3 行第 42 列，`ClassTable` 信息中的位置同步更新。
- `recursive_metatables` 的递归链错误由片段匹配改为整条匹配，包含嵌入模块的文件名和行号。调整 `OpenTable.thlua` 时需核对这条消息。
- `open_full_pack_first` 和 `open_prefixed_pack_first` 确认当前转发次序会改变推导结果。`literal_fallthrough` 确认分支后的提示仍会执行。将来若改成与顺序无关的推导或更严格的可达性分析，应单独审查这些行为及关联诊断。
