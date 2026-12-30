-- Shared by the isolated runner and manual probes using the embedded checker.
local TestCase = require "thlua.TestCase"
local HintTask = require "thlua.schedule.HintTask"
local uv = require "luv"
local H = {}

-- Both bootstrap compilers run these probes in isolated directories.
function H.startCheck(runtime, onFinish, onFail)
	if runtime.startCheck then
		runtime:startCheck("[test]"):callback(onFinish, onFail)
	else
		runtime:promiseMain("[test]"):next(onFinish, onFail):forget()
	end
end

function H.runCheck(runtime)
	local ready, failure
	H.startCheck(runtime, function()
		ready = true
	end, function(reason)
		failure = tostring(reason)
	end)
	uv.run()
	assert(ready, failure or "checker did not finish initialization")
end

local function assertHealthy(runtime)
	for file, diagnostics in pairs(runtime:getAllDiagnostic()) do
		for _, diagnostic in ipairs(diagnostics) do
			error(file .. ": " .. tostring(diagnostic.msg))
		end
	end
	assert(not runtime:isReadyFail(), "checker failed to initialize")
end

function H.withTypes(body)
	local runtime = TestCase.new(""):getRuntime()
	H.runCheck(runtime)
	assertHealthy(runtime)

	local schedule = runtime:getScheduleManager()
	local root = runtime:getRootNode()
	local task = schedule:newHintTask(root)
	local complete, failure
	task:runAsync(function()
		complete, failure = xpcall(function()
			assert(HintTask.is(task) and schedule:getTask() == task)
			body(runtime:getTypeManager(), root, runtime)
		end, debug.traceback)
	end)
	-- The main handle has closed. Drain all tasks spawned by the probe.
	schedule:lateSchedule()
	assert(complete, failure or "probe did not finish its dependencies")
	assertHealthy(runtime)
end

function H.probe(id, body)
	H.withTypes(body)
	print("PASS " .. id)
end

function H.rejects(fragment, operation)
	local ok, reason = pcall(operation)
	assert(not ok, "accepted operation expected to fail with " .. fragment)
	assert(tostring(reason):find(fragment, 1, true), tostring(reason))
end

function H.count(values)
	local n = 0
	for _ in pairs(values) do n = n + 1 end
	return n
end

function H.equivalent(a, b)
	return a:includeAll(b) and b:includeAll(a)
end

function H.builder(manager, ...)
	local out = manager:HashableTypeSet()
	for i = 1, select("#", ...) do out:putAtom((select(i, ...))) end
	return out
end

function H.set(manager, ...)
	return manager:unifyTypeSet(H.builder(manager, ...))
end

-- Check enumeration, lookup, cardinality and compatibility snapshots independently.
function H.members(set, ...)
	local expected = {}
	for _, atom in ipairs({...}) do
		assert(set:findAtom(atom) == atom, "missing " .. tostring(atom))
		expected[atom] = true
	end
	local count = H.count(expected)
	assert(set:getNum() == count and H.count(set:getDict()) == count)
	for atom in set:atoms() do
		assert(expected[atom], "unexpected or duplicate atom " .. tostring(atom))
		expected[atom] = nil
	end
	assert(next(expected) == nil, "incomplete iteration")
end

return H
