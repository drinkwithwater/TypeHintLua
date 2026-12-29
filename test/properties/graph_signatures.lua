-- The function is a field of the recursive record, not a wrapper around it.
local H = require "goal.support"
local Context = require "thlua.type.QueryContext"
local Function = require "thlua.type.func.TypedFunction"
local Interface = require "thlua.type.object.Interface"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local function build(m, node, shape, spec)
	local refs, objects = {}, {}
	for i in ipairs(spec.nodes) do refs[i] = m:AsyncTypeCom(node) end
	for i, part in ipairs(spec.nodes) do
		local edge = assert(refs[part.edge])
		local fn
		if shape == "ret" then
			fn = m:checkedFn():Ret(edge)
		elseif shape == "param" then
			fn = m:checkedFn(edge):Ret()
		elseif shape == "mixed" then
			fn = m:checkedFn(edge):Ret(edge)
		else
			assert(shape == "double")
			fn = m:checkedFn(m:checkedFn(edge):Ret()):Ret()
		end
		local object = m:buildInterface(node, {value = assert(m.type[part.value]), apply = fn})
		objects[i] = object
		refs[i]:setTypeAsync(node, function() return object end)
	end
	return objects
end

local function signature(m, fn)
	assert(Function.is(fn), "unexpected signature kind")
	local params, returns = fn:buildParRet()
	assert(rawequal(returns:getErrType(), m.type.String), "changed error contract")
	local branches = returns:waitFirstToTuple()
	local key, result = next(branches)
	assert(key and not next(branches, key), "expected one return branch")
	assert(not params:getRepeatType() and not result:getRepeatType())
	assert(#params <= 1 and #result <= 1)
	local arg = #params == 1 and params:get(1):checkAtomUnion()
	local ret = #result == 1 and result:get(1):checkAtomUnion()
	return arg, ret
end

-- Recover shape and actual back edges from the published field and tuples.
local function describe(m, objects, root)
	local ids, nodes = {}, json.array({})
	for i, object in ipairs(objects) do
		assert(Interface.is(object) and not ids[object])
		ids[object] = i
	end
	local shape, rootFn
	for i, object in ipairs(objects) do
		local fields = {}
		for key, value in pairs(object:getValueDict()) do
			local name = key:getLiteral()
			assert((name == "apply" or name == "value") and not fields[name])
			fields[name] = value:checkAtomUnion()
		end
		local label
		for _, name in ipairs({"Integer", "Number", "String"}) do
			if rawequal(fields.value, m.type[name]) then label = name end
		end
		local arg, ret = signature(m, fields.apply)
		local kind, edge
		if arg and ret then
			assert(rawequal(arg, ret), "different mixed targets")
			kind, edge = "mixed", arg
		elseif ret then
			kind, edge = "ret", ret
		elseif arg and Function.is(arg) then
			local inner, result = signature(m, arg)
			assert(inner and not result)
			kind, edge = "double", inner
		else
			kind, edge = "param", arg
		end
		assert(not shape or shape == kind, "inconsistent signature shape")
		shape = kind
		nodes[i] = {value = assert(label), edge = assert(ids[edge], "missing back edge")}
		if i == root then rootFn = fields.apply end
	end
	return {record = objects[root], fn = assert(rootFn),
		readback = {shape = shape, root = ids[objects[root]], nodes = nodes}}
end

-- For the single-node mixed case, explicitly enter right-contains-left.
-- The result edge closes that path. The argument needs the opposite pair.
-- Use fresh records and invoke both checks even when the first one fails.
local function siblings(m, node, sample, first)
	local l = describe(m, build(m, node, sample.shape, sample.left), sample.left.root)
	local r = describe(m, build(m, node, sample.shape, sample.right), sample.right.root)
	local ctx, facts = Context.new(m), {order = json.array({})}
	local lp, lr = l.fn:buildParRet()
	local rp, rr = r.fn:buildParRet()
	local function param()
		facts.order[#facts.order+1] = "param"
		facts.param = lp:assumeIncludeTuple(ctx, rp)
	end
	local function ret()
		facts.order[#facts.order+1] = "ret"
		facts.ret = rr:assumeIncludeTuples(ctx, lr)
	end
	facts.root = ctx:include(r.record, l.record, function()
		return ctx:include(r.fn, l.fn, function()
			if first == "fn" then param() ret() else ret() param() end
			return facts.param and facts.ret
		end)
	end)
	facts.unpublished = m:attachPairRelation(l.record, r.record, false) == nil
	return facts
end

local function witness(shape)
	local common = {value = 1}
	local result
	if shape == "ret" then
		common.apply = function() return common end
		result = table.pack(common.apply())
	elseif shape == "mixed" then
		common.apply = function(_) return common end
		result = table.pack(common.apply(common))
	else
		common.apply = function(_) end
		result = table.pack(common.apply(shape == "double" and function(_) end or common))
	end
	return {count = result.n, self = rawequal(result[1], common), value = math.type(common.value)}
end

local function observed(m, node, sample, plan)
	local pair = {}
	for _, side in ipairs(plan.create) do
		local spec = sample[side]
		pair[side] = describe(m, build(m, node, sample.shape, spec), spec.root)
	end
	local l, r = pair.left, pair.right
	local row = {
		left = l.readback, right = r.readback,
		cold = m:attachPairRelation(l.record, r.record, false) or "unpublished",
		same = rawequal(l.record, r.record) or rawequal(l.fn, r.fn),
		queries = json.array({}),
	}
	for i, direction in ipairs(plan.query) do
		local a, b = l, r
		if direction == "rl" then a, b = b, a else assert(direction == "lr") end
		local q = {direction = direction}
		local function record()
			-- First ask only inclusion, without requiring the manager to compute
			-- intersection. Then check the result through the public entry point.
			q.isolated = a.record:assumeIncludeAll(Context.new(m), b.record)
			q.record = a.record:includeAll(b.record)
		end
		if plan.first == "fn" then
			q.first = "fn"
			q.fn = a.fn:includeAll(b.fn)
			record()
		else
			assert(plan.first == "record")
			q.first = "record"
			record()
			q.fn = a.fn:includeAll(b.fn)
		end
		if input.witness then
			q.fnOverlap = a.fn:intersectSome(b.fn)
			q.recordOverlap = a.record:intersectSome(b.record)
			q.published = m:attachPairRelation(a.record, b.record, false) or "unpublished"
		end
		row.queries[i] = q
	end
	if input.witness then
		row.witness = witness(sample.shape)
		if sample.id == "mixed" then row.siblings = siblings(m, node, sample, plan.first) end
	end
	return row
end

local output = json.array({})
for i, plan in ipairs(input.sessions) do
	H.withTypes(function(m, node)
		local rows = {}
		for _, sample in ipairs(input.samples) do
			rows[sample.id] = observed(m, node, sample, plan)
		end
		output[i] = rows
	end)
end
print(json.encode(output))
