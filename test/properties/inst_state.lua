-- INST-08/09. Only the schedule and checker publish types and wake events.
local H = require "goal.support"
local Exception = require "thlua.Exception"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local function pack(m, node, ...)
	return m:getSpaceManager():spacePack(node, ...)
end

local function call(t, m, node, ...)
	return t:cacheCall(node, pack(m, node, ...))
end

local function label(m, value)
	for _, key in ipairs({"Integer", "String", "Number", "Never"}) do
		if rawequal(value, m.type[key]) then return key end
	end
	return "other"
end

local function fields(m, record)
	local result = {}
	for key, v in pairs(record:getValueDict()) do
		result[key:getLiteral()] = label(m, v:checkAtomUnion())
	end
	return result
end

local function named(m, node, name, value)
	local ref = m:getSpaceManager():NameReference(node, name)
	ref:setAssignAsync(node, function() return value end)
	ref:waitTemplateCom(node)
	return ref
end

local function ordered(m, node, sample, facts, trace)
	local refs, templates, counts = {}, {}, {A=0, B=0}
	for id in sample.create:gmatch(".") do
		templates[id] = m:buildTemplate(node, function(x, y)
			counts[id] = counts[id] + 1
			if id == "B" then x, y = y, x end
			return m:buildInterface(node, {first=x, second=y})
		end)
		-- Two independent references sharing a spelling, plus an actual alias.
		refs[id] = named(m, node, "Pair", templates[id])
	end
	local first = sample.calls:sub(1, 1)
	local alias = named(m, node, "Alias", refs[first]:getSpaceValue())
	facts.binding = alias:waitTemplateCom(node) == templates[first] and templates.A ~= templates.B
	local initial, value
	for i = 1, 3 do
		local ref = i == 3 and alias or refs[sample.calls:sub(i, i)]
		local request = ref:triggerCall(node, m.type.Integer, m.type.String)
		local record = request:checkAtomUnion()
		facts["call"..i] = fields(m, record)
		if i == 1 then initial, value = request, record end
		if i == 3 then
			trace.sameRequest = rawequal(request, initial)
			trace.sameResult = rawequal(record, value)
			facts.repeatEqual = H.equivalent(record, value)
		end
	end
	local swapped = alias:triggerCall(node, m.type.String, m.type.Integer)
	facts.swapped = fields(m, swapped:checkAtomUnion())
	trace.calls, trace.entries = counts, {A=H.count(templates.A._cache), B=H.count(templates.B._cache)}
end

local function identity(m, node, _, facts, trace)
	local a = m:buildInterface(node, {item=m.type.Integer})
	local b = m:buildInterface(node, {item=m.type.Integer})
	assert(not rawequal(a, b))
	facts.equalInputs = H.equivalent(a, b)
	local count = 0
	local wrap = m:buildTemplate(node, function(t)
		count = count + 1
		return m:buildInterface(node, {value=t})
	end)
	local x = call(wrap, m, node, a):checkAtomUnion()
	local y = call(wrap, m, node, b):checkAtomUnion()
	local expected = m:buildInterface(node, {value=a})
	local function preservesItem(value)
		local dict = value:getValueDict()
		local key, inner = next(dict)
		assert(H.count(dict) == 1 and key:getLiteral() == "value")
		local shape = fields(m, inner:checkAtomUnion())
		return H.count(shape) == 1 and shape.item == "Integer" and H.equivalent(value, expected)
	end
	facts.first = preservesItem(x)
	facts.second = preservesItem(y)
	facts.equalOutputs = H.equivalent(x, y)
	trace.structuralCalls, trace.sameOutput = count, rawequal(x, y)
	-- Identity is observable inside a Lua callback, outside the structural fragment.
	local probe = m:buildTemplate(node, function(left, right)
		return rawequal(left, right) and m.type.Integer or m.type.String
	end)
	trace.identical = label(m, call(probe, m, node, a, a):checkAtomUnion())
	trace.equivalent = label(m, call(probe, m, node, a, b):checkAtomUnion())
end

local function capture(m, node, sample, facts, trace)
	local value, count = m.type.Integer, 0
	local function make(_)
		count = count + 1
		return value
	end
	local t = m:buildTemplate(node, make)
	local function observe(key, request)
		local result = request:checkAtomUnion()
		trace[key] = label(m, result)
		if not sample.mutate then
			facts[key] = trace[key]
		elseif key ~= "original" then
			-- Do not prescribe snapshot vs reevaluation for a changed capture.
			facts[key] = rawequal(m:tryResolveType(request), result)
		end
	end
	local first = call(t, m, node, m.type.Integer)
	observe("before", first)
	assert(m:tryResolveType(first))
	if sample.mutate then value = m.type.String end
	local repeated = call(t, m, node, m.type.Integer)
	observe("sameKey", repeated)
	trace.callsAfterRepeat = count
	observe("newKey", call(t, m, node, m.type.String))
	local other = m:buildTemplate(node, make)
	observe("newTemplate", call(other, m, node, m.type.Integer))
	observe("original", first)
	trace.totalCalls = count
end

local function fnShape(m, fn)
	local params, results = fn:buildParRet()
	assert(#params == 1 and not params:getRepeatType())
	local returns = results:waitFirstToTuple()
	assert(H.count(returns) == 1)
	local _, tuple = next(returns)
	assert(#tuple == 1 and not tuple:getRepeatType())
	return {param=label(m, params:get(1):checkAtomUnion()), result=label(m, tuple:get(1):checkAtomUnion())}
end

local function delayed(m, node, _, facts, trace)
	local schedule = m:getScheduleManager()
	local current, d = schedule:getTask(), m:AsyncTypeCom(node)
	local tCalls, fnCalls, wrapped = 0, 0, nil
	local t = m:buildTemplate(node, function(x)
		tCalls = tCalls + 1
		if tCalls == 1 then trace.component = rawequal(x, d) end
		return x
	end)
	local p = m:buildPfn(node, function(x)
		fnCalls = fnCalls + 1
		return m:checkedFn(x):Ret(x)
	end)
	local function specialize(x) return p:noCtxCastPoly(node, pack(m, node, x)) end
	-- LIFO: wait for d in Pfn, start the template, then inspect both before d publishes.
	d:setTypeAsync(node, function()
		trace.before = {templateCalls=tCalls, functionCalls=fnCalls, entries=H.count(t._cache),
			functionWaiting=current:getWaitEvent() == d._resultBuildEvent,
			templateWaiting=wrapped._task:getWaitEvent() == d._listBuildEvent}
		facts.pending = not m:tryResolveType(d) and not m:tryResolveType(wrapped)
		return m.type.Integer
	end)
	wrapped = call(t, m, node, d)
	local fn = specialize(d)
	facts.firstFn = fnShape(m, fn)
	facts.firstType = label(m, wrapped:checkAtomUnion())
	local direct = specialize(m.type.Integer)
	facts.directFn = fnShape(m, direct)
	facts.directType = label(m, call(t, m, node, m.type.Integer):checkAtomUnion())
	local repeated = specialize(d)
	facts.repeatFn = fnShape(m, repeated)
	facts.repeatType = label(m, call(t, m, node, d):checkAtomUnion())
	facts.changedFn = fnShape(m, specialize(m.type.String))
	trace.directReuse, trace.repeatReuse = rawequal(fn, direct), rawequal(fn, repeated)
	trace.after = {templateCalls=tCalls, functionCalls=fnCalls, entries=H.count(t._cache),
		specializations=H.count(p._fnDict)}
end

local function environments(facts, trace)
	local previous, key
	for i, name in ipairs({"Integer", "String"}) do
		H.withTypes(function(m, node)
			local t = m:buildTemplate(node, function(x)
				return m:buildInterface(node, {arg=x, localType=m.type[name]})
			end)
			local value = call(t, m, node, m.type.Integer):checkAtomUnion()
			if previous then
				trace.sameId = key == m.type.Integer.id
				facts.separate = previous:getManager() ~= m and not rawequal(value, previous)
			end
			facts["local"..i] = value:getManager() == m
			facts["result"..i] = fields(m, value)
			previous, key = value, m.type.Integer.id
		end)
	end
end

-- Separate out-of-domain observation. No source program is assumed to be
-- able to inject a foreign argument into the current manager.
local function foreign()
	local external, trace
	H.withTypes(function(m, node)
		external = m:buildInterface(node, {item=m.type.String})
	end)
	H.withTypes(function(m, node)
		local localArg = m:buildInterface(node, {item=m.type.Integer})
		assert(localArg.id == external.id and external:getManager() ~= m)
		local count = 0
		local template = m:buildTemplate(node, function(t)
			count = count + 1
			return t
		end)
		local first = call(template, m, node, localArg):checkAtomUnion()
		local ok, value = pcall(function()
			return call(template, m, node, external):checkAtomUnion()
		end)
		trace = {sameId=external.id == localArg.id, sameManager=external:getManager() == m,
			firstLocal=rawequal(first, localArg), accepted=ok, sameResult=rawequal(value, first),
			calls=count}
	end)
	print(json.encode(trace))
end

if input.plan == "foreign-observation" then return foreign() end

-- A failed application must never serve as the result of a later query.
local function dead(task)
	return coroutine.status(task:getSelfCo()) == "dead"
end

local function listed(event, task)
	local n = 0
	for _, entry in ipairs(event._waitTaskList or {}) do
		if entry == task then n = n + 1 end
	end
	return n
end

local function waiting(task, event)
	return not dead(task) and task:getWaitEvent() == event and listed(event, task) == 1
end

local function outcome(request, producer)
	assert(request.started, "request did not run")
	local task = request.task
	if request.result then
		if not dead(task) or task:getWaitEvent() then return "unfinished" end
		return request.result
	end
	local seen, n = {}, 0
	while not dead(task) do
		if seen[task] then return "loop" end
		seen[task] = true
		local event = task:getWaitEvent()
		if not event or event:isWaken() or not event:getTask() then return "unfinished" end
		task = event:getTask()
		n = n + 1
	end
	if n == 0 then return "unanswered" end
	return (task == producer and "dead@" or "other@")..n
end

local function links(types, requests)
	local extra, missing = 0, 0
	local function check(task)
		local event = task:getWaitEvent()
		if event and listed(event, task) ~= 1 then missing = missing + 1 end
	end
	for _, t in ipairs(types) do
		check(t._task)
		for _, event in ipairs({t._listBuildEvent, t._resultBuildEvent}) do
			for _, task in ipairs(event._waitTaskList or {}) do
				if dead(task) or task:getWaitEvent() ~= event then extra = extra + 1 end
			end
		end
	end
	for _, r in ipairs(requests) do check(r.task) end
	return {extra=extra, missing=missing}
end

local function lifecycle(sample, facts, trace)
	local m, node, schedule, template, alias, d, first, peer, ring, stable
	local calls, types, requests = 0, {}, {}
	local failure = ({throw="deliberate template failure", invalid="to type failed",
		cycle="recursive build type"})[sample.path]
	local function checkError(err)
		assert(failure and Exception.is(err) and err.msg == failure, tostring(err))
		return err.msg
	end
	local function enqueue(value)
		types[#types+1] = value
		local r = {task=schedule:newHintTask(node), value=value}
		requests[#requests+1] = r
		r.task:runAsync(function()
			assert(not r.started)
			r.started = true
			local ok, result = pcall(value.checkAtomUnion, value)
			r.result = ok and label(m, result) or checkError(result)
		end)
		return r
	end
	local ok, err = pcall(H.withTypes, function(manager, root)
		m, node, schedule = manager, root, manager:getScheduleManager()
		d = m:AsyncTypeCom(node)
		template = m:buildTemplate(node, function(t)
			if t ~= m.type.Integer then return t end
			calls = calls + 1
			assert(calls <= 8, "unexpected recursive template expansion")
			local result = d:checkAtomUnion()
			if sample.path == "throw" then
				error("deliberate template failure", 0)
			elseif sample.path == "invalid" then
				return {}
			elseif sample.path == "cycle" then
				ring = call(template, m, node, t)
				return ring
			end
			return result
		end)
		alias = named(m, node, "Alias", template)
		stable = call(template, m, node, m.type.String)
		facts.stable = label(m, stable:checkAtomUnion())
		-- Queue d first. Both requests and wrappers have entered before d publishes.
		d:setTypeAsync(node, function()
			facts.enter = {first=waiting(first.task, first.value._resultBuildEvent),
				peer=waiting(peer.task, peer.value._resultBuildEvent),
				unpublished=not m:tryResolveType(first.value) and not m:tryResolveType(peer.value)}
			trace.initial = {calls=calls, entries=H.count(template._cache),
				owner=waiting(first.value._task, d._resultBuildEvent),
				peer=waiting(peer.value._task, first.value._listBuildEvent)}
			assert(trace.initial.owner and trace.initial.peer, "same-key wait chain did not form")
			return m.type.Integer
		end)
		peer = enqueue(alias:triggerCall(node, m.type.Integer))
		first = enqueue(call(template, m, node, m.type.Integer))
		H.rejects("unresolved dependency", function()
			schedule:withoutWaiting(function() first.value:checkAtomUnion() end)
		end)
		facts.guard = not schedule:isWaitingForbidden() and not schedule:getTask():getWaitEvent()
			and #first.value._resultBuildEvent._waitTaskList == 0
	end)
	facts.production = ok and "published" or checkError(err)
	local function drain()
		for _ = 1, 8 do
			local done, problem = pcall(schedule.lateSchedule, schedule)
			if done then return end
			checkError(problem)
		end
		error("instance scheduler did not drain")
	end
	drain()
	local function retry(make)
		local request
		schedule:newHintTask(node):runAsync(function() request = enqueue(make()) end)
		drain()
		return assert(request)
	end
	local original = retry(function() return first.value end)
	local direct = retry(function() return call(template, m, node, m.type.Integer) end)
	local byName = retry(function() return alias:triggerCall(node, m.type.Integer) end)
	local shared = retry(function()
		local other = m:buildTemplate(node, function(_) return first.value end)
		return call(other, m, node, m.type.String)
	end)
	local prior = retry(function() return call(template, m, node, m.type.String) end)
	local separate = retry(function() return call(template, m, node, m.type.Number) end)
	local independent = retry(function()
		local other = m:buildTemplate(node, function(t) return t end)
		return call(other, m, node, m.type.Integer)
	end)
	local function terminal(r)
		return outcome(r, ring and ring._task or first.value._task)
	end
	facts.initial = {first=terminal(first), peer=terminal(peer)}
	facts.retry = {original=terminal(original), direct=terminal(direct), alias=terminal(byName)}
	facts.shared = terminal(shared)
	facts.independent = {stable=terminal(prior), separate=terminal(separate), other=terminal(independent)}
	local function publication(r)
		local value = r.value
		local actual = m:tryResolveType(value)
		return {members=value._listBuildEvent:isWaken(), final=value._resultBuildEvent:isWaken(),
			result=actual and label(m, actual) or "none"}
	end
	facts.publication = {first=publication(first), peer=publication(peer), direct=publication(direct),
		alias=publication(byName), shared=publication(shared)}
	-- The original request was queried twice. Inspect each component's events once.
	local unique, observed = {d}, {[d]=true}
	if ring then unique[#unique+1] = ring end
	for _, t in ipairs(types) do
		if not observed[t] then
			unique[#unique+1], observed[t] = t, true
		end
	end
	facts.links = links(unique, requests)
	trace.after = {calls=calls, entries=H.count(template._cache),
		stale=ring ~= nil and dead(ring._task) and listed(first.value._listBuildEvent, ring._task) > 0,
		firstDead=dead(first.value._task), peerDead=dead(peer.value._task)}
	H.withTypes(function(other, root)
		local fresh = other:buildTemplate(root, function(t) return t end)
		facts.rebuilt = other ~= m and label(other, call(fresh, other, root, other.type.Integer):checkAtomUnion()) or "other"
	end)
end

local controls = {ordered=ordered, identity=identity, capture=capture, delayed=delayed}
local output = {}
for _, sample in ipairs(input.samples) do
	local facts, trace = {}, {}
	if sample.kind == "environments" then
		environments(facts, trace)
	elseif sample.kind == "lifecycle" then
		lifecycle(sample, facts, trace)
	else
		H.withTypes(function(m, node) controls[sample.kind](m, node, sample, facts, trace) end)
	end
	output[sample.id] = {facts=facts, trace=trace}
end
print(json.encode(output))
