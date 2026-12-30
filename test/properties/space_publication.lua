-- SPACE-16. Real member publication, validation and a separate notification.
-- A fresh late schedule per case keeps failed readers out of subsequent trials.
local H = require "goal.support"
local json = require "thlua.server.json"
local f = assert(io.open("input.json", "r"))
local input = json.decode(f:read("a"))
f:close()

local function trial(s)
	local phase = s.phase
	local marker = "space publication failure at "..phase
	local manager, schedule, node, source, instance, target, template
	local facts = {callback={calls=0, own="none", argument="none"}}
	local trace = {}

	local function name(t)
		if not t then return "none" end
		if rawequal(t, target) then return phase == "merge" and "wide" or "Integer" end
		if rawequal(t, manager.type.Number) then return "Number" end
		return "other"
	end

	local function request(t)
		local r = {task=schedule:newHintTask(node), target=t, entered=0, replies=0, value="none"}
		r.task:runAsync(function()
			r.entered = r.entered+1
			local ok, result = pcall(t.checkAtomUnion, t)
			if ok then r.value = name(result)
			elseif tostring(result):find(marker, 1, true) then r.value = "failed"
			else error(result) end
			r.replies = r.replies+1
		end)
		return r
	end

	local function answer(r)
		local task, status = r.task, "unfinished"
		if coroutine.status(task:getSelfCo()) == "dead" and not task:getWaitEvent() then
			status = "done"
		elseif task:getWaitEvent() == r.target._resultBuildEvent then
			status = "waiting"
		end
		return {state=status, entered=r.entered, replies=r.replies, value=r.value}
	end

	local function subscribe()
		return {one=request(source), two=request(source), via=request(instance)}
	end

	local function answers(readers)
		return {one=answer(readers.one), two=answer(readers.two), via=answer(readers.via)}
	end

	local function visible(stage)
		local function events(t)
			return {members=t._listBuildEvent:isWaken(), result=t._resultBuildEvent:isWaken()}
		end
		trace[stage] = {source=events(source), instance=events(instance)}
		return {source=name(manager:tryResolveType(source)),
			instance=name(manager:tryResolveType(instance))}
	end

	local function apply(t)
		return template:cacheCall(node, manager:getSpaceManager():spacePack(node, t))
	end

	local initial
	local ok, err = pcall(H.withTypes, function(m, root, runtime)
		manager, node, schedule = m, root, runtime:getScheduleManager()
		source = m:AsyncTypeCom(node)
		local gate, left, release
		if phase == "merge" then
			gate = m:AsyncTypeCom(node)
			left = m:buildInterface(node, {item=gate})
			target = m:buildInterface(node, {item=m.type.Number})
		else
			target = m.type.Integer
			release = schedule:makeWildEvent()
		end

		-- The late scheduler is LIFO. Put the inspector below the producer and
		-- its readers, so the observation is from a distinct task after a yield.
		schedule:newHintTask(node):runAsync(function()
			if gate then
				facts.members = {}
				for k, com in pairs({source=source, instance=instance}) do
					local set = com:getSetAwait()
					H.members(set, left, target)
					facts.members[k] = set:getNum()
				end
			end
			facts.during = {visible=visible("during"), readers=answers(initial)}
			if gate then
				gate:setTypeAsync(node, function()
					if s.fail then error(marker, 0) end
					return m.type.Integer
				end)
			elseif phase == "validate" then
				assert(facts.callback.calls == 1, "validation did not reach its barrier")
				release:wakeup()
			else
				-- A failed subscriber is not an invalid producer. Run this only
				-- after the final result is available, outside setSetAsync.
				facts.callback.calls = facts.callback.calls+1
				facts.callback.own = name(source:checkAtomUnion())
				if s.fail then error(marker, 0) end
			end
		end)
		source:setSetAsync(node, function()
			facts.before = {visible=visible("before"), readers=answers(initial)}
			if gate then return H.builder(m, left, target) end
			if phase == "notify" then return H.builder(m, target) end
			-- Like RetTuples' validation of its own candidate, this check is
			-- required for validity. Hold it open while readers can run.
			return H.builder(m, target), function(candidate)
				facts.callback.calls = facts.callback.calls+1
				facts.callback.argument = name(candidate)
				facts.callback.own = name(source:checkAtomUnion())
				release:wait()
				if s.fail then error(marker, 0) end
			end
		end)
		template = m:buildTemplate(node, function(t) return t end)
		instance = apply(source)
		initial = subscribe()
	end)
	if not ok and not tostring(err):find(marker, 1, true) then error(err) end
	facts.outcome = ok and "success" or marker
	schedule:lateSchedule()
	facts.after = {visible=visible("after"), readers=answers(initial)}

	local late, cached, independent
	schedule:newHintTask(node):runAsync(function()
		late = subscribe()
		cached = request(apply(source))
		independent = request(apply(manager.type.Number))
	end)
	schedule:lateSchedule()
	facts.fresh = answers(late)
	facts.cached = answer(cached)
	facts.independent = answer(independent)
	facts.final = {visible=visible("final"), readers=answers(initial)}
	return {facts=facts, trace=trace}
end

local rows = {}
for _, s in ipairs(input.samples) do
	assert(s.phase == "merge" or s.phase == "validate" or s.phase == "notify")
	rows[s.id] = trial(s)
end
print(json.encode(rows))
