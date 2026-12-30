if not package.preload["thlua.utils.Future"] then
	print("unsupported")
	return
end

local uv = require "luv"
local Future = require "thlua.utils.Future"
local ManagedCoroutine = require "thlua.schedule.ManagedCoroutine"
local TypeTask = require "thlua.schedule.TypeTask"
local Cancelled = require "thlua.schedule.Cancelled"
local function fail(err) error(err, 0) end
local gate = Future.new()
assert(Future.is(gate) and not Future.is({}) and gate:isPending())
assert(not pcall(gate.wait, gate))
local outsider = coroutine.create(function()
	assert(not pcall(gate.pwait, gate))
end)
assert(coroutine.resume(outsider) and coroutine.status(outsider) == "dead")
assert(not next(gate._waiters))

local ready = Future.new(function() return false end)
assert(ready:isResolved() and ready:wait() == false)
local badYield = Future.new(function() coroutine.yield() end)
assert(badYield:isRejected())
local errors, savedPrint = {}, print
print = function(label, err) errors[#errors + 1] = {label, err} end
local afterFailure = false
ready:callback(function() error("isolated", 0) end)
ready:callback(function() afterFailure = true end)
uv.run()
print = savedPrint
assert(afterFailure and #errors == 1 and errors[1][2] == "isolated")

local outer, inner = Future.new(), Future.new()
local nested = 0
inner:callback(function() nested = nested + 1 end)
outer:callback(function()
	inner:resolve(true)
	uv.run()
	assert(nested == 0)
end)
outer:resolve(true)
uv.run()
assert(nested == 1)

local order, reads = {}, 0
local function read()
	local current = assert(ManagedCoroutine.current())
	assert(gate:wait() == false)
	assert(ManagedCoroutine.current() == current)
	reads = reads + 1
	return nil
end
local a, b = Future.new(read), Future.new(read)
assert(a:isPending() and b:isPending() and not ManagedCoroutine.current())
local function observe(value)
	order[#order+1] = value
end
gate:callback(function(v) observe("early-" .. tostring(v)) end, fail)
assert(gate:resolve(false))
assert(not gate:resolve(true) and not gate:reject("late") and not gate:cancel())
gate:callback(function(v) observe("late-" .. tostring(v)) end, fail)
assert(#order == 0 and reads == 0)
uv.run()
assert(table.concat(order, ",") == "early-false,late-false" and reads == 2)
assert(a:isResolved() and a:wait() == nil and b:isResolved())
assert(not next(gate._waiters))

local token, port = {}, Future.new()
local writer = Future.new(function() return port:wait() end)
local caught = Future.new(function()
	local ok, reason = pcall(writer.wait, writer)
	assert(not ok and rawequal(reason, token))
	return 42
end)
assert(port:reject(token))
uv.run()
local ok, reason = writer:pwait()
assert(writer:isRejected() and not ok and rawequal(reason, token))
assert(caught:wait() == 42 and not ManagedCoroutine.current())

local parked, other, cleaned = Future.new(), Future.new(), 0
local worker = Future.new(function()
	local success, cancellation = pcall(parked.pwait, parked)
	assert(not success and Cancelled.is(cancellation))
	local again, same = pcall(other.wait, other)
	assert(not again and cancellation == same)
	local started, why = pcall(Future.new, function() error("cannot start during cleanup") end)
	assert(not started and why == cancellation)
	cleaned = cleaned + 1
	return "ignored"
end)
assert(not worker:resolve(42) and not worker:reject("not the producer"))
local reader = Future.new(function()
	local success, cause = worker:pwait()
	return not success and Cancelled.is(cause)
end)
assert(worker:cancel() and not worker:cancel())
assert(not next(parked._waiters) and not next(other._waiters))
parked:resolve(1)
uv.run()
assert(cleaned == 1 and worker:isCancelled() and reader:wait())

-- Once the producer has posted a wakeup, cancellation must supersede it.
local pending = Future.new()
local racing = Future.new(function()
	local answered, cancellation = pcall(pending.wait, pending)
	assert(not answered and Cancelled.is(cancellation))
	cleaned = cleaned + 1
end)
pending:resolve(2)
assert(racing:cancel())
Future.flush()
uv.run()
assert(racing:isCancelled() and cleaned == 2)

-- Checker tasks keep their own scheduler while awaiting ordinary Futures.
local Case = require "thlua.TestCase"
local function checkExternal(cancel)
	local rt = Case.new(""):getRuntime()
	local schedule = rt:getScheduleManager()
	local check = rt:startCheck("[test]")
	local port = Future.new()
	local ran, finished, cancelled = 0, false, nil
	local function readPort(throws)
		local task = schedule:newHintTask(rt:getRootNode())
		assert(TypeTask.is(task))
		task:runAsync(function()
			local current = assert(ManagedCoroutine.current())
			assert(not TypeTask.is(current) and current:getThread() == task:getSelfCo())
			local selfWait, err = pcall(check.wait, check)
			assert(not selfWait and tostring(err):find("own check", 1, true))
			local allowed = pcall(schedule.withoutWaiting, schedule, function() port:wait() end)
			assert(not allowed and not port._waiters[current])
			local ok, value = pcall(port.wait, port)
			assert(schedule:getTask() == task and ManagedCoroutine.current() == current)
			if cancel then
				assert(not ok and Cancelled.is(value))
				assert(not cancelled or cancelled == value)
				cancelled = value
			else
				assert(ok and value == 17)
			end
			ran = ran + 1
			if cancel and throws then error("cleanup", 0) end
		end)
	end
	readPort(true)
	readPort(false)
	check:callback(function() finished = "done" end, function(e)
		if Cancelled.is(e) then finished = "cancelled" end
	end)
	uv.run()
	assert(check:isPending() and schedule._external == 2 and not finished)
	if cancel then
		local logged = {}
		print = function(label, err) logged[#logged + 1] = {label, err} end
		assert(check:cancel() and not check:cancel() and ran == 2)
		print = savedPrint
		assert(#logged == 1 and logged[1][2] == "cleanup")
		local ok, cause = check:pwait()
		assert(not ok and cause == cancelled)
	end
	assert(port:resolve(17))
	if not cancel then assert(ran == 0) end
	uv.run()
	assert(not next(port._waiters) and schedule._external == 0 and ran == 2)
	assert(finished == (cancel and "cancelled" or "done"))
	assert(not next(rt:getAllDiagnostic()))
end
checkExternal(false)
checkExternal(true)

-- Diagnostic ownership belongs to each check, even for a shared producer.
local function checkSharedFailure(shared)
	local function start()
		local rt = Case.new(""):getRuntime()
		local check = rt:startCheck("[test]")
		local schedule = rt:getScheduleManager()
		local stack = rt:getStackManager():getRootStack()
		local entered = 0
		for _ = 1, 2 do
			local task = schedule:newSealTask(stack)
			assert(TypeTask.is(task))
			task:runAsync(function()
				entered = entered + 1
				shared:wait()
			end)
		end
		return function()
			local diagnostics = rt:getAllDiagnostic()["[test]"]
			assert(check:isResolved() and entered == 2)
			assert(diagnostics and #diagnostics == 1 and diagnostics[1].msg == "shared")
		end
	end
	local first, second = start(), start()
	uv.run()
	first()
	second()
end
checkSharedFailure(Future.new(function() error("shared", 0) end))
local rejected = Future.new()
rejected:reject("shared")
checkSharedFailure(rejected)

local selfCancel = Case.new(""):getRuntime()
local pendingCheck = selfCancel:startCheck("[test]")
local stopped
selfCancel:getScheduleManager():newHintTask(selfCancel:getRootNode()):runAsync(function()
	local ok, cancel = pcall(pendingCheck.cancel, pendingCheck)
	assert(not ok and Cancelled.is(cancel))
	local started, reason = pcall(Future.new, function() end)
	stopped = not started and cancel == reason
end)
uv.run()
assert(stopped and pendingCheck:isCancelled() and not next(selfCancel:getAllDiagnostic()))

-- Each phase has its own terminal outcome. A later failure only reaches
-- waiters of the still unpublished phase, including late readers.
local runtime = Case.new(""):getRuntime()
local schedule = runtime:getScheduleManager()
local check = runtime:startCheck("[test]")
uv.run()
assert(check:isResolved())
local function stages(afterPublish)
	local function task() return schedule:newHintTask(runtime:getRootNode()) end
	local producer, why = task(), {}
	local members, result = producer:makeEvent(), producer:makeEvent()
	local seen = 0
	local function readResult()
		members:wait()
		local ok, err = pcall(result.wait, result)
		assert(ok == afterPublish and (ok or err == why))
		seen = seen + 1
	end
	producer:runAsync(function()
		members:wakeup()
		if afterPublish then result:wakeup() end
		error(why, 0)
	end)
	task():runAsync(function()
		local ok, err = pcall(result.wait, result)
		assert(ok == afterPublish and (ok or err == why))
		members:wait()
		seen = seen + 1
	end)
	local ok, err = pcall(schedule.lateSchedule, schedule)
	assert(not ok and err == why)
	task():runAsync(readResult)
	schedule:lateSchedule()
	assert(seen == 2 and members:isWaken() and result:isWaken() == afterPublish)
end
stages(false)
stages(true)
print("future")
