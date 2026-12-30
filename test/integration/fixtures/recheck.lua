-- Interleave real edits at known boundaries, independently of stdin timing.
local uv = require "luv"
local json = require "thlua.server.json"
local platform = require "thlua.platform"
local path = require "path"
local server = require("thlua.server.LangServer").new(arg[1])
local provider = server._provider
local handlers = server._methodHandler
local uri = platform.path2uri(path.abs("doc.thlua"))
local source = [[local focus:Integer = 42
print(focus)
local value:Struct{x=Integer,y=String} = {x=42,y="ok"}
print(value.x)
]]
local function edit(version, extra)
	handlers["textDocument/didChange"].call({
		textDocument = {uri = uri, version = version},
		contentChanges = {{text = source .. extra}},
	})
	return assert(provider._busyRuntime)
end

local versions, finishes, errors = {}, {}, {}
local immediatelyClosed
local replace = uv.new_async(function()
	local second = assert(provider._busyRuntime):getScheduleManager()
	assert(not second:isMainFinish())
	local third = edit(3, 'local x:Integer = "bad"\n')
	local fourth = edit(4, "print(4)\n")
	immediatelyClosed = second:isMainFinish() and third:getScheduleManager():isMainFinish()
	assert(provider._busyRuntime == fourth)
	-- The last good analysis remains available while the new job is pending.
	local params = {textDocument = {uri = uri}, position = {line = 1, character = 8}}
	assert(handlers["textDocument/hover"].call(params).contents.value == "Integer")
	params.position = {line = 3, character = 12}
	local fields = handlers["textDocument/completion"].call(params)
	local seen = {}
	for _, field in ipairs(fields) do seen[field.label] = true end
	assert(#fields == 2 and seen.x and seen.y)
end)

function server:_write(packet)
	local p = packet.params
	if packet.method == "textDocument/publishDiagnostics" and p.uri == uri then
		versions[#versions + 1] = p.version
		assert(#p.diagnostics == 0, "interrupted analysis published errors")
	elseif packet.method == "window/logMessage" then
		if p.type == 1 then errors[#errors + 1] = p.message end
		if p.message:find("CHECKING-TWO", 1, true) then replace:send() end
		local finish = p.message:match("rerun finish (%d+)$")
		if finish then finishes[#finishes + 1] = tonumber(finish) end
	end
end

handlers.initialize.call({rootPath = path.cwd(), capabilities = {}})
handlers["textDocument/didOpen"].call({textDocument = {
	uri = uri, languageId = "thlua", version = 1, text = source,
}})
uv.run()
local first = assert(provider._readyRuntime)
edit(2, [[local x:Integer = "bad"
(@lua.print("CHECKING-TWO"))
local function id(n:Integer):Ret(Integer) return n end
print(id(1))
]])
uv.run()
replace:close()
assert(not provider._busyRuntime and provider._readyRuntime ~= first)

-- A new edit can arrive between the final checker tick and delivery of its
-- Future. The queued completion must leave the new check alone.
local makeStage = server.makeStageApi
local fifth
function server:makeStageApi()
	local stage = makeStage(self)
	local createAsync = stage.createAsync
	stage.createAsync = function(tick)
		return createAsync(function()
			tick()
			if fifth and fifth:getScheduleManager():isMainFinish() then
				fifth = nil
				edit(6, "print(6)\n")
			end
		end)
	end
	return stage
end
fifth = edit(5, "print(5)\n")
uv.run()
assert(not fifth and not provider._busyRuntime)
assert(provider._finishRuntime == provider._readyRuntime and #errors == 0, table.concat(errors))
io.write(json.encode({versions=versions, finishes=finishes, closed=immediatelyClosed}))
