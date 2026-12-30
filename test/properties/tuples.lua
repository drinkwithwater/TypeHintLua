-- Observe only the embedded checker. The expected tuple sets live in Python.
local H = require "goal.support"
local Exception = require "thlua.Exception"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local function atom(m, name)
	if input.literalInteger and name == "Integer" then return m:Literal(1) end
	if name == "Float" then return m:Literal(1.0) end
	return assert(m.type[name])
end

local function slot(m, spec, bound)
	if spec == "$" then return assert(bound) end
	if type(spec) == "string" then return atom(m, spec) end
	local atoms = {}
	for i, name in ipairs(spec) do atoms[i] = slot(m, name, bound) end
	return m:checkedUnion(table.unpack(atoms))
end

local function signature(m, branches, params, bound)
	local args = {}
	for i, item in ipairs(params or {}) do args[i] = slot(m, item, bound) end
	local fn = m:checkedFn(table.unpack(args))
	for _, branch in ipairs(branches) do
		local items = {}
		for i, item in ipairs(branch.items) do items[i] = slot(m, item, bound) end
		if branch.tail then
			items[#items + 1] = slot(m, branch.tail, bound)
			fn:RetDots(table.unpack(items))
		else
			fn:Ret(table.unpack(items))
		end
	end
	return fn
end

local function build(m, node, schedule, branches, params, argument)
	local fn
	if argument then
		local poly = m:buildPfn(node, function(t) return signature(m, branches, params, t) end)
		fn = poly:noCtxCastPoly(node, m:getSpaceManager():spacePack(node, atom(m, argument)))
	else
		fn = signature(m, branches, params)
	end
	local par, ret = fn:buildParRet()
	if argument then assert(rawequal(ret:getErrType(), m.type.String), "changed error contract") end
	-- First-key validation runs in a separate hint task *after* publishing
	-- the branch map. Drain this constructor before starting the other side.
	-- An invalid partial map must never be used to answer a relation query.
	local ok, err = pcall(schedule.lateSchedule, schedule)
	if not ok then
		if Exception.is(err) and err.msg == "return tuples' first type must be independent" then
			return {error = err.msg}
		end
		error(err)
	end
	return {fn = fn, params = par, ret = ret}
end

local function labels(m, value)
	local out = json.array({})
	local parts = {}
	for _, name in ipairs({"Nil", "False", "True", "Integer", "Float", "String"}) do
		local witness = atom(m, name)
		if value:includeAll(witness) then
			out[#out + 1] = name
			-- Float has no separate broad type in the input grammar.
			parts[#parts + 1] = name == "Float" and m.type.Number or witness
		end
	end
	local projected = #parts > 0 and m:checkedUnion(table.unpack(parts)) or m.type.Never
	assert(projected:includeAll(value) and value:includeAll(projected), "outside tuple observation domain")
	return out
end

local function items(m, tuple)
	local out = json.array({})
	for i = 1, #tuple do out[i] = labels(m, tuple:get(i)) end
	return out
end

local function describe(m, sig)
	if sig.error then return sig end
	local branches = json.array({})
	for _, tuple in pairs(sig.ret:waitFirstToTuple()) do
		local tail = tuple:getRepeatType()
		branches[#branches + 1] = {
			items = items(m, tuple),
			tail = tail and labels(m, tail) or false,
			next = labels(m, tuple:get(#tuple + 1)),
		}
	end
	-- RetTuples is keyed by type object. Use stable output for replay.
	table.sort(branches, function(a, b) return json.encode(a) < json.encode(b) end)
	return {branches = branches, params = items(m, sig.params)}
end

local function observe(m, node, schedule, plan, sample)
	local pair = {}
	for _, side in ipairs(plan.create) do
		pair[side] = build(m, node, schedule, sample[side], sample[side .. "Params"], sample[side .. "Arg"])
	end
	local l, r = pair.left, pair.right
	local row = {left = describe(m, l), right = describe(m, r)}
	if l.error or r.error then return row end
	row.queries = json.array({})
	for i, direction in ipairs(plan.query) do
		local target, source = l, r
		if direction == "rl" then target, source = r, l else assert(direction == "lr") end
		-- All three observations use target-contains-source orientation.
		-- The model checks parameter contravariance separately.
		row.queries[i] = {
			ret = target.ret:includeTuples(source.ret),
			fn = target.fn:includeAll(source.fn),
			params = target.params:includeTuple(source.params),
		}
	end
	return row
end

local result = json.array({})
for i, plan in ipairs(input.sessions) do
	H.withTypes(function(m, node, runtime)
		local row = {}
		for _, sample in ipairs(input.samples) do
			row[sample.id] = observe(m, node, runtime:getScheduleManager(), plan, sample)
		end
		result[i] = row
	end)
end
print(json.encode(result))
