-- Supplemental GA7 observation. Run from the repository root with thlua run.
-- Keep the exact point of failure separate from the two publication events.
local H = require "goal.support"

local function trial(phase, fail)
	local dep, inst, schedule, manager, target
	local entered, completed = 0, 0
	local function snapshot(t)
		return t._listBuildEvent:isWaken(), t._resultBuildEvent:isWaken(),
			not not manager:tryResolveType(t)
	end
	local function inspect(when)
		print(phase, fail, when, "source", snapshot(dep))
		print(phase, fail, when, "identity", snapshot(inst))
	end
	local marker = phase .. " failure"
	local ok, reason = pcall(H.withTypes, function(m, node, runtime)
		manager, schedule = m, runtime:getScheduleManager()
		dep = m:AsyncTypeCom(node)
		local gate, left
		if phase == "field" then
			gate = m:AsyncTypeCom(node)
			left = m:buildInterface(node, {item=gate})
			target = m:buildInterface(node, {item=m.type.Number})
			dep:setSetAsync(node, function() return H.builder(m, left, target) end)
		else
			target = m.type.Integer
			dep:setSetAsync(node, function()
				assert(not dep._listBuildEvent:isWaken() and not dep._resultBuildEvent:isWaken())
				return H.builder(m, target), function(t)
					assert(rawequal(t, target) and rawequal(m:tryResolveType(dep), target))
					assert(dep._listBuildEvent:isWaken() and dep._resultBuildEvent:isWaken())
					inspect("late callback")
					if fail then error(marker, 0) end
				end
			end)
		end
		local id = m:buildTemplate(node, function(t) return t end)
		inst = id:cacheCall(node, m:getSpaceManager():spacePack(node, dep))
		schedule:newHintTask(node):runAsync(function()
			entered = entered + 1
			local result = inst:checkAtomUnion()
			assert(rawequal(result, target))
			completed = completed + 1
		end)
		if gate then
			H.members(inst:getSetAwait(), left, target)
			for _, t in ipairs({dep, inst}) do
				assert(t._listBuildEvent:isWaken() and not t._resultBuildEvent:isWaken())
				assert(not m:tryResolveType(t))
			end
			assert(entered == 1 and completed == 0)
			inspect("members only")
			gate:setTypeAsync(node, function()
				if fail then error(marker, 0) end
				return m.type.Integer
			end)
		end
	end)
	assert(ok == not fail and (ok or tostring(reason):find(marker, 1, true)), tostring(reason))
	schedule:lateSchedule()
	inspect("after drain")
	print(phase, fail, "final reader", entered, completed)
	assert(entered == 1 and completed <= 1)
	if not fail then assert(completed == 1) end
end

for _, phase in ipairs({"field", "late"}) do
	trial(phase, false)
	trial(phase, true)
end
