-- Observe one disposable process. Do not install hooks in the checker.
local json = require "thlua.server.json"
local uv = require "luv"
local Runtime = require "thlua.runtime.CodeRuntime"
local rt = Runtime.new()
local result = {}
local done, failure
rt:promiseMain("throot.thlua"):next(function()
	done = true
end, function(err)
	failure = tostring(err)
end):forget()
uv.run()
assert(done, failure or "unfinished self-check")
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
