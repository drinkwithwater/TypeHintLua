-- The adapter observes real checker objects. All expected relations live in Python.
local H = require "goal.support"
local QueryContext = require "thlua.type.QueryContext"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local input = json.decode(file:read("a"))
file:close()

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
			facts[stage .. ".lr"] = m:attachPairRelation(l, r, false) or "absent"
			facts[stage .. ".rl"] = m:attachPairRelation(r, l, false) or "absent"
		end
	end
	cache("cold")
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
	end
	inspect("lr.", l, r)
	inspect("rl.", r, l)
	return facts
end

local result = {}
if input.plan == "function-overlap" then
	H.withTypes(function(m, node)
		local types = {}
		for _, name in ipairs(input.create) do types[name] = build(m, node, input[name]) end
		for _, direction in ipairs(input.query) do
			local a, b = types[direction:sub(1, 1)], types[direction:sub(2, 2)]
			local row = {}
			row.contains = a:includeAll(b)
			row.acceptsC = a:includeAll(types.C)
			row.overlap = a:intersectSome(b)
			row.nonempty = not a:intersectResult(b):isEmpty()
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
