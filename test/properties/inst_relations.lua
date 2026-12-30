-- Instantiate one fixed template per context. Record which types the checker
-- actually constructed before asking about inclusion, union or intersection.
local H = require "goal.support"
local Interface = require "thlua.type.object.Interface"
local Struct = require "thlua.type.object.Struct"
local Function = require "thlua.type.func.TypedFunction"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local data = json.decode(file:read("a"))
file:close()

local function shape(m, v)
	local function atom(t)
		t = t:checkAtomUnion()
		for _, k in ipairs({"Integer","Number","String"}) do
			if rawequal(m.type[k], t) then return k end
		end
		error("unknown slot")
	end
	if Function.is(v) then
		local params, ret = v:buildParRet()
		assert(rawequal(ret:getErrType(), m.type.String), "changed error contract")
		local branches = ret:waitFirstToTuple()
		local _, row = next(branches)
		assert(H.count(branches) == 1 and #params <= 1 and #row <= 1)
		assert(not params:getRepeatType() and not row:getRepeatType())
		return "fn/"..(#params == 1 and atom(params:get(1)) or "-")
			.."/"..(#row == 1 and atom(row:get(1)) or "-")
	end
	local fields = v:getValueDict()
	local key, t = next(fields)
	assert(H.count(fields) == 1 and key:getLiteral() == "value")
	assert(Struct.is(v) or Interface.is(v))
	return (Struct.is(v) and "write/" or "read/")..atom(t)
end

local function observe(m, node, sample)
	local kind = sample.kind
	local function make(t)
		if kind == "read" then return m:buildInterface(node, {value=t}) end
		if kind == "write" then return m:buildStruct(node, {value=t}) end
		if kind == "input" then return m:checkedFn(t):Ret() end
		if kind == "output" then return m:checkedFn():Ret(t) end
		if kind == "both" then return m:checkedFn(t):Ret(t) end
		assert(kind == "constant")
		return m:buildInterface(node, {value=m.type.String})
	end
	local template = m:buildTemplate(node, make)
	local function bind(label)
		local t = m.type[label]
		local actual = template:cacheCall(node, m:getSpaceManager():spacePack(node, t)):checkAtomUnion()
		local direct = make(t)
		return actual, {shape=shape(m, actual), direct=shape(m, direct),
			forward=actual:includeAll(direct), reverse=direct:includeAll(actual)}
	end
	local a, left = bind(sample.left)
	local b, right = bind(sample.right)
	if kind == "both" or kind == "input" then
		local function witness(x)
			if kind == "both" then return x end
		end
		for _, x in ipairs({1, 1.5, "ok"}) do
			local values = table.pack(witness(x))
			assert(kind == "input" and values.n == 0 or kind == "both" and values.n == 1 and values[1] == x)
		end
	end
	local function inspect(x, y)
		local result = {include=x:includeAll(y)}
		local members = json.array({})
		m:checkedUnion(x, y):foreach(function(t) members[#members+1] = shape(m, t) end)
		table.sort(members)
		result.members = members
		if sample.intersection then
			local intersection = x:intersectResult(y)
			local value = intersection:getType()
			result.nonempty = x:intersectSome(y)
			result.empty = intersection:isEmpty()
			result.kind = intersection:getKind()
			result.payload = not value and "unrepresented" or value == m.type.Never and "Never" or shape(m, value)
		end
		return result
	end
	local lr = inspect(a, b)
	local rl = inspect(b, a)
	return {left=left, right=right, lr=lr, rl=rl,
		again={a:includeAll(b), b:includeAll(a)}}
end

local rows = {}
H.withTypes(function(m, node)
	for _, sample in ipairs(data.samples) do rows[sample.id] = observe(m, node, sample) end
end)
print(json.encode(rows))
