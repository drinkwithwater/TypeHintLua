-- Three isolated executions. An exception in a relation task must not
-- strand new queries on the completion event of a dead coroutine.
local H = require "goal.support"
local Exception = require "thlua.Exception"
local Context = require "thlua.type.QueryContext"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local function list(m, node, value)
	local ref = m:AsyncTypeCom(node)
	local t = m:buildInterface(node, {value = value, next = m:buildOrNil(node, ref)})
	ref:setTypeAsync(node, function() return t end)
	return t
end

local function status(m, a, b)
	local _, key = m:makeDuPair(a, b)
	local relation = m:attachPairRelation(a, b, false)
	if relation then return relation end
	-- A read-only look at the internal registry distinguishes the two nil cases.
	return m._pairToRelation[key] and "pending" or "absent"
end

local steps = {}
function steps.path()
	local facts = {}
	H.withTypes(function(m, node)
		local a, b = list(m, node, m.type.Integer), list(m, node, m.type.String)
		local context = Context.new(m)
		local function no() return false end
		local function unexpected() error("active pair recomputed") end
		facts.root = context:include(a, b, function()
			facts.back = context:include(a, b, unexpected)
			facts.reverse = context:include(b, a, no)
			facts.separate = context:overlap(b, a, no)
			facts.active = status(m, a, b)
			-- A satisfied back edge cannot erase an incompatible sibling.
			return m.type.Integer:includeAll(m.type.String)
		end)
		facts.sibling = context:include(a, b, no)
		local sentinel = {}
		local ok, err = pcall(function()
			context:overlap(a, b, function()
				facts.symmetric = context:overlap(b, a, unexpected)
				context:include(a, b, function() error(sentinel) end)
			end)
		end)
		assert(not ok and err == sentinel)
		facts.afterInclude = context:include(a, b, no)
		facts.afterOverlap = context:overlap(b, a, no)
		facts.afterCache = status(m, a, b)
		facts.final = a:includeAll(b)
		facts.relation = status(m, a, b)
	end)
	return facts
end

function steps.publication()
	local facts = {}
	H.withTypes(function(m, node)
		local a, b = list(m, node, m.type.Number), list(m, node, m.type.Integer)
		local schedule = m:getScheduleManager()
		facts.before = status(m, a, b)
		H.rejects("unresolved dependency", function() m:intersectReady(a, b) end)
		facts.pending = status(m, a, b)
		facts.guard = schedule:isWaitingForbidden()
		facts.wait = m:resolveIntersect(a, b):getKind()
		facts.published = status(m, a, b)
		facts.reverse = status(m, b, a)
		facts.ready = m:intersectReady(a, b):getKind()
	end)
	return facts
end

-- Inspect the original waiter after the error, retries after the queue drains.
local function orphan(task)
	local event = task:getWaitEvent()
	if not event or event:isWaken() then return false end
	local producer = event:getTask()
	return producer and coroutine.status(producer:getSelfCo()) == "dead" or false
end

function steps.failure()
	local m, root, schedule, a, b, owner, delayed
	local facts = {}
	local ok, err = pcall(H.withTypes, function(manager, node)
		m, root, schedule = manager, node, manager:getScheduleManager()
		delayed = m:AsyncTypeCom(node)
		a = m:buildInterface(node, {value = delayed})
		b = m:buildInterface(node, {value = m.type.Integer})
		a:getValueDict()
		b:getValueDict()
		facts.before = status(m, a, b)
		delayed:setTypeAsync(node, function()
			owner = schedule:getTask()
			a:includeAll(b)
			return m.type.Integer
		end)
	end)
	assert(not ok and Exception.is(err) and err.msg == "recursive build type", tostring(err))
	facts.error = err.msg
	facts.afterFailure = status(m, a, b)
	facts.firstOrphan = orphan(owner)
	facts.unpublished = m:attachPairRelation(a, b, false) == nil
	facts.delayedReady = m:tryResolveType(delayed) ~= false
	local function retry(name, query)
		local task = schedule:newHintTask(root)
		local finished = false
		task:runAsync(function()
			local success, reason = pcall(query)
			if not success then
				assert(Exception.is(reason) and reason.msg == facts.error, tostring(reason))
				finished = true
			else
				error("unresolved cyclic input returned a relation")
			end
		end)
		schedule:lateSchedule()
		facts[name .. "Finished"] = finished and coroutine.status(task:getSelfCo()) == "dead"
		return orphan(task)
	end
	facts.directOrphan = retry("direct", function() return a:includeAll(b) end)
	facts.reverseOrphan = retry("reverse", function() return b:intersectSome(a) end)
	-- Same manager, unrelated pair. This alone cannot prove rollback.
	schedule:newHintTask(root):runAsync(function()
		local c = m:buildInterface(root, {value = m.type.Integer})
		facts.unrelated = b:includeAll(c)
		facts.published = status(m, b, c)
	end)
	schedule:lateSchedule()
	facts.finalUnpublished = m:attachPairRelation(b, a, false) == nil
	return facts
end

local result = {}
for _, name in ipairs(input.steps) do result[name] = steps[name]() end
print(json.encode(result))
