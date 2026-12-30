-- INST-11 and INST-12. Replay supplies only a validated subset of fixed sessions.
local H = require "goal.support"
local Interface = require "thlua.type.object.Interface"
local Struct = require "thlua.type.object.Struct"
local Function = require "thlua.type.func.TypedFunction"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local function call(m, node, template, ...)
	return template:cacheCall(node, m:getSpaceManager():spacePack(node, ...))
end

local function label(m, value)
	for _, name in ipairs({"Integer", "Number", "String"}) do
		if rawequal(value, m.type[name]) then return name end
	end
	error("unrecognized payload")
end

local function fields(t)
	local result = {}
	for k, v in pairs(t:getValueDict()) do
		local name = k:getLiteral()
		assert(not result[name])
		result[name] = v:checkAtomUnion()
	end
	return result
end

local function argument(m, node, items, recursive)
	if not recursive then
		return m:buildInterface(node, {item=m.type[items[1]]})
	end
	local refs = {}
	for i in ipairs(items) do refs[i] = m:AsyncTypeCom(node) end
	for i, name in ipairs(items) do
		local t = m:buildInterface(node, {item=m.type[name], next=m:buildOrNil(node, refs[i % #items+1])})
		refs[i]:setTypeAsync(node, function() return t end)
	end
	return refs[1]:checkAtomUnion()
end

-- Close each concrete graph within a fixed budget. A period-one and
-- period-two constant chain can agree even without shared object identity.
local function inner(m, arg)
	local seen, order = {}, {}
	while not seen[arg] do
		assert(Interface.is(arg) and #order < 4)
		local row = fields(arg)
		local item = label(m, assert(row.item))
		if not row.next then
			assert(H.count(row) == 1 and #order == 0)
			return item
		end
		assert(H.count(row) == 2)
		order[#order+1] = item
		seen[arg] = #order
		local child, nilSeen
		row.next:foreach(function(t)
			if rawequal(t, m.type.Nil) then
				nilSeen = true
			else
				assert(not child)
				child = t
			end
		end)
		assert(nilSeen and child)
		arg = child
	end
	local start = seen[arg]
	-- The model contains only constant and two-step words. Check the entire
	-- finite prefix, then all pairs of positions in each candidate period.
	for period = 1, 2 do
		local position, match = 1, true
		for i=1, start-1 + period * (#order-start+1) do
			match = match and order[position] == order[(i-1)%period+1]
			position = position == #order and start or position+1
		end
		if match then return "cycle/" .. table.concat(order, "/", 1, period) end
	end
	return "other/" .. table.concat(order, "/") .. "@" .. start
end

local function readResult(m, value)
	if Interface.is(value) or Struct.is(value) then
		local row = fields(value)
		assert(H.count(row) == 1)
		return (Interface.is(value) and "read/" or "write/") .. inner(m, assert(row.value))
	end
	assert(Function.is(value))
	local args, returns = value:buildParRet()
	local rows = returns:waitFirstToTuple()
	assert(rawequal(returns:getErrType(), m.type.String) and not args:getRepeatType() and #args <= 1)
	if H.count(rows) == 2 then
		local success, failure
		for _, out in pairs(rows) do
			assert(not out:getRepeatType() and #out == 2 and #args == 0)
			local tag = out:get(1):checkAtomUnion()
			local payload = out:get(2):checkAtomUnion()
			if rawequal(tag, m.type.True) then success = inner(m, payload)
			elseif rawequal(tag, m.type.False) then failure = label(m, payload) end
		end
		return "tags/" .. assert(success) .. "/" .. assert(failure)
	end
	local _, out = next(rows)
	assert(H.count(rows) == 1 and not out:getRepeatType() and #out <= 1)
	if #args == 0 then return "return/" .. inner(m, out:get(1):checkAtomUnion()) end
	local param = inner(m, args:get(1):checkAtomUnion())
	if #out == 0 then return "input/" .. param end
	return "mixed/" .. param .. "/" .. inner(m, out:get(1):checkAtomUnion())
end

local function substitution(m, node, s, facts, trace)
	local left = argument(m, node, s.left, s.recursive)
	local right = argument(m, node, s.right, s.recursive)
	assert(not rawequal(left, right), "missing distinct-argument premise")
	local function make(t)
		if s.context == "read" then return m:buildInterface(node, {value=t}) end
		if s.context == "write" then return m:buildStruct(node, {value=t}) end
		if s.context == "input" then return m:checkedFn(t):Ret() end
		if s.context == "return" then return m:checkedFn():Ret(t) end
		if s.context == "mixed" then return m:checkedFn(t):Ret(t) end
		assert(s.context == "tags")
		return m:checkedFn():Ret(m.type.True, t):Ret(m.type.False, m.type.String)
	end
	local count = 0
	local template = m:buildTemplate(node, function(t)
		count = count+1
		return make(t)
	end)
	local a = call(m, node, template, left):checkAtomUnion()
	local b = call(m, node, template, right):checkAtomUnion()
	local direct = make(right)
	facts.arguments = {inner(m, left), inner(m, right)}
	facts.inputs = {left:includeAll(right), right:includeAll(left)}
	facts.first = readResult(m, a)
	facts.second = readResult(m, b)
	facts.direct = readResult(m, direct)
	facts.lr = a:includeAll(b)
	facts.rl = b:includeAll(a)
	facts.expansion = {b:includeAll(direct), direct:includeAll(b)}
	local again = call(m, node, template, left):checkAtomUnion()
	facts.repeatShape = readResult(m, again)
	facts.repeatQuery = {again:includeAll(b), b:includeAll(again)}
	trace.sameResult, trace.sameAfter = rawequal(a, b), rawequal(a, again)
	trace.callbacks = count
end

local function nested(m, node, s, facts, trace)
	local a, b = argument(m, node, {"Integer"}), argument(m, node, {"Integer"})
	assert(not rawequal(a, b))
	local tableKey = {[a]=m.type.Integer}
	local count, effect = 0, 0
	local inspect = m:buildTemplate(node, function(x)
		count = count+1
		if s.mode == "identity" then return rawequal(x, a) and m.type.Integer or m.type.String end
		if s.mode == "table" then return tableKey[x] or m.type.String end
		assert(s.mode == "effect")
		effect = effect+1
		return m.type.Integer
	end)
	local outer = m:buildTemplate(node, function(x)
		return m:buildInterface(node, {result=call(m, node, inspect, x)})
	end)
	facts.sameShape = inner(m, a) == "Integer" and inner(m, b) == "Integer"
	for i, x in ipairs({a, b, a}) do
		local value = call(m, node, outer, x):checkAtomUnion()
		local row = fields(value)
		assert(H.count(row) == 1)
		local result = label(m, assert(row.result))
		trace["step"..i], trace["effect"..i] = result, effect
		-- The counter affects no returned field. Do not prescribe how many
		-- times the callbacks run, or conflate equality with key identity.
		facts["step"..i] = s.mode == "effect" and result or Interface.is(value)
	end
	trace.calls = count
end

local function capture(m, node, s, facts, trace)
	local value, count, active = m.type.Integer, 0, false
	local first, read
	local gate = m:AsyncTypeCom(node)
	gate:setTypeAsync(node, function()
		if s.mode == "during" or s.mode == "afterRead" then
			assert(active and first and not m:tryResolveType(first), "missing capture barrier")
			assert((read ~= nil) == (s.mode == "afterRead"), "wrong capture phase")
			value = m.type.String
		end
		return m.type.True
	end)
	local function make(_)
		count = count+1
		active = true
		read = s.mode == "afterRead" and value or nil
		gate:checkAtomUnion()
		read = read or value
		if count == 1 then trace.firstRead = label(m, read) end
		return read
	end
	local t = m:buildTemplate(node, make)
	local function observe(key, request)
		local result = request:checkAtomUnion()
		trace[key] = label(m, result)
		if s.mode == "stable" then facts[key] = trace[key]
		else facts[key] = rawequal(m:tryResolveType(request), result) end
	end
	first = call(m, node, t, m.type.Integer)
	observe("first", first)
	assert(m:tryResolveType(first))
	if s.mode == "after" then value = m.type.String end
	observe("sameKey", call(m, node, t, m.type.Integer))
	observe("newKey", call(m, node, t, m.type.Number))
	observe("newTemplate", call(m, node, m:buildTemplate(node, make), m.type.Integer))
	observe("old", first)
	trace.calls = count
end

local function delayed(m, node, s, facts, trace)
	local wrappers = {}
	for i, name in ipairs(s.values) do
		local d = m:AsyncTypeCom(node)
		d:setTypeAsync(node, function() return m.type[name] end)
		wrappers[i] = d
	end
	local a, b = wrappers[1], wrappers[2] or wrappers[1]
	assert(rawequal(a,b) == (#s.values == 1))
	local tc, pc = 0, 0
	local t = m:buildTemplate(node, function(x)
		tc = tc+1
		return x
	end)
	local p = m:buildPfn(node, function(x)
		pc = pc+1
		return m:checkedFn(x):Ret(x)
	end)
	local function specialize(x)
		return p:noCtxCastPoly(node, m:getSpaceManager():spacePack(node, x))
	end
	local function signature(fn)
		local params, results = fn:buildParRet()
		local branches = results:waitFirstToTuple()
		local _, out = next(branches)
		assert(rawequal(results:getErrType(), m.type.String) and #params == 1 and not params:getRepeatType())
		assert(H.count(branches) == 1 and #out == 1 and not out:getRepeatType())
		return {label(m, params:get(1):checkAtomUnion()), label(m, out:get(1):checkAtomUnion())}
	end
	local left = call(m, node, t, a)
	local right = call(m, node, t, b)
	facts.unpublished = not m:tryResolveType(a) and not m:tryResolveType(b)
		and not m:tryResolveType(left) and not m:tryResolveType(right)
	local fa = specialize(a)
	local fb = specialize(b)
	facts.pair = {label(m, left:checkAtomUnion()), label(m, right:checkAtomUnion())}
	facts.firstFn, facts.secondFn = signature(fa), signature(fb)
	facts.direct = signature(specialize(m.type[s.values[1]]))
	facts.repeatFn = signature(specialize(a))
	facts.repeatType = label(m, call(m, node, t, a):checkAtomUnion())
	trace.sameFn, trace.sameRequest = rawequal(fa, fb), rawequal(left, right)
	trace.templateCalls, trace.functionCalls = tc, pc
end

-- Exercise the actual SealPolyFunction path with explicit applications.
-- Lua fragments come only from here. In particular no source is replayed.
local function sealed(s, facts, trace)
	local Case = require "thlua.TestCase"
	local uv = require "luv"
	local second = #s.values == 1 and "lua.left" or
		(s.values[2] == "String" and "let.Copy(String)" or "let.Copy(Integer)")
	local literal = s.values[2] == "String" and '"s"' or "2"
	local source = [[
(@do
	let.Copy = Template(function(T) return T end)
	lua.left = let.Copy(Integer)
	lua.right = SECOND
	let.A, let.B = lua.left, lua.right
end)
const function id@<T>(x:T):Ret(T)
	return x
end
const a = {tag=1}
function a:pair@<T>(x:T):Ret(Self, T)
	return self, x
end
const b = {tag="b", pair=a.pair}
const one = id@<A>(1)
const two = id@<B>(LITERAL)
const three = id@<Integer>(3)
const p, u = a:pair@<A>(1)
const q, v = b:pair@<B>(LITERAL)
const r, w = a:pair@<B>(LITERAL)
const h, z = a:pair@<Integer>(3)
(@do
	lua.receivers = {$a,$b}
	lua.results = {$one,$two,$three}
	lua.owners = {$p,$q,$r,$h}
	lua.payloads = {$u,$v,$w,$z}
	lua.fn, lua.method = $id, $a.pair
end)
]]
	source = source:gsub("SECOND", second):gsub("LITERAL", literal)
	local runtime = Case.new(source):getRuntime()
	local ready, failure
	runtime:promiseMain("[test]"):next(function() ready = true end,
		function(reason) failure = tostring(reason) end):forget()
	uv.run()
	assert(ready and not runtime:isReadyFail(), failure or "sealed program did not finish")
	local diagnostics = json.array({})
	for fileName, list in pairs(runtime:getAllDiagnostic()) do
		for _, d in ipairs(list) do
			diagnostics[#diagnostics+1] = {file=fileName, line=d.node.l, column=d.node.c,
				message=d.msg, severity=d.severity}
		end
	end
	facts.diagnostics = diagnostics
	local g, m = runtime:getSpaceManager().spaceG, runtime:getTypeManager()
	assert(g.left and g.right and rawequal(g.left, g.right) == (#s.values == 1),
		"missing wrapper premise")
	trace.sameWrapper = rawequal(g.left, g.right)
	assert(#g.receivers == 2 and not rawequal(g.receivers[1], g.receivers[2]))
	local function name(t)
		for i, receiver in ipairs(g.receivers) do
			if rawequal(receiver, t) then return i == 1 and "a" or "b" end
		end
		return label(m, t)
	end
	for _, stage in ipairs({"results", "owners", "payloads"}) do
		facts[stage] = json.array({})
		for i, t in ipairs(g[stage]) do facts[stage][i] = name(t) end
	end
	-- Read the published instances. Deduplicate identical signatures, without
	-- assuming the same number of entries or re-invoking makeFn.
	for _, key in ipairs({"fn", "method"}) do
		local signatures, seen = json.array({}), {}
		local length = key == "fn" and 1 or 2
		trace[key] = H.count(g[key]._fnDict)
		for _, fn in pairs(g[key]._fnDict) do
			assert(fn._lateBuildEvent:isWaken())
			local args, results = assert(fn._typeFn):buildParRet()
			local rows = results:waitFirstToTuple()
			local _, out = next(rows)
			assert(H.count(rows) == 1 and #args == length and #out == length)
			assert(not args:getRepeatType() and not out:getRepeatType())
			local parts = {}
			for i=1, length do
				parts[#parts+1] = name(args:get(i):checkAtomUnion())
				parts[#parts+1] = name(out:get(i):checkAtomUnion())
			end
			local shape = table.concat(parts, "/")
			if not seen[shape] then signatures[#signatures+1] = shape end
			seen[shape] = true
		end
		table.sort(signatures)
		facts[key] = signatures
	end
end

local rows = {}
local function observe(m, node, s)
	local row = {facts={}, trace={}}
	if s.kind == "sealed" then sealed(s, row.facts, row.trace)
	else
		local check = assert(({substitution=substitution, nested=nested, capture=capture,
			delayed=delayed})[s.kind])
		check(m, node, s, row.facts, row.trace)
	end
	rows[s.id] = row
end

if input.plan == "equivalent-arguments" then
	H.withTypes(function(m, node)
		for _, sample in ipairs(input.samples) do observe(m, node, sample) end
	end)
else
	for _, sample in ipairs(input.samples) do
		if sample.kind == "sealed" then observe(nil, nil, sample)
		else H.withTypes(function(m, node) observe(m, node, sample) end) end
	end
end
print(json.encode(rows))
