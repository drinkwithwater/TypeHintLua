local H = require "goal.support"
local AutoHolder = require "thlua.space.AutoHolder"

local function delayedUnion(m, node, schedule)
	local T = m.type
	local events = {}
	local delayed = m:AsyncTypeCom(node)
	delayed:setTypeAsync(node, function()
		events[#events + 1] = "resolved"
		return T.Integer
	end)
	assert(not delayed:getResultType() and m:tryResolveType(delayed) == false)
	assert(m:tryResolveType(T.Integer) == T.Integer)
	H.rejects("requires an initialized", function() m:unionReady(delayed, T.String) end)
	assert(not schedule:isWaitingForbidden())

	local outsider = coroutine.create(function()
		H.rejects("requires a registered checker task", function()
			m:checkedUnion(delayed, T.String)
		end)
	end)
	assert(coroutine.resume(outsider))
	assert(coroutine.status(outsider) == "dead")
	assert(m:tryResolveType(delayed) == false)

	events[#events + 1] = "before"
	local result = m:resolveUnion(delayed, T.String)
	events[#events + 1] = "after"
	assert(table.concat(events, ",") == "before,resolved,after")
	assert(m:tryResolveType(delayed) == T.Integer)
	assert(result:includeAll(T.Integer) and result:includeAll(T.String))
	assert(H.equivalent(result, m:unionReady(T.String, T.Integer)))
	assert(m:intersectReady(T.Integer, T.String):isEmpty())
end

local function deduceHolder(m, node, root)
	local holder = AutoHolder.new(m:getSpaceManager(), node)
	assert(m:tryResolveType(holder) == false)
	holder:assignDeduceTypeAsync(root:newAssignContext(node), node, function()
		return m.type.String
	end)
	assert(m:tryResolveType(holder) == false)
	assert(m:resolveType(holder) == m.type.String)
	assert(m:tryResolveType(holder) == m.type.String)
end

local function stagedUnion(m, node)
	local a = m:buildInterface(node, {x = m.type.Integer})
	local b = m:buildInterface(node, {y = m.type.String})
	local union = m:buildUnion(node, a, b)
	assert(union.id > 0 and m:tryResolveType(union) == false)
	assert(m:tryResolveType(a) == a and m:tryResolveType(b) == b)
	assert(m:attachPairRelation(a, b, false) == nil)

	-- In the current scheduler, merging this pair needs a relation task.
	-- The waiting reader can observe the member set before normalization.
	local members = union:getSetAwait()
	H.members(members, a, b)
	assert(m:tryResolveType(union) == false, "set publication exposed a premature union")
	assert(m:attachPairRelation(a, b, false) == nil)

	local ready = m:resolveType(union)
	assert(m:tryResolveType(union) == ready)
	H.members(ready:getTypeSet(), a, b)
	assert(m:attachPairRelation(a, b, false) == "&")
end

local function nestedGuards(m, node, schedule)
	local a = m:buildInterface(node, {x = m.type.Integer})
	local b = m:buildInterface(node, {y = m.type.String})
	H.rejects("outer guard sentinel", function()
		schedule:withoutWaiting(function()
			H.rejects("unresolved dependency", function() m:intersectReady(a, b) end)
			assert(schedule:isWaitingForbidden(), "inner failure cleared outer guard")
			assert(m:attachPairRelation(a, b, false) == nil)
			error("outer guard sentinel")
		end)
	end)
	assert(not schedule:isWaitingForbidden(), "outer failure leaked wait guard")
	assert(m:attachPairRelation(a, b, false) == nil)
	assert(m:resolveIntersect(a, b):getKind() == "overlap")
	assert(m:intersectReady(a, b):getKind() == "overlap")
	assert(m:attachPairRelation(a, b, false) == "&")
end

H.probe("G10", function(m, node)
	local schedule = m:getScheduleManager()
	local root = m:getStackManager():getRootStack()
	delayedUnion(m, node, schedule)
	deduceHolder(m, node, root)
	stagedUnion(m, node)
	nestedGuards(m, node, schedule)

	local function pendingRelation()
		local a = m:buildInterface(node, {x = m.type.Integer})
		local b = m:buildInterface(node, {y = m.type.String})
		H.rejects("unresolved dependency", function() m:intersectReady(a, b) end)
		assert(not schedule:isWaitingForbidden(), "wait guard leaked")
		return a, b
	end
	local a, b = pendingRelation()
	assert(m:resolveIntersect(a, b):getKind() == "overlap")
	assert(m:intersectReady(a, b):getKind() == "overlap")

	-- Scheduling a relation in a SealTask normally yields to a HintTask.
	-- An operation marked ready must fail before yielding, even in this context.
	local done = schedule:makeWildEvent()
	local ok, reason
	schedule:newSealTask(root):runAsync(function()
		ok, reason = pcall(pendingRelation)
		done:wakeup()
	end)
	done:wait()
	assert(ok, reason)
end)
