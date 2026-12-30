local boot = require "thlua.code.ParseEnv"

-- start check from a main file
function boot.runCheck(vMainFileName, vUseProfile)
	boot.patch()
	local runtime = require("thlua.runtime.CodeRuntime").new()
	local started = os.clock()
	local done, failure
	runtime:startCheck(vMainFileName, vUseProfile):callback(function()
		done = true
	end, function(reason)
		failure = reason
	end)
	require("luv").run()
	assert(done, failure or "type checker did not finish")
	local prefixes = {"[ERROR]", "[WARN]", "[INFO]", "[HINT]"}
	for _, list in pairs(runtime:getAllDiagnostic()) do
		for _, diagnostic in ipairs(list) do
			local prefix = prefixes[diagnostic.severity] or "[???]"
			print(prefix.."\t"..tostring(diagnostic.node), diagnostic.msg)
		end
	end
	print(os.clock() - started)
end

function boot.makePlayGround()
	local PlayGround = require "thlua.server.PlayGround"
	local playground = PlayGround.new()
	return function(a, b)
		return playground:update(a, b)
	end
end

return boot
