-- Fixed callbacks selected by a validated data description. Never execute replay text.
local H = require "goal.support"
local json = require "thlua.server.json"
local Exception = require "thlua.Exception"
local Interface = require "thlua.type.object.Interface"
local Struct = require "thlua.type.object.Struct"
local TypedFunction = require "thlua.type.func.TypedFunction"
local f = assert(io.open("input.json", "r"))
local data = json.decode(f:read("a"))
f:close()

local function name(m, v)
	for _, key in ipairs({"Integer", "Number", "String", "Nil"}) do
		if rawequal(m.type[key], v) then return key end
	end
	if rawequal(v, m:Literal(7)) then return "seven" end
end

local function arguments(m, node, s)
	local facts = {}
	local function record(...)
		facts.args = json.array({})
		for i, t in ipairs({...}) do facts.args[i] = assert(name(m, t)) end
		return select(select("#", ...), ...)
	end
	local callbacks = {
		fixed = function(a, b) return record(a, b) end,
		tail = function(a, ...) return record(a, ...) end,
		empty = function(_) end,
		["nil-first"] = function(t) return nil, t end,
		table = function(t) return {x=t} end,
		exception = function(_) error("callback rejected", 0) end,
		["nil-type"] = function(_) return m.type.Nil end,
		multi = function(t) return t, m.type.String end,
		literal = function(_) return 7 end,
	}
	local args = {}
	for i, a in ipairs(s.args) do args[i] = m.type[a] end
	local tuple = m:getSpaceManager():spacePack(node, table.unpack(args))
	local fn = assert(callbacks[s.kind])
	-- Invalid results are checked at the conversion boundary in isolation.
	-- INST-09 separately exercises failure in a scheduled template task.
	local ok, v = pcall(function()
		if s.kind == "fixed" or s.kind == "tail" then
			return m:buildTemplate(node, fn):cacheCall(node, tuple):checkAtomUnion()
		end
		local call = m:convertFunctionToTemplateLambda(fn)
		return call(tuple):checkAtomUnion()
	end)
	if not ok then
		if not Exception.is(v) then error(v) end
		return {input={error=v.msg}}
	end
	facts.result = assert(name(m, v))
	return {input=facts}
end

local function describe(m, v, depth)
	v = v:checkAtomUnion()
	local leaf = name(m, v)
	if leaf then return leaf end
	assert(depth <= 5, "recursive result outside the declared domain")
	local function inner(x) return describe(m, x, depth+1) end
	if TypedFunction.is(v) then
		local params, ret = v:buildParRet()
		assert(rawequal(ret:getErrType(), m.type.String), "changed error contract")
		local rows = ret:waitFirstToTuple()
		assert(not params:getRepeatType())
		if H.count(rows) == 2 then
			local payload, negative
			for _, r in pairs(rows) do
				assert(#r == 2 and not r:getRepeatType())
				local tag = r:get(1):checkAtomUnion()
				if tag == m.type.True then payload = inner(r:get(2))
				elseif tag == m.type.False then negative = r:get(2):checkAtomUnion() == m.type.String end
			end
			assert(payload and negative and #params == 0)
			return {"tags", payload}
		end
		local _, r = next(rows)
		assert(H.count(rows) == 1 and not r:getRepeatType() and #params <= 1 and #r <= 1)
		if #params == 0 then return {"return", inner(r:get(1))} end
		if #r == 0 then return {"parameter", inner(params:get(1))} end
		assert(rawequal(params:get(1):checkAtomUnion(), r:get(1):checkAtomUnion()))
		return {"mixed", inner(r:get(1))}
	end
	local fields = {}
	for k, item in pairs(v:getValueDict()) do fields[k:getLiteral()] = item end
	local n = H.count(fields)
	if Struct.is(v) then
		assert(n == 1)
		return {"write", inner(fields.value)}
	end
	assert(Interface.is(v))
	if fields.next then
		local seen = {}
		fields.next:checkAtomUnion():foreach(function(atom) seen[atom] = true end)
		assert(n == 2 and H.count(seen) == 2 and seen[v] and seen[m.type.Nil])
		return {"node", inner(fields.value)}
	elseif fields.outer then
		assert(n == 2)
		return {"capture", inner(fields.inside), inner(fields.outer)}
	elseif fields.value then
		assert(n == 1)
		return {"read", inner(fields.value)}
	end
	local out = {"fields"}
	for i = 1, n do out[i+1] = inner(fields["p"..i]) end
	return out
end

local function observe(m, node, s)
	local function pack(...) return m:getSpaceManager():spacePack(node, ...) end
	local function read(t) return m:buildInterface(node, t) end
	local function apply(template, ...)
		return template:cacheCall(node, pack(...)):checkAtomUnion()
	end
	local function construct(args, instantiated)
		local t
		if #s.uses == 1 then
			local slot = s.uses[1]
			t = args[slot] or m.type[slot]
		else
			local fields = {}
			for i, slot in ipairs(s.uses) do fields["p"..i] = args[slot] or m.type[slot] end
			t = read(fields)
		end
		for _, layer in ipairs(s.layers) do
			if layer == "read" then t = read({value=t})
			elseif layer == "write" then t = m:buildStruct(node, {value=t})
			elseif layer == "return" then t = m:checkedFn():Ret(t)
			elseif layer == "parameter" then t = m:checkedFn(t):Ret()
			elseif layer == "mixed" then t = m:checkedFn(t):Ret(t)
			elseif layer == "tags" then t = m:checkedFn():Ret(m.type.True, t):Ret(m.type.False, m.type.String)
			elseif layer == "capture" then
				local outer = args[1]
				if instantiated then
					local inner = m:buildTemplate(node, function(x) return read({inside=x,outer=outer}) end)
					t = apply(inner, t)
				else
					t = read({inside=t,outer=outer})
				end
			else
				assert(layer == "node")
				local ref = m:AsyncTypeCom(node)
				local cell = read({value=t, next=m:buildOrNil(node, ref)})
				ref:setTypeAsync(node, function() return cell end)
				t = cell
			end
		end
		return t
	end
	local template = m:buildTemplate(node, function(...) return construct({...}, true) end)
	local reversed = m:buildTemplate(node, function(...)
		local original = {}
		for i = 1, select("#", ...) do original[i] = select(#s.args+1-i, ...) end
		return construct(original, true)
	end)
	local a, b = {}, {}
	for i, arg in ipairs(s.args) do a[i], b[#s.args+1-i] = m.type[arg], m.type[arg] end
	local first = apply(template, table.unpack(a))
	local manual = construct(a, false)
	local other = apply(reversed, table.unpack(b))
	local swapped = apply(template, table.unpack(b))
	local again = apply(template, table.unpack(a))
	return {
		instance=describe(m, first, 0), manual=describe(m, manual, 0),
		permuted=describe(m, other, 0), swapped=describe(m, swapped, 0), again=describe(m, again, 0),
		forward=manual:includeAll(first), reverse=first:includeAll(manual)
	}
end

local result = {}
H.withTypes(function(m, node)
	for _, s in ipairs(data.samples) do
		result[s.id] = (data.plan == "template-input" and arguments or observe)(m, node, s)
	end
end)
print(json.encode(result))
