-- Observe real checker tasks. Read the registry and event lists, never edit them.
local H = require "goal.support"
local Exception = require "thlua.Exception"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local function relation(m, x, y)
	local _, key = m:makeDuPair(x, y)
	return m._pairToRelation[key]
end

local function published(m, x, y)
	return m:attachPairRelation(x, y, false) or "none"
end

local function cycleError(err)
	assert(Exception.is(err) and err.msg == "recursive build type", tostring(err))
	return err.msg
end

local function dead(task)
	return coroutine.status(task:getSelfCo()) == "dead"
end

-- Only an actually finished call can count as an answer. Follow indirect
-- dependencies too: a live task can itself be waiting on a dead producer.
local function outcome(request, producer)
	local task = request.task
	if not request.started then return "not-started" end
	if request.result then
		if not dead(task) or task:getWaitEvent() then return "unfinished" end
		return request.result
	end
	local seen, depth = {}, 0
	while not dead(task) do
		if seen[task] then return "loop" end
		seen[task] = true
		local event = task:getWaitEvent()
		if not event or event:isWaken() or not event:getTask() then return "unfinished" end
		depth = depth + 1
		task = event:getTask()
	end
	if depth == 0 then return "unanswered" end
	return (task == producer and "dead@" or "other@") .. depth
end

local function run(request, query)
	assert(not request.started)
	request.started = true
	local ok, value = pcall(query)
	if ok then
		assert(type(value) == "boolean")
		request.result = value and "yes" or "no"
	else
		cycleError(value)
		request.result = "cycle"
		return value
	end
end

local function spawn(schedule, node, query)
	local request = {task = schedule:newHintTask(node)}
	request.task:runAsync(function() run(request, query) end)
	return request
end

local function listed(event, task)
	local count = 0
	for _, other in ipairs(event._waitTaskList or {}) do
		if task == other then count = count + 1 end
	end
	return count
end

-- A failed checkRecursive may leave a registration in the other direction.
local function links(events, requests)
	local extra, missing = 0, 0
	for _, event in ipairs(events) do
		for _, task in ipairs(event._waitTaskList or {}) do
			if dead(task) or task:getWaitEvent() ~= event then extra = extra + 1 end
		end
	end
	for _, request in ipairs(requests) do
		local event = request.task:getWaitEvent()
		if event and listed(event, request.task) ~= 1 then missing = missing + 1 end
	end
	return {extra = extra, missing = missing}
end

local function makePair(m, node, order)
	local d = m:AsyncTypeCom(node)
	local function make(t) return m:buildInterface(node, {value = t}) end
	local a, b
	if order == "ab" then
		a = make(d)
		b = make(m.type.Integer)
	else
		b = make(m.type.Integer)
		a = make(d)
	end
	return a, b, d
end

local function experiment(sample)
	local m, node, schedule, d, a, b, c, owner, peer, ab
	local facts = {}
	local fail = sample.path == "cycle"
	local ok, err = pcall(H.withTypes, function(manager, root)
		m, node, schedule = manager, root, manager:getScheduleManager()
		a, b, d = makePair(m, node, sample.order)
		c = m:buildInterface(node, {value = m.type.Number})
		a:getValueDict()
		b:getValueDict()
		c:getValueDict()
		assert(c:includeAll(b))
		facts.before = published(m, b, c)
		assert(not relation(m, a, b))

		-- Hint tasks currently run last-in first-out. Queue the successful
		-- producer first so it runs after the two waiters and the relation.
		if not fail then
			d:setTypeAsync(node, function() return m.type.Number end)
			schedule:newHintTask(node):runAsync(function()
				local event = ab._task:getWaitEvent()
				facts.dependency = event and event:getTask() == d._task
					and listed(event, ab._task) == 1 or false
			end)
		end
		H.rejects("unresolved dependency", function() m:intersectReady(a, b) end)
		ab = assert(relation(m, a, b))
		local event = ab._buildEvent
		facts.guard = {restored = not schedule:isWaitingForbidden(),
			registered = not event:isWaken(), waiters = #event._waitTaskList}
		schedule:newHintTask(node):runAsync(function()
			local function waiting(task)
				return task:getWaitEvent() == event and listed(event, task) == 1 and not dead(task)
			end
			facts.enter = {owner = waiting(owner.task), peer = waiting(peer.task),
				count = #event._waitTaskList, published = published(m, a, b),
				set = d._listBuildEvent:isWaken(), final = d._resultBuildEvent:isWaken()}
		end)
		peer = spawn(schedule, node, function() return b:intersectSome(a) end)
		local function query() return a:includeAll(b) end
		if fail then
			owner = {task = d._task}
			d:setTypeAsync(node, function()
				local reason = run(owner, query)
				if reason then error(reason) end
				return m.type.Number
			end)
		else
			owner = spawn(schedule, node, query)
		end
	end)
	facts.error = ok and "none" or cycleError(err)
	-- The failure leaves the scheduler before other runnable tasks have
	-- necessarily completed. Drain it before sampling a terminal state.
	local function drain()
		-- Propagation to D can itself reject D. Only this exact dependency
		-- failure is allowed, never discard a probe or scheduler exception.
		for _ = 1, 8 do
			local clear, failure = pcall(schedule.lateSchedule, schedule)
			if clear then return end
			assert(fail)
			cycleError(failure)
		end
		error("recovery scheduler did not drain")
	end
	drain()
	local requests = {owner, peer}
	local function retry(query)
		local r = spawn(schedule, node, query)
		requests[#requests + 1] = r
		drain()
		return r
	end
	local trials = {}
	for _, direction in ipairs(sample.retries) do
		local x, y = a, b
		if direction:sub(1, 2) == "ba" then x, y = b, a end
		if direction:sub(4) == "include" then
			trials[direction] = retry(function() return x:includeAll(y) end)
		else
			trials[direction] = retry(function() return x:intersectSome(y) end)
		end
	end
	local shared = retry(function() return a:includeAll(c) end)
	local stable = retry(function() return c:includeAll(b) end)
	local separate = retry(function()
		return b:includeAll(m:buildInterface(node, {value = m.type.Integer}))
	end)
	local function terminal(request) return outcome(request, ab._task) end
	facts.initial = {owner = terminal(owner), peer = terminal(peer)}
	facts.retries = {}
	for key, r in pairs(trials) do facts.retries[key] = terminal(r) end
	facts.shared = {result = terminal(shared), published = published(m, a, c)}
	facts.independent = {stable = terminal(stable), beforePair = published(m, b, c),
		freshPair = terminal(separate)}
	facts.final = {ab = published(m, a, b), ba = published(m, b, a),
		set = d._listBuildEvent:isWaken(), final = d._resultBuildEvent:isWaken(),
		number = m:tryResolveType(d) == m.type.Number}
	local ac = relation(m, a, c)
	local events = {ab._buildEvent, d._listBuildEvent, d._resultBuildEvent}
	requests[#requests + 1] = {task = ab._task}
	if ac then
		events[#events + 1] = ac._buildEvent
		requests[#requests + 1] = {task = ac._task}
	end
	facts.links = links(events, requests)
	facts.links.staleSet = dead(ab._task) and listed(d._listBuildEvent, ab._task) > 0
		and ab._task:getWaitEvent() ~= d._listBuildEvent
	if fail then
		-- A clean reconstruction, deliberately outside the old manager.
		-- Do not mutate D or treat this result as evidence about its waiters.
		H.withTypes(function(fresh, root)
			local left, right, nextD = makePair(fresh, root, sample.order)
			facts.independent.newManager = fresh ~= m and not relation(fresh, left, right)
			nextD:setTypeAsync(root, function() return fresh.type.Number end)
			facts.independent.rebuilt = left:includeAll(right) and published(fresh, left, right) or "none"
		end)
	end
	return facts
end

local function cancel()
	local runtime = require("thlua.TestCase").new(""):getRuntime()
	local scheduler = runtime:getScheduleManager()
	local facts = {callbacks = 0}
	runtime:promiseMain("[test]"):next(function()
		facts.callbacks = facts.callbacks + 1
		facts.result = "completed"
	end, function(reason)
		facts.callbacks = facts.callbacks + 1
		facts.result = tostring(reason.reason)
	end):forget()
	facts.pending = not scheduler:isMainFinish()
	scheduler:cancelSchedule()
	require("luv").run()
	facts.closed = scheduler:isMainFinish()
	H.withTypes(function(m, node)
		local a = m:buildInterface(node, {value = m.type.Number})
		local b = m:buildInterface(node, {value = m.type.Integer})
		facts.fresh = m ~= runtime:getTypeManager() and not relation(m, a, b)
		facts.answer = a:includeAll(b) and published(m, a, b) or "none"
	end)
	return facts
end

local result = {}
for _, sample in ipairs(input.samples) do
	result[sample.id] = sample.path == "cancel" and cancel() or experiment(sample)
end
print(json.encode(result))
