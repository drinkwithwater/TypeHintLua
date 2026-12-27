-- Exercise the actual notification handlers and queue. Interleave the edit at
-- a known scheduler boundary so reproducing the bug never depends on typing speed.
local uv = require "luv"
local json = require "thlua.server.json"
local platform = require "thlua.platform"
local path = require "path"
local server = require("thlua.server.LangServer").new(arg[1])
local uri = platform.path2uri(path.abs("doc.thlua"))
local events = json.array({})
local function edit(version, text)
	server._methodHandler["textDocument/didChange"].call({
		textDocument = {uri = uri, version = version},
		contentChanges = {{text = text}},
	})
end

local nextEdit = uv.new_async(function()
	assert(server._provider._busyRuntime, "second check already finished")
	edit(3, "local =\n")
end)
function server:_write(packet)
	local params = packet.params
	if packet.method == "textDocument/publishDiagnostics" and params.uri == uri then
		events[#events + 1] = {version = params.version, diagnostics = params.diagnostics}
	elseif packet.method == "window/logMessage" then
		if params.message:find("CHECKING-SECOND", 1, true) then
			events[#events + 1] = "checking second"
			nextEdit:send()
		elseif params.message:find("rerun finish", 1, true) then
			events[#events + 1] = params.message:match("rerun finish %d+$")
		end
	end
end

server._methodHandler.initialize.call({rootPath = path.cwd(), capabilities = {}})
server._methodHandler["textDocument/didOpen"].call({textDocument = {
	uri = uri, languageId = "thlua", version = 1,
	text = "local a:Integer = 1\nprint(a)\n",
}})
uv.run()
edit(2, [[local a:Integer = "bad"
print(a)
(@lua.print("CHECKING-SECOND"))
local function id(x:Integer):Ret(Integer) return x end
print(id(1))
]])
uv.run()
nextEdit:close()
edit(4, "local a:Integer = 2\nprint(a)\n")
uv.run()
io.write(json.encode(events))
