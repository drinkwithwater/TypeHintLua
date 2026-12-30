-- INST-16. Observe a shared dependency before and after publication or failure.
local H = require "goal.support"
local Case = require "thlua.TestCase"
local Exception = require "thlua.Exception"
local json = require "thlua.server.json"
local uv = require "luv"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local errors = {throw="shared template failure", invalid="to type failed", mutual="recursive build type"}
local function dead(task)
	return coroutine.status(task:getSelfCo()) == "dead"
end

local function listed(event, task)
	local count = 0
	for _, owner in ipairs(event._waitTaskList or {}) do
		if owner == task then count = count + 1 end
	end
	return count
end

local function waiting(task, event)
	return not dead(task) and task:getWaitEvent() == event and listed(event, task) == 1
end

local function label(m, t)
	for _, name in ipairs({"Integer", "String", "Number", "False", "Never"}) do
		if rawequal(t, m.type[name]) then return name end
	end
	return "other"
end

-- Count both orphaned event entries and missing reverse links. Each distinct
-- component is inspected once, including wrappers created inside the callback.
local function links(ctx)
	local extra, missing, pending = 0, 0, 0
	local function taskSide(task)
		local event = task:getWaitEvent()
		if event then
			pending = pending + 1
			if dead(task) or listed(event, task) ~= 1 then missing = missing + 1 end
		end
	end
	for value in pairs(ctx.types) do
		taskSide(value._task)
		for _, event in ipairs({value._listBuildEvent, value._resultBuildEvent}) do
			for _, task in ipairs(event._waitTaskList or {}) do
				if dead(task) or task:getWaitEvent() ~= event then extra = extra + 1 end
			end
		end
	end
	for _, request in pairs(ctx.requests) do taskSide(request.task) end
	return {extra=extra, missing=missing}, pending
end

local function publication(ctx, value)
	local result = ctx.m:tryResolveType(value)
	return {members=value._listBuildEvent:isWaken(), final=value._resultBuildEvent:isWaken(),
		result=result and label(ctx.m, result) or "none"}
end

local function terminal(request)
	local task = request.task
	assert(request.started, "request never ran")
	if request.count > 0 then
		if not dead(task) or task:getWaitEvent() then return "unfinished" end
		return assert(request.answer)
	end
	local seen, n = {}, 0
	while not dead(task) do
		if seen[task] then return "loop" end
		seen[task] = true
		local event = task:getWaitEvent()
		if not event then return "pending" end
		assert(not event:isWaken() and event:getTask())
		task = event:getTask()
		n = n + 1
	end
	return n == 0 and "unanswered" or "dead@"..n
end

local function answers(ctx, ...)
	local row = {}
	for _, key in ipairs({...}) do
		local request = assert(ctx.requests[key])
		row[key] = {answer=terminal(request), count=request.count}
	end
	return row
end

local function capture(ctx, failure)
	if ctx.sample.path == "cancel" then
		assert(require("thlua.schedule.Cancelled").is(failure), tostring(failure))
		return "cancelled"
	end
	assert(Exception.is(failure) and failure.msg == errors[ctx.sample.path], tostring(failure))
	return failure.msg
end

local function enqueue(ctx, key, value)
	assert(not ctx.requests[key])
	local r = {task=ctx.schedule:newHintTask(ctx.node), value=value, count=0}
	ctx.requests[key] = r
	r.task:runAsync(function()
		assert(not r.started)
		r.started = true
		local ok, result = pcall(value.checkAtomUnion, value)
		r.answer = ok and label(ctx.m, result) or capture(ctx, result)
		r.count = r.count + 1
	end)
end

local function apply(ctx, template, arg)
	local v = template:cacheCall(ctx.node, ctx.m:getSpaceManager():spacePack(ctx.node, arg))
	ctx.types[v] = true
	return v
end

local function create(sample, runtime)
	local m, node = runtime:getTypeManager(), runtime:getRootNode()
	local ctx = {sample=sample, m=m, node=node, schedule=runtime:getScheduleManager(),
		types={}, requests={}, calls=0, sequence=""}
	ctx.gate = m:AsyncTypeCom(node)
	ctx.types[ctx.gate] = true
	local source = m:buildTemplate(node, function(t)
		ctx.gate:checkAtomUnion()
		if sample.path == "throw" then error(errors.throw, 0) end
		if sample.path == "invalid" then return {} end
		return t
	end)
	ctx.source = apply(ctx, source, m.type.Integer)
	ctx.fn = m:buildTemplate(node, function(t)
		ctx.calls = ctx.calls + 1
		assert(ctx.calls <= 16, "recursive call budget exceeded")
		if t == m.type.Number or t == m.type.False then return t end
		if t == m.type.True then return apply(ctx, ctx.fn, m.type.Integer) end
		assert(t == m.type.Integer or t == m.type.String)
		ctx.sequence = ctx.sequence .. (t == m.type.Integer and "a" or "b")
		ctx.source:checkAtomUnion()
		if sample.path == "mutual" then
			return apply(ctx, ctx.fn, t == m.type.Integer and m.type.String or m.type.Integer)
		end
		return t
	end)
	local keys = {a=m.type.Integer, b=m.type.String}
	for id in sample.order:gmatch(".") do enqueue(ctx, id, apply(ctx, ctx.fn, keys[id])) end
	return ctx
end

local function confirm(ctx)
	assert(waiting(ctx.source._task, ctx.gate._resultBuildEvent), "source did not reach gate")
	for _, id in ipairs({"a", "b"}) do
		local r = assert(ctx.requests[id])
		assert(waiting(r.task, r.value._resultBuildEvent) and waiting(r.value._task,
			ctx.source._resultBuildEvent), "both keys must wait on the same result before release")
		assert(not ctx.m:tryResolveType(r.value) and not r.value._listBuildEvent:isWaken())
	end
	assert(ctx.sequence == "ab" or ctx.sequence == "ba")
	ctx.first = ctx.sequence
end

local function snapshot(ctx)
	local pub = {source=publication(ctx, ctx.source)}
	for _, id in ipairs({"a", "b"}) do pub[id] = publication(ctx, ctx.requests[id].value) end
	return pub
end

local function late(sample)
	local ctx
	local ok, why = pcall(H.withTypes, function(m, node, runtime)
		-- Keep one known-good key published before releasing the shared gate.
		local gate = m:AsyncTypeCom(node)
		gate:setTypeAsync(node, function()
			confirm(ctx)
			assert(terminal(ctx.requests.stable) == "Number")
			return m.type.Integer
		end)
		ctx = create(sample, runtime)
		ctx.gate:setTypeAsync(node, function() return gate end)
		enqueue(ctx, "stable", apply(ctx, ctx.fn, m.type.Number))
		ctx.types[gate] = true
	end)
	local facts = {production=ok and "published" or capture(ctx, why)}
	local function drain()
		for _ = 1, 12 do
			local done, failure = pcall(ctx.schedule.lateSchedule, ctx.schedule)
			if done then return end
			capture(ctx, failure)
		end
		error("scheduler failed to drain")
	end
	drain()
	assert(ctx.first, "missing initial barrier")
	local early = answers(ctx, "a", "b")
	facts.before = snapshot(ctx)
	local m = ctx.m
	local function retry(key, make)
		ctx.schedule:newHintTask(ctx.node):runAsync(function() enqueue(ctx, key, make()) end)
		drain()
	end
	retry("original", function() return ctx.requests.a.value end)
	retry("a2", function() return apply(ctx, ctx.fn, m.type.Integer) end)
	retry("b2", function() return apply(ctx, ctx.fn, m.type.String) end)
	retry("late", function() return apply(ctx, ctx.fn, m.type.True) end)
	retry("prior", function() return apply(ctx, ctx.fn, m.type.Number) end)
	retry("fresh", function() return apply(ctx, ctx.fn, m.type.False) end)
	facts.initial = answers(ctx, "a", "b")
	facts.retry = answers(ctx, "original", "a2", "b2", "late")
	facts.independent = answers(ctx, "stable", "prior", "fresh")
	facts.after = snapshot(ctx)
	for _, key in ipairs({"a2", "b2", "late"}) do
		facts.after[key] = publication(ctx, ctx.requests[key].value)
	end
	local link, pending = links(ctx)
	facts.links = link
	return {facts=facts, trace={first=ctx.first, callbacks=ctx.calls, pending=pending,
		early=early, initial=facts.initial, retry=facts.retry}}
end

-- Use the actual asynchronous main schedule. No writes to the checker queues.
-- The host drains all handles at once. Interleave a second handle between ticks.
local function main(sample)
	local runtime = Case.new(""):getRuntime()
	local schedule = runtime:getScheduleManager()
	local callback, ticks, released, ctx = nil, 0, false, nil
	local exit
	local facts = {notifications=0}
	local function finish(result)
		facts.notifications = facts.notifications + 1
		exit = result
		facts.exit = result
		-- Inspect the readers and both ends of their waits before another tick.
		facts.finishedBeforeNotification = released and dead(ctx.requests.a.task)
			and dead(ctx.requests.b.task) and ctx.requests.a.count == 1 and ctx.requests.b.count == 1
		if facts.finishedBeforeNotification then
			local link, pending = links(ctx)
			facts.finishedBeforeNotification = pending == 0 and link.extra == 0 and link.missing == 0
		end
	end
	H.startCheck(runtime, function() finish("resolved") end, function(reason)
		local msg = tostring(reason.reason)
		finish(msg == "interrupt by cancelSchedule()" and msg or "rejected")
	end)
	callback = uv.new_async(function()
		ticks = ticks + 1
		assert(ticks <= 16 and not schedule:isMainFinish(), "missing live scheduler window")
		if not runtime:getTypeManager().type then callback:send(); return end
		if not ctx then
			schedule:newHintTask(runtime:getRootNode()):runAsync(function() ctx = create(sample, runtime) end)
			callback:send()
		else
			confirm(ctx)
			released = true
			if sample.path == "cancel" then schedule:cancelSchedule()
			else ctx.gate:setTypeAsync(ctx.node, function() return ctx.m.type.Integer end) end
			callback:close()
		end
	end)
	callback:send()
	uv.run()
	assert(released and schedule:isMainFinish() and schedule._tickAsync:is_closing())
	local diagnostics = json.array({})
	for file, list in pairs(runtime:getAllDiagnostic()) do
		for _, d in ipairs(list) do
			diagnostics[#diagnostics+1] = {file=file, line=d.node.l, column=d.node.c,
				message=d.msg, severity=d.severity}
		end
	end
	facts.diagnostics = diagnostics
	facts.publication = snapshot(ctx)
	local link, pending = links(ctx)
	facts.initial = answers(ctx, "a", "b")
	facts.links = {extra=link.extra, missing=link.missing, pending=pending}
	H.withTypes(function(m, node)
		local other = m:buildTemplate(node, function(t) return t end)
		local v = other:cacheCall(node, m:getSpaceManager():spacePack(node, m.type.Integer))
		facts.fresh = m ~= ctx.m and label(m, v:checkAtomUnion()) or "other"
	end)
	return {facts=facts, trace={first=ctx.first, callbacks=ctx.calls, pending=pending,
		ticks=ticks, exit=exit, requests=facts.initial, links=link}}
end

local output = {}
for _, sample in ipairs(input.samples) do
	output[sample.id] = sample.mode == "late" and late(sample) or main(sample)
end
print(json.encode(output))
