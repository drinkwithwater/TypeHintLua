local uv = require "luv"
local Future = require "thlua.utils.Future"
local Managed = require "thlua.schedule.ManagedCoroutine"
local Case = require "thlua.TestCase"
local AutoFunction = require "thlua.type.func.AutoFunction"

local function rejectsYield(fn, ...)
	local ok, reason = pcall(fn, ...)
	assert(not ok and tostring(reason):find("unresolved dependency", 1, true), tostring(reason))
end

local function guardedWaits()
	local port = Future.new()
	local ready = Future.new(function() return false end)
	local worker = Future.new(function()
		local current = assert(Managed.current())
		local marker = {}
		local ok, reason = pcall(Managed.withoutYield, function()
			assert(Managed.withoutYield(function() return ready:wait() end) == false)
			assert(Managed.isYieldForbidden())
			rejectsYield(current.suspend, current, true)
			rejectsYield(current.suspend, current, false)
			rejectsYield(port.wait, port)
			assert(not next(port._waiters) and not current._detach)
			error(marker, 0)
		end)
		assert(not ok and reason == marker and not Managed.isYieldForbidden())
		return port:wait()
	end)
	assert(worker:isPending() and not Managed.isYieldForbidden())
	port:resolve(17)
	uv.run()
	assert(worker:wait() == 17 and not next(port._waiters))
end

local function withChecker(body)
	local runtime = Case.new(""):getRuntime()
	local check = runtime:startCheck("[test]")
	uv.run()
	assert(check:isResolved() and not runtime:isReadyFail())
	local schedule = runtime:getScheduleManager()
	local node = runtime:getRootNode()
	local function run(fn) schedule:newHintTask(node):runAsync(fn) end
	run(function() body(runtime:getTypeManager(), node, schedule, run) end)
	schedule:lateSchedule()
	return schedule
end

local function guardedEvent()
	local ran = false
	withChecker(function(_, _, schedule)
		local task, event = schedule:getTask(), schedule:makeWildEvent()
		local port = Future.new()
		schedule:withoutWaiting(function()
			assert(Managed.isYieldForbidden())
			rejectsYield(event.wait, event)
			rejectsYield(port.wait, port)
			assert(not task:getWaitEvent() and #event._waitTaskList == 0)
			assert(schedule._external == 0 and not next(port._waiters))
			event:wakeup()
			event:wait()
		end)
		ran = not schedule:isWaitingForbidden()
	end)
	assert(ran)
end

-- A nested call suspends after normalization. Readers of both the source
-- and a forwarded handle can inspect members but must await the final check.
local function delayedValidation(fail)
	local gate, source, via, integer
	local marker, members, answers = {}, 0, 0
	local function read(t)
		local set = t:getSetAwait()
		assert(set:getNum() == 1 and set:findAtom(integer) == integer)
		members = members + 1
		local ok, value = pcall(t.getTypeAwait, t)
		assert(ok ~= fail and value == (fail and marker or integer))
		answers = answers + 1
	end
	local schedule = withChecker(function(m, node, s, run)
		gate, integer = s:makeWildEvent(), m.type.Integer
		local function validate(candidate)
			local current = assert(Managed.current())
			gate:wait()
			assert(current == Managed.current() and candidate == integer)
			if fail then error(marker, 0) end
			return candidate
		end
		source = m:deferType(node, function(out)
			local set = m:HashableTypeSet()
			set:putAtom(integer)
			return validate(out:mergeMembersAwait(set))
		end)
		via = m:deferType(node, function() return source end)
		run(function() read(source) end)
		run(function() read(via) end)
	end)
	assert(members == 2 and answers == 0 and not source:getResultType() and not via:getResultType())
	gate:wakeup()
	local ok, reason = pcall(schedule.lateSchedule, schedule)
	assert(ok ~= fail and (ok or reason == marker))
	assert(answers == 2)
	read(source)
	read(via)
end

local function objectDescription(fail)
	local gate, marker, answers = nil, {}, 0
	local schedule = withChecker(function(m, node, s, run)
		gate = s:makeWildEvent()
		local len = m:deferType(node, function()
			gate:wait()
			if fail then error(marker, 0) end
			return m.type.Integer
		end)
		local object = m:buildInterface(node, {x=m.type.Integer}, {__len=len})
		local key = object:getKeyTypes()
		assert(key:getTypeAwait() == m:Literal("x"))
		for _, method in ipairs({"getValueDict", "getMetaEventCom"}) do
			run(function()
				local ok, value = pcall(object[method], object)
				if fail then assert(not ok and value == marker)
				elseif method == "getValueDict" then assert(ok and value[m:Literal("x")] == m.type.Integer)
				else assert(ok and value:getLenType() == m.type.Integer) end
				answers = answers + 1
			end)
		end
	end)
	assert(answers == 0)
	gate:wakeup()
	local ok, reason = pcall(schedule.lateSchedule, schedule)
	assert(ok ~= fail and (ok or reason == marker))
	assert(answers == 2)
end

local function seal()
	local fn, resumed, calls = nil, false, 0
	local schedule = withChecker(function(m, node)
		fn = AutoFunction.new(m, node, false)
		fn:setBuilder(function()
			local current = assert(Managed.current())
			local p, r = m:TypeTuple(node, {}), m:VoidRetTuples(node)
			calls = calls + 1
			fn:beginBodyAwait(p, r)
			assert(Managed.current() == current)
			resumed = true
			return p, r
		end)
		fn:startPreBuild()
	end)
	local header = fn:getFnAwait()
	assert(header and calls == 1 and not resumed)
	fn:startLateBuild()
	schedule:lateSchedule()
	fn:sealAwait()
	assert(resumed and calls == 1 and header == fn:getFnAwait())
end

-- An incomplete header makes the first reader request the body itself.
local function inferredSignature()
	local fn, signature, bodies = nil, nil, 0
	withChecker(function(m, node, schedule)
		fn = AutoFunction.new(m, node, false)
		fn:setBuilder(function()
			local params = m:TypeTuple(node, {})
			fn:beginBodyAwait(params, false)
			bodies = bodies + 1
			return params, m:VoidRetTuples(node)
		end)
		schedule:newSealTask(fn:getBuildStack()):runAsync(function()
			signature = fn:getFnAwait()
		end)
	end)
	assert(bodies == 1 and signature and fn:getFnAwait() == signature)
	fn:sealAwait()
end

if not Managed.withoutYield then
	print("no withoutYield")
	return
end
guardedWaits()
guardedEvent()
delayedValidation(false)
delayedValidation(true)
objectDescription(false)
objectDescription(true)
seal()
inferredSignature()
print("stackful")
