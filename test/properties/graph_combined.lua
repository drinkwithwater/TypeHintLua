-- A real recursive receiver, contravariant cell parameter and tagged payload.
-- Use an unresolved payload to observe path cleanup before the relation is built.
local H = require "goal.support"
local Context = require "thlua.type.QueryContext"
local Exception = require "thlua.Exception"
local Struct = require "thlua.type.object.Struct"
local Interface = require "thlua.type.object.Interface"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local function cell(m, node, kind, value)
	local ref = m:AsyncTypeCom(node)
	local make = kind == "W" and m.buildStruct or m.buildInterface
	local obj = make(m, node, {value=value, next=m:buildOrNil(node, ref)})
	assert((kind == "W" and Struct.is(obj)) or (kind == "R" and Interface.is(obj)))
	ref:setTypeAsync(node, function() return obj end)
	local hasValue, hasNext = false, false
	for key, field in pairs(obj:getValueDict()) do
		if key:getLiteral() == "next" then
			hasNext = true
			local count = 0
			field:checkAtomUnion():foreach(function(atom)
				assert(rawequal(atom, obj) or rawequal(atom, m.type.Nil))
				count = count + 1
			end)
			assert(count == 2)
		else
			assert(key:getLiteral() == "value" and rawequal(field, value))
			hasValue = true
		end
	end
	assert(hasNext and hasValue)
	return obj
end

local function inspect(m, fn, owner, arg, result)
	local params, returns = fn:buildParRet()
	assert(#params == 2 and not params:getRepeatType())
	assert(rawequal(params:get(1):checkAtomUnion(), owner))
	assert(rawequal(params:get(2):checkAtomUnion(), arg))
	local count, seen = 0, {}
	for _, tuple in pairs(returns:waitFirstToTuple()) do
		assert(#tuple == 2 and not tuple:getRepeatType())
		local tag = tuple:get(1):checkAtomUnion()
		assert(rawequal(tag, m.type.True) or rawequal(tag, m.type.False))
		assert(not seen[tag])
		seen[tag] = true
		assert(rawequal(tuple:get(2):checkAtomUnion(), tag == m.type.True and result or m.type.String))
		count = count + 1
	end
	assert(count == 2)
end

local function observe(sample)
	local facts, context = {}, nil
	local schedule, target, source, delayed, manager, root
	local ok, err = pcall(H.withTypes, function(m, node)
		manager, root, schedule, context = m, node, m:getScheduleManager(), Context.new(m)
		delayed = m:AsyncTypeCom(node)
		local w = cell(m, node, "W", m.type.Integer)
		local r = cell(m, node, "R", m.type.Number)
		local args = {W=w, R=r}
		-- Keep this pair independent of parameter comparisons so the payload
		-- cannot be established by the checks on the parameter.
		local result = cell(m, node, sample.result, delayed)
		local wanted = cell(m, node, sample.wanted, m.type[sample.wantedType])
		local ref = m:AsyncTypeCom(node)
		local actual = m:checkedFn(ref, args[sample.accept]):Ret(m.type.True, result):Ret(m.type.False, m.type.String)
		source = m:buildInterface(node, {run=actual})
		ref:setTypeAsync(node, function() return source end)
		local method = m:buildMfn(node, args[sample.offer]):Ret(m.type.True, wanted):Ret(m.type.False, m.type.String)
		target = m:buildInterface(node, {run=method})
		source:getValueDict()
		target:getValueDict()
		local bound = method:toTypeFn(source)
		inspect(m, actual, source, args[sample.accept], result)
		inspect(m, bound, source, args[sample.offer], wanted)
		local other = m:buildInterface(node, {run=actual})
		inspect(m, method:toTypeFn(other), other, args[sample.offer], wanted)
		facts.receiver = rawequal(bound, method:toTypeFn(source)) and not rawequal(bound, method:toTypeFn(other))
		if sample.stage ~= "ready" then
			H.rejects("unresolved dependency", function()
				schedule:withoutWaiting(function()
					return target:assumeIncludeAll(context, source)
				end)
			end)
			facts.guard = not schedule:isWaitingForbidden() and not m:tryResolveType(delayed)
			local function no() return false end
			local forward = context:include(target, source, no)
			local reverse = context:include(source, target, no)
			local signature = context:include(bound, actual, no)
			local overlap = context:overlap(target, source, no)
			facts.clean = not (forward or reverse or signature or overlap)
				and not m:attachPairRelation(target, source, false)
		end
		delayed:setTypeAsync(node, function()
			if sample.stage == "failure" then target:includeAll(source) end
			return m.type.Integer
		end)
		if sample.stage ~= "failure" then
			assert(rawequal(delayed:checkAtomUnion(), m.type.Integer))
			facts.args = actual:getParTuple():includeTuple(bound:getParTuple())
			facts.returns = bound:getRetTuples():includeTuples(actual:getRetTuples())
			facts.signature = bound:assumeIncludeAll(context, actual)
			facts.object = target:includeAll(source)
			facts.again = target:includeAll(source)
		end
	end)
	if sample.stage == "failure" then
		assert(not ok and Exception.is(err) and err.msg == "recursive build type", tostring(err))
		facts.error = err.msg
		facts.unpublished = not manager:attachPairRelation(target, source, false)
			and not manager:attachPairRelation(source, target, false) and not manager:tryResolveType(delayed)
		-- A failed comparison must not manufacture write access on another pair.
		schedule:newHintTask(root):runAsync(function()
			local writable = cell(manager, root, "W", manager.type.Integer)
			local view = cell(manager, root, "R", manager.type.Number)
			facts.isolated = view:includeAll(writable) and not writable:includeAll(view)
		end)
		schedule:lateSchedule()
	elseif not ok then
		error(err)
	end
	return facts
end

local output = {}
for _, s in ipairs(input.samples) do output[s.id] = observe(s) end
print(json.encode(output))
