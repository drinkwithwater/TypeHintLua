local boot = require "thlua.boot"
local json = require "thlua.server.json"

boot.runCheck("bad.thlua")

-- Each call must finish before returning, without a host tick between calls.
local update = boot.makePlayGround()
local function check(content)
	return json.decode(update("demo.thlua", json.encode({content = content, position = false})))
end
local bad = check('local value:Integer = "wrong"\nprint(value)\n')
assert(not bad.syntaxErr and #bad.diaList == 1)
local diagnostic = bad.diaList[1]
assert(diagnostic.severity == 1 and diagnostic.msg == "type not match ")
assert(diagnostic.node.path == "demo.thlua" and diagnostic.node.l == 1 and diagnostic.node.c == 7)
if package.preload["thlua.utils.Future"] then
	-- A pending external operation cannot outlive a synchronous playground update.
	local ok, err = pcall(check, [[(@do
		local pending = lua.require("thlua.utils.Future").new()
		local ready, reason = lua.pcall(pending.wait, pending)
		lua.package.loaded.playgroundCleanup = lua.tostring(reason)
		if not ready then lua.error(reason) end
	end)]])
	assert(not ok and tostring(err):find("playground check did not finish synchronously", 1, true))
	assert(package.loaded.playgroundCleanup == "interrupt by cancelSchedule()")
end
local good = check("local value:Integer = 42\nprint(value)\n")
assert(not good.syntaxErr and #good.diaList == 0 and load(good.luaContent))
local broken = check("local =\n")
assert(broken.syntaxErr and #broken.diaList == 1)
print("playground ok")
