-- Observe one disposable process. Do not install hooks in the checker.
local json = require "thlua.server.json"
local uv = require "luv"
local Runtime = require "thlua.runtime.CodeRuntime"
local rt = Runtime.new()
local result = {}
local notifications, failure = 0
local function complete()
	notifications = notifications + 1
end
local function failed(err)
	complete()
	failure = tostring(err)
end
-- The embedded checker belongs to the selected compiler, regardless of
-- which source snapshot it is about to analyse.
if rt.startCheck then
	rt:startCheck("throot.thlua"):callback(complete, failed)
else
	rt:promiseMain("throot.thlua"):next(complete, failed):forget()
end
uv.run()
assert(not failure, failure)
assert(notifications == 1, "missing or repeated self-check notification")
assert(not rt:isReadyFail(), "self-check did not initialize")
result.files = json.array({})
for path, state in pairs(rt._loadedDict) do
	assert(state.codeEnv and state.openFn and state.stack and state.term, "incomplete module: " .. path)
	result.files[#result.files+1] = path
end
result.modules = json.array({})
for name in pairs(package.loaded) do
	if name:match("^thlua%.") then
		result.modules[#result.modules+1] = name
	end
end
table.sort(result.files)
table.sort(result.modules)
print(json.encode(result))
