-- SPACE-18. Real checker tasks and the Rust host queue, with no queue mutation.
local H = require "goal.support"
local Case = require "thlua.TestCase"
local Exception = require "thlua.Exception"
local Node = require "thlua.code.Node"
local uv = require "luv"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local function dead(task)
	return coroutine.status(task:getSelfCo()) == "dead" and not task:getWaitEvent()
end

local function start(facts, beforeFinish)
	local rt = Case.new(""):getRuntime()
	facts.notifications, facts.exit = 0, "unfinished"
	local function finish(result)
		facts.notifications = facts.notifications + 1
		facts.exit = result
		beforeFinish()
	end
	H.startCheck(rt, function() finish("resolved") end, function(err) finish(tostring(err.reason)) end)
	return rt, rt:getScheduleManager()
end

-- A SealTask can yield *inside* wakeup after the first of two readers was
-- scheduled. The old event list is now local to the suspended producer.
local function seal(cancel)
	local facts = {order="", cleanups=0, retried=false, coldRan=false}
	local producer, a, b, cold
	local rt, schedule = start(facts, function()
		facts.doneAtExit = dead(a) and dead(b) and dead(producer) and dead(cold)
	end)
	local stack = rt:getStackManager():getRootStack()
	local function task() return schedule:newSealTask(stack) end
	producer, a, b, cold = task(), task(), task(), task()
	local event, blocked = producer:makeEvent(), schedule:makeWildEvent()
	local function run(name, fn)
		local ok, reason = pcall(fn)
		if ok then
			facts.order = facts.order .. name
			return
		end
		local Cancelled = require "thlua.schedule.Cancelled"
		assert(Cancelled.is(reason), tostring(reason))
		facts.cleanups = facts.cleanups + 1
		if name == "a" then
			local success, err = pcall(blocked.wait, blocked)
			facts.retried = not success and Cancelled.is(err)
		end
		-- Consume cancellation. The scheduler must still finish as cancelled.
	end
	cold:runAsync(function() facts.coldRan = true end)
	producer:runAsync(function()
		assert(a:getWaitEvent() == event and b:getWaitEvent() == event)
		if cancel then
			local control
			control = uv.new_async(function()
				assert(event:isWaken() and facts.order == "", "missed the yield inside wakeup")
				schedule:cancelSchedule()
				schedule:cancelSchedule()
				control:close()
			end)
			control:send()
		end
		run("p", function() event:wakeup() end)
	end)
	b:runAsync(function() run("b", function() event:wait() end) end)
	a:runAsync(function() run("a", function() event:wait() end) end)
	uv.run()
	facts.published = event:isWaken()
	facts.clear = not next(blocked._waitTaskList or {}) and not next(event._waitTaskList or {})
		and not a:getWaitEvent() and not b:getWaitEvent()
	facts.clean = not next(rt:getAllDiagnostic())
	return facts
end

-- A failure is delivered before the main notification. Neither catching the
-- exception nor propagating it again should run unrelated queued work.
local function abort()
	local facts = {unrelated=false, caught=false}
	local first, second
	local rt, schedule = start(facts, function()
		facts.doneAtExit = dead(first) and dead(second)
	end)
	local node = rt:getRootNode()
	local function task() return schedule:newHintTask(node) end
	local producer = task()
	local event = producer:makeEvent()
	first, second = task(), task()
	task():runAsync(function() facts.unrelated = true end)
	producer:runAsync(function()
		assert(first:getWaitEvent() == event and second:getWaitEvent() == event)
		error(node:toExc("shared failure"))
	end)
	first:runAsync(function()
		local ok, err = pcall(event.wait, event)
		facts.caught = not ok and Exception.is(err) and err.msg == "shared failure"
	end)
	second:runAsync(function() event:wait() end)
	uv.run()
	local messages = rt:getAllDiagnostic()
	local d = messages["[test]"] or {}
	facts.oneDiagnostic = H.count(messages) == 1 and #d == 1 and d[1].node == node
		and d[1].severity == 1 and d[1].msg == "shared failure"
	return facts
end

-- Identical independent errors must each keep all their diagnostic locations.
local function diagnostics()
	local rt = Case.new(""):getRuntime()
	H.runCheck(rt)
	local schedule, stack = rt:getScheduleManager(), rt:getStackManager():getRootStack()
	local node, other = rt:getRootNode(), Node.newRootNode("[other]")
	local function fail(exc)
		local producer = schedule:newSealTask(stack)
		local event = producer:makeEvent()
		producer:runAsync(function() error(exc, 0) end)
		local reader = schedule:newSealTask(stack)
		reader:runAsync(function() event:wait() end)
		schedule:lateSchedule()
		return dead(reader)
	end
	local finished = 0
	for _ = 1, 2 do
		if fail(Exception.new("same", node, other)) then finished = finished + 1 end
		if fail("plain") then finished = finished + 1 end
	end
	local facts = {finished=finished, primary=0, secondary=0, plain=0}
	for _, list in pairs(rt:getAllDiagnostic()) do
		for _, d in ipairs(list) do
			assert(d.severity == 1 and (d.node == node or d.node == other), d.msg)
			assert(d.msg == "same" or d.msg == "plain" and d.node == node, d.msg)
			local key = d.msg == "plain" and "plain" or d.node == other and "secondary" or "primary"
			facts[key] = facts[key] + 1
		end
	end
	return facts
end

-- A lookup creates an ownerless event. The later writer must also fail it.
local function easyMap()
	local rt = Case.new(""):getRuntime()
	H.runCheck(rt)
	local schedule, node = rt:getScheduleManager(), rt:getRootNode()
	local map, t = rt:getSpaceManager():buildEasyMap(node), rt:getTypeManager().type
	local marker = "easymap's value must be type or template when set"
	local facts = {early="waiting", late="waiting", independent="waiting"}
	local function read(key, name)
		local value = map:getValue(node, key)
		local reader = schedule:newHintTask(node)
		reader:runAsync(function()
			local ok, answer = pcall(value.checkAtomUnion, value)
			if ok then
				facts[name] = answer == t.Number and "Number" or "unexpected"
			else
				assert(Exception.is(answer) and answer.msg == marker, tostring(answer))
				facts[name] = "failed"
			end
		end)
		return reader, value
	end
	local function drain()
		for _ = 1, 4 do
			local ok, err = pcall(schedule.lateSchedule, schedule)
			if ok then return end
			assert(Exception.is(err) and err.msg == marker, tostring(err))
		end
		error("EasyMap failure queue did not drain")
	end
	local early, value = read(t.Integer, "early")
	schedule:lateSchedule()
	assert(early:getWaitEvent() == value._resultBuildEvent and value._task:getWaitEvent())
	map:setValue(node, t.Integer, {})
	drain()
	local late = read(t.Integer, "late")
	drain()
	map:setValue(node, t.String, t.Number)
	local independent = read(t.String, "independent")
	drain()
	facts.finished = dead(early) and dead(late) and dead(independent)
	return facts
end

local probes = {cancel=function() return seal(true) end, publish=function() return seal(false) end,
	abort=abort, diagnostics=diagnostics, easyMap=easyMap}
local out = {}
for _, sample in ipairs(input.samples) do out[sample.id] = assert(probes[sample.id])() end
print(json.encode(out))
