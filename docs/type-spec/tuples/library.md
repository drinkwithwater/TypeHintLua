# 标准库返回元组影响盘点

最值得优先复核的是 [`file:seek`](../../../thlua/global/io.thlua#L27)。当前声明要求两项，首项始终是整数。本机成功只得到一个整数，失败得到三项且首项为 nil。即使调用者只取一项，现有声明也可能让检查器把失败当作成功。

本页是审查记录。静态声明来自 [CodeRuntime 加载的内置包](../../../thlua/runtime/CodeRuntime.thlua#L165)。运行观察使用提交 `0d763f4e` 的 Windows debug 和 release 可执行文件，宿主为[内嵌 Lua 5.4](../../../Cargo.toml#L12)。两个构建在下面各例中的数量和类型一致。`check` 的诊断与 `run` 的结果分开记录。本轮未修改声明，这些手工探针不计入自动套件通过数。

## 文件操作与错误分支

| 声明和输入 | 运行时完整结果 | 对声明的影响 |
| --- | --- | --- |
| [`io.open`](../../../thlua/global/io.thlua#L56) 以 `"rb"` 打开存在或缺失的普通文件 | 成功 `(File)`，失败 `(nil, String, Integer)` | `Ret(File):Ret(Nil, String)` 保留了分支，但失败分支少一个错误码 |
| [`file:seek`](../../../thlua/global/io.thlua#L27) 在已打开的二进制文件上执行 `"set", 0` 和 `"set", -1` | 成功 `(0)`，失败 `(nil, String, Integer)` | `Ret(Integer, OrNil(String))` 要求第二项存在，两条路径都不匹配 |
| [`file:read`](../../../thlua/global/io.thlua#L24) 对内容 `7 a\nlast\n` 从头传入 `"n","l","l","l","l"`，随后再读 `"l"` | 第一次 `(7, " a", "last", nil)`，第二次 `(nil)` | 单项 `Ret(OrNil(String))` 未覆盖数字和多格式读取。提前结束时观察到一个尾 nil |
| [`io.lines`](../../../thlua/global/io.thlua#L47) 不传路径、传入文件路径 | 前者 `(迭代器)`，后者 `(迭代器, nil, nil, File)`。有路径的迭代器先两次各给一行，再给 `()` | 外层固定四项遗漏短分支。内层 `Ret(OrNil(String))` 也遗漏零项结束 |
| [`file:write`](../../../thlua/global/io.thlua#L33)、[`file:flush` 和 `file:close`](../../../thlua/global/io.thlua#L15) 的成功路径 | 写临时文件得到 `(File)`，刷新及关闭分别得到 `(true)` | 写成功符合声明。另两项没有显式 `Ret`，迁移前需核对调用者是否依赖返回值 |

在本机，前两项的直接候选声明分别为 `Ret(File):Ret(Nil, String, Integer)` 和 `Ret(Integer):Ret(Nil, String, Integer)`。若其他受支持宿主确实存在两项失败，再列一条 `Ret(Nil, String)`。写成 `Ret(Nil, String, OrNil(Integer))` 仍要求第三项存在。错误消息、错误码、负偏移能否产生同类失败受平台及文件种类影响。本次未验证管道、权限失败、写失败或 `io.popen`。

### 实际调用点和静态检查

- [CodeRuntime 的文件加载](../../../thlua/runtime/CodeRuntime.thlua#L67)、[FileState:syncFile](../../../thlua/server/FileState.thlua#L98) 和 [ParseEnv 的模块搜索器](../../../thlua/code/ParseEnv.lua#L1005) 都用两个变量接收 `io.open`。成功时第二个变量补 nil，失败时第三项被截去。它们仍可取得错误消息。前两处分别位于 `function.nocheck` 和普通方法中，第三处是普通 Lua，检查范围不同。
- 对 `local f, msg = io.open("missing.txt","rb")`，在 `if not f then` 中把 `msg` 赋给 `String`，检查无诊断。改用三个变量接收并在同一条件下把第三项赋给 `Integer`，得到一条错误 `type not match`。
- `thlua/`、`lib/`、`examples/` 和 `test/cases/` 中未找到实际的 `:seek(` 调用。独立小程序先执行 `local f = assert(io.open("sample.txt","rb"))`，接着写 `const pos:Integer = f:seek("set",-1)`，检查无诊断。改为在 `Ret(Integer)` 函数中直接 `return f:seek("set",0)`，得到一条错误 `return match failed`。后一个检查面对声明中的全部可能结果，单次运行成功不保证每次都能返回整数。

迁移时应分别测试 [直接转发、接收和重组](04-contexts.md)。例如 `return io.open(path,"rb")` 保留一项或三项，`local f,msg = io.open(path,"rb")` 后 `return f,msg` 在两条路径上都产生两项。

## 其他高影响入口

| 声明 | 本机实测 | 后续核查 |
| --- | --- | --- |
| [`coroutine.resume`](../../../thlua/global/coroutine.thlua#L14) | 协程先 `yield(nil,"x")` 再 `return 1,nil`，两次恢复得到 `(true,nil,"x")` 和 `(true,1,nil)`。另一个协程 `error({})` 得到 `(false,表)` | `Ret(True):Ret(False,String)` 遗漏成功尾部并限制了错误对象。[调度器](../../../thlua/schedule/ScheduleManager.thlua#L114) 仅取前两项 |
| [`utf8.len`、`utf8.offset`](../../../thlua/global/utf8.thlua#L16) 及 [`utf8.codes`](../../../thlua/global/utf8.thlua#L10) | `len("abc")` 得 `(3)`，`len("\255")` 得 `(nil,1)`，`offset("a",3)` 得 `(nil)`。`codes("x")` 的迭代器结束时给 `()` | 两项失败、单 nil、迭代结束零项需要分别表达 |
| [`string.find`](../../../thlua/global/string.thlua#L19)、[`string.match`](../../../thlua/global/string.thlua#L49) | 搜索 `"abc"` 中的 `"()(%a)"`，分别得 `(1,1,1,"a")` 和 `(1,"a")`。未匹配均为 `(nil)` | 位置捕获能产生整数，`String*` 不足。`match` 还缺失败分支。[URI 解析](../../../thlua/platform.thlua#L72) 一次取三个捕获 |
| [`table.pack`、`table.unpack`](../../../thlua/global/table.thlua#L27) | `table.unpack(table.pack(1,nil,"x",nil),1,4)` 得 `(1,nil,"x",nil)` | `unpack` 的开放声明仍有 TODO。需保留显式终点和尾 nil，[元组截取](../../../thlua/tuple/TypeTuple.thlua#L32) 也使用了该调用 |
| [`package.searchpath`](../../../thlua/global/package.thlua#L5)、[`load`](../../../thlua/global/basic.thlua#L20) | 用 `"?.txt"` 搜索现有和缺失文件，分别得 `(String)` 和 `(nil,String)`。加载有效和语法错误的代码分别得 `(函数)` 和 `(nil,String)` | 已有多 `Ret` 与本次观察一致，可作对照。不能将文件打开失败的第三项套用到所有错误返回 |

## 复现实验

在空临时目录准备内容为 `7 a\nlast\n` 的 `sample.txt`，两处 `\n` 均为单个换行字节，确保 `missing.txt` 不存在。将下列代码保存为 `observe.lua`，在该目录分别运行两个构建的 `thlua run observe.lua`。保持调用在实参列表末尾，避免提前调整结果数量。

```lua
local function observe(name, ...)
	local tags = {}
	for i = 1, select("#", ...) do
		local v = select(i, ...)
		tags[i] = io.type(v) or math.type(v) or type(v)
	end
	print(name, select("#", ...), table.concat(tags, ","))
	return ...
end

local f = assert(observe("open", io.open("sample.txt", "rb")))
observe("missing", io.open("missing.txt", "rb"))
observe("seek", f:seek("set", 0))
observe("negative", f:seek("set", -1))
assert(f:seek("set", 0))
observe("multi", f:read("n", "l", "l", "l", "l"))
observe("eof", f:read("l"))
f:close()
```

其余条目沿用这个计数方法。迁移前优先为每个 API 固定可移植的输入、显式捕获正常返回与抛错的区别，再为平台相关路径单独登记适用条件。
