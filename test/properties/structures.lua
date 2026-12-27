-- The adapter observes real checker objects. All expected relations live in Python.
local H = require "goal.support"
local QueryContext = require "thlua.type.QueryContext"
local Interface = require "thlua.type.object.Interface"
local Struct = require "thlua.type.object.Struct"
local TypedFunction = require "thlua.type.func.TypedFunction"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local input = json.decode(file:read("a"))
file:close()
local extended = input.plan:sub(-3) == "-v2"

local function build(m, node, spec)
	if type(spec) == "string" then return assert(m.type[spec]) end
	if spec.kind == "Fn" then
		local function tuple(items)
			local types = {}
			for i, item in ipairs(items) do types[i] = build(m, node, item) end
			return table.unpack(types)
		end
		return m:checkedFn(tuple(spec.params)):Ret(tuple(spec.returns))
	end
	-- JSON object iteration order is unspecified. Construct nested objects in
	-- field-name order so a replay after sorting JSON keys has identical inputs.
	local keys, fields = {}, {}
	for key in pairs(spec.fields) do keys[#keys + 1] = key end
	table.sort(keys)
	for _, key in ipairs(keys) do fields[key] = build(m, node, spec.fields[key]) end
	if spec.kind == "Interface" then return m:buildInterface(node, fields) end
	assert(spec.kind == "Struct")
	return m:buildStruct(node, fields)
end

-- Read actual fields and tuple positions without using includeAll or Equal.
-- A different representative of the same shape is allowed.
local function describe(m, value, depth)
	value = value:checkAtomUnion()
	for _, name in ipairs({"Integer", "Number", "String", "Never"}) do
		if rawequal(value, m.type[name]) then return name end
	end
	assert(depth < 4, "result outside the bounded shape domain")
	if TypedFunction.is(value) then
		local function tuple(items)
			assert(not items:getRepeatType(), "unexpected variable tuple")
			local out = {}
			for i = 1, #items do out[i] = describe(m, items:get(i), depth + 1) end
			return out
		end
		local params, results = value:buildParRet()
		local branches = results:waitFirstToTuple()
		assert(H.count(branches) == 1, "expected one return branch")
		local _, returns = next(branches)
		return {kind = "Fn", params = tuple(params), returns = tuple(returns)}
	end
	assert(Struct.is(value) or Interface.is(value), "opaque result in structural comparison")
	local fields = {}
	for key, item in pairs(value:getValueDict()) do
		local name = key:getLiteral()
		assert(type(name) == "string" and fields[name] == nil, "invalid named field")
		fields[name] = describe(m, item, depth + 1)
	end
	return {kind = Struct.is(value) and "Struct" or "Interface", fields = fields}
end

-- Exercise the active path on a pair of incompatible, still-uncached interfaces.
-- The same context must give negative answers again after the exception.
local function checkContext(m, l, r, facts, cache)
	local ctx = QueryContext.new(m)
	local sentinel = {}
	local ok, reason = pcall(function()
		ctx:include(l, r, function()
			facts.assumed = l:assumeIncludeAll(ctx, r)
			facts.reverse = r:assumeIncludeAll(ctx, l)
			facts.separate = l:assumeIntersectSome(ctx, r)
			return ctx:overlap(l, r, function()
				facts.symmetric = r:assumeIntersectSome(ctx, l)
				facts.directed = r:assumeIncludeAll(ctx, l)
				cache("active")
				error(sentinel)
			end)
		end)
	end)
	if not ok and reason ~= sentinel then error(reason) end
	facts.unwound = not ok
	facts.retryInclude = l:assumeIncludeAll(ctx, r)
	facts.retryOverlap = r:assumeIntersectSome(ctx, l)
	cache("afterRetry")
end

local function relation(m, a, b)
	local status = m:attachPairRelation(a, b, false)
	if status == nil then return "absent" end
	return status
end

local function observe(m, node, sample, plan)
	local types = {}
	for _, side in ipairs(plan.create) do
		if sample.right == "reuse" then
			types[side] = types.left or types.right or build(m, node, sample.left)
		else
			types[side] = build(m, node, sample[side])
		end
	end
	local l, r = types.left, types.right
	local record = sample.left.kind ~= "Fn"
	local facts = {
		sameObject = rawequal(l, r),
		sameId = l.id == r.id,
		sameSet = rawequal(l:getTypeSet(), r:getTypeSet()),
		memberCount = H.set(m, l, r):getNum(),
	}
	local function cache(stage)
		-- Only object pairs use TypeRelation. Referring twice to the same
		-- object takes the identity fast path without publishing a relation.
		if record then
			facts[stage .. ".lr"] = relation(m, l, r)
			facts[stage .. ".rl"] = relation(m, r, l)
		end
	end
	cache("cold")
	if sample.id == "temporary" then checkContext(m, l, r, facts, cache) end
	for i, direction in ipairs(plan.query) do
		local a, b = l, r
		if direction == "rl" then a, b = r, l end
		facts[direction .. (i <= 2 and ".first" or ".repeat")] = a:includeAll(b)
		if i == 1 then cache("published") end
	end
	cache("warm")
	local witness = sample.witness and build(m, node, sample.witness)
	local function inspect(prefix, a, b)
		local context = QueryContext.new(m)
		if record then
			facts[prefix .. "walk"] = a:assumeIncludeObject(context, b)
		else
			facts[prefix .. "walk"] = a:assumeIncludeFn(context, b)
			local ap, ar = a:buildParRet()
			local bp, br = b:buildParRet()
			facts[prefix .. "params"] = ap:includeTuple(bp)
			facts[prefix .. "returns"] = ar:includeTuples(br)
		end
		local args = m:getSpaceManager():spacePack(node, a, b)
		local equal = m.generic.Equal:cacheCall(node, args):checkAtomUnion()
		assert(equal == m.type.True or equal == m.type.False, "Equal must be a Boolean literal")
		facts[prefix .. "equal"] = equal == m.type.True
		if witness then facts[prefix .. "witness"] = a:includeAll(witness) end
		local result = a:intersectResult(b)
		local value = result:getType()
		assert(value ~= nil, "intersection payload is missing")
		facts[prefix .. "kind"] = result:getKind()
		facts[prefix .. "nonempty"] = a:intersectSome(b)
		facts[prefix .. "payload"] = value == false and "false" or value == m.type.Never and "Never" or "type"
		facts[prefix .. "matchesTarget"] = value and H.equivalent(a, value) or false
		facts[prefix .. "matchesSource"] = value and H.equivalent(b, value) or false
		if extended then
			facts[prefix .. "empty"] = result:isEmpty()
			facts[prefix .. "type"] = value and describe(m, value, 0) or "unrepresented"
		end
	end
	inspect("lr.", l, r)
	inspect("rl.", r, l)
	if extended then
		facts.leftType = describe(m, l, 0)
		facts.rightType = describe(m, r, 0)
		if witness then facts.witnessType = describe(m, witness, 0) end
	end
	return facts
end

local result = {}
if input.plan == "function-overlap" then
	H.withTypes(function(m, node)
		local types = {}
		for _, name in ipairs(input.create) do types[name] = build(m, node, input[name]) end
		-- Do not match a reviewed failure if the constructor actually supplied
		-- different signatures which happened to produce the same four booleans.
		for _, name in ipairs(input.create) do
			local observed = describe(m, types[name], 0)
			for _, slot in ipairs({"params", "returns"}) do
				assert(observed.kind == "Fn" and #observed[slot] == 1
					and observed[slot][1] == input[name][slot][1], "unexpected " .. name .. " " .. slot)
			end
		end
		for _, direction in ipairs(input.query) do
			local a, b = types[direction:sub(1, 1)], types[direction:sub(2, 2)]
			local row = {}
			row.contains = a:includeAll(b)
			row.acceptsC = a:includeAll(types.C)
			row.overlap = a:intersectSome(b)
			local intersection = a:intersectResult(b)
			local kind, value, empty = intersection:getKind(), intersection:getType(), intersection:isEmpty()
			assert(type(empty) == "boolean" and empty == (kind == "empty"), "invalid isEmpty result")
			assert((kind == "empty" and value == m.type.Never)
				or (kind == "overlap" and value == false)
				or (kind == "exact" and value and not value:isNever()), "invalid intersection payload")
			row.nonempty = not empty
			result[direction] = row
		end
	end)
	print(json.encode(result))
	return
end

for i, plan in ipairs(input.sessions) do
	-- Both axes vary independently. Each row gets its own manager, caches and
	-- scheduling context. No Lua type, ID or relation is exported to the next.
	H.withTypes(function(m, node)
		local row = {}
		for _, sample in ipairs(input.samples) do
			row[sample.id] = observe(m, node, sample, plan)
		end
		result[i] = row
	end)
end
print(json.encode(result))
