-- INST-07. Templates and manually tied records are built on separate paths.
local H = require "goal.support"
local Interface = require "thlua.type.object.Interface"
local Struct = require "thlua.type.object.Struct"
local Function = require "thlua.type.func.TypedFunction"
local Exception = require "thlua.Exception"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local data = assert(json.decode(file:read("a")))
file:close()

-- The limits live in this trusted script. A replay cannot raise them.
local LIMIT = 4
local function call(m, node, template, ...)
	return template:cacheCall(node, m:getSpaceManager():spacePack(node, ...))
end

local function fields(record)
	local result = {}
	for key, t in pairs(record:getValueDict()) do
		local name = key:getLiteral()
		assert(not result[name])
		result[name] = t:checkAtomUnion()
	end
	return result
end

local function label(m, t)
	for _, name in ipairs({"Integer", "Number", "String"}) do
		if rawequal(t, m.type[name]) then return name end
	end
	error("unknown instance payload")
end

local function edge(m, value)
	local child, absent
	value:foreach(function(atom)
		if rawequal(atom, m.type.Nil) then
			assert(not absent)
			absent = true
		else
			assert(not child)
			child = atom
		end
	end)
	assert(absent and child)
	return child
end

local function readCycle(m, record)
	local ids, names = {}, json.array({})
	local shape
	while not ids[record] do
		assert(#names < LIMIT, "unexpected extra instance nodes")
		ids[record] = #names + 1
		local row = fields(record)
		assert(H.count(row) == 2)
		names[#names+1] = label(m, row.value)
		local kind
		if row.next then
			kind = Struct.is(record) and "cell" or "node"
			assert(Struct.is(record) or Interface.is(record))
			record = edge(m, row.next)
		else
			assert(Interface.is(record) and Function.is(row.apply))
			local params, returns = row.apply:buildParRet()
			local branches = returns:waitFirstToTuple()
			local _, result = next(branches)
			assert(H.count(branches) == 1 and rawequal(returns:getErrType(), m.type.String))
			assert(not params:getRepeatType() and not result:getRepeatType())
			assert(#params <= 1 and #result <= 1)
			local arg = #params == 1 and params:get(1):checkAtomUnion()
			local ret = #result == 1 and result:get(1):checkAtomUnion()
			if arg and ret then assert(rawequal(arg, ret)) end
			kind = arg and (ret and "mixed" or "param") or "ret"
			record = assert(arg or ret)
		end
		assert(not shape or shape == kind)
		shape = kind
	end
	return {values=names, shape=shape, back=ids[record]}
end

-- A fixed body that can ask for itself, possibly with swapped arguments.
local function finite(m, node, sample)
	local template, count = nil, 0
	local function guard()
		count = count + 1
		assert(count <= LIMIT, "recursive callback budget")
	end
	local function request(...)
		return call(m, node, template, ...)
	end
	local kind = sample.kind
	if kind == "flip" then
		template = m:buildTemplate(node, function(a, b)
			guard()
			return m:buildInterface(node, {value=a, next=m:buildOrNil(node, request(b, a))})
		end)
	else
		template = m:buildTemplate(node, function(t)
			guard()
			local nextRef = request(t)
			if kind == "node" then
				return m:buildInterface(node, {value=t, next=m:buildOrNil(node, nextRef)})
			elseif kind == "cell" then
				return m:buildStruct(node, {value=t, next=m:buildOrNil(node, nextRef)})
			end
			local fn
			if kind == "param" then fn = m:checkedFn(nextRef):Ret()
			elseif kind == "ret" then fn = m:checkedFn():Ret(nextRef)
			else
				assert(kind == "mixed")
				fn = m:checkedFn(nextRef):Ret(nextRef)
			end
			return m:buildInterface(node, {value=t, apply=fn})
		end)
	end
	local args = {}
	for i, name in ipairs(sample.args) do args[i] = assert(m.type[name]) end
	local function instantiate()
		return request(table.unpack(args)):checkAtomUnion()
	end
	return instantiate, function() return count end
end

-- No TemplateCom here. The target uses explicit placeholders and edges.
local function expansion(m, node, sample)
	local refs = {}
	for i in ipairs(sample.expansion) do refs[i] = m:AsyncTypeCom(node) end
	for i, name in ipairs(sample.expansion) do
		local child = refs[i < #refs and i+1 or sample.back or 1]
		local kind = sample.shape or sample.kind
		local row = {value=assert(m.type[name])}
		if kind == "node" or kind == "flip" or kind == "cell" then
			row.next = m:buildOrNil(node, child)
		else
			local fn = kind == "ret" and m:checkedFn() or m:checkedFn(child)
			row.apply = kind == "param" and fn:Ret() or fn:Ret(child)
		end
		local make = kind == "cell" and m.buildStruct or m.buildInterface
		local obj = make(m, node, row)
		refs[i]:setTypeAsync(node, function() return obj end)
	end
	return refs[1]:checkAtomUnion()
end

local function tagged(m, t)
	local fn = m:checkedFn(m.type.Boolean):Ret(m.type.True, t):Ret(m.type.False, m.type.String)
	local branches = fn:getRetTuples():waitFirstToTuple()
	local seen = {}
	for _, tuple in pairs(branches) do
		assert(#tuple == 2 and not tuple:getRepeatType())
		local tag, item = tuple:get(1):checkAtomUnion(), tuple:get(2):checkAtomUnion()
		assert(tag == m.type.True or tag == m.type.False)
		assert(not seen[tag] and rawequal(item, tag == m.type.True and t or m.type.String))
		seen[tag] = true
	end
	assert(seen[m.type.True] and seen[m.type.False])
	return fn
end

local function compare(m, node, sample)
	local instantiate, count = finite(m, node, sample)
	local actual = instantiate()
	local plain = expansion(m, node, sample)
	local facts = {instance=readCycle(m, actual), expansion=readCycle(m, plain)}
	facts.forward = plain:includeAll(actual)
	facts.reverse = actual:includeAll(plain)
	local a, b = tagged(m, actual), tagged(m, plain)
	facts.tagged = {forward=b:includeAll(a), reverse=a:includeAll(b)}
	local again = instantiate()
	facts.repeatQuery = {reverse=again:includeAll(plain), forward=plain:includeAll(again)}
	facts.reuse = {callbacks=count(), same=rawequal(actual, again)}
	return facts
end

local function immediate()
	local manager, root
	local callbacks = 0
	local ok, err = pcall(H.withTypes, function(m, node)
		manager = m
		local bad
		bad = m:buildTemplate(node, function(t)
			callbacks = callbacks + 1
			assert(callbacks <= LIMIT, "immediate callback budget")
			return call(m, node, bad, t)
		end)
		root = call(m, node, bad, m.type.Integer)
		root:checkAtomUnion()
	end)
	if not ok then assert(Exception.is(err) and err.msg == "recursive build type", tostring(err)) end
	assert(root and callbacks > 0)
	return {outcome=ok and "returned" or err.msg, callbacks=callbacks,
		unpublished=not manager:tryResolveType(root) and not root._listBuildEvent:isWaken()}
end

-- Observe only a bounded prefix. Do not submit an unbounded job and rely
-- on a timeout. The final callback does not request another successor.
local function prefix(m, node, sample)
	assert(sample.bound == LIMIT)
	local outer, transforms, keys, wrappers = 0, 0, {}, {}
	local helper = m:buildTemplate(node, function(t)
		transforms = transforms + 1
		assert(transforms < LIMIT, "transform callback budget")
		if sample.kind == "identity" then return t end
		assert(sample.kind == "box")
		return m:buildInterface(node, {item=t})
	end)
	local chain
	chain = m:buildTemplate(node, function(t)
		outer = outer + 1
		assert(outer <= LIMIT, "prefix callback budget")
		keys[t] = true
		local row = {value=t}
		if outer < LIMIT then
			local wrapped = call(m, node, helper, t)
			wrappers[wrapped] = true
			row.next = m:buildOrNil(node, call(m, node, chain, wrapped))
		end
		return m:buildInterface(node, row)
	end)
	local current = call(m, node, chain, m.type.Integer):checkAtomUnion()
	local depths, visited = json.array({}), {}
	local stop
	for i = 1, LIMIT do
		assert(Interface.is(current))
		visited[current] = true
		local row = fields(current)
		local value, depth = row.value, 0
		while not rawequal(value, m.type.Integer) do
			assert(depth < LIMIT - 1 and Interface.is(value))
			local item = fields(value)
			assert(H.count(item) == 1 and item.item)
			depth, value = depth + 1, item.item
		end
		depths[i] = depth
		if not row.next then
			assert(H.count(row) == 1 and i == LIMIT)
			stop = "limit"
		else
			assert(H.count(row) == 2)
			current = edge(m, row.next)
			if visited[current] then stop = "backedge" end
		end
	end
	return {depths=depths, trace={stop=assert(stop), nodes=H.count(visited), arguments=H.count(keys),
		wrappers=H.count(wrappers), callbacks=outer, transforms=transforms}}
end

-- INST-15/17. Follow the actual template requests. The independent expansion
-- above only sees explicit fields and the index of the closing edge.
local function orbit(m, node, s)
	local templates, callbacks = {}, 0
	local function define(index)
		templates[index] = m:buildTemplate(node, function(...)
			callbacks = callbacks + 1
			assert(callbacks <= 2*LIMIT, "instance callback budget")
			local args = {...}
			local payload, child = args[1]
			if s.kind == "mutual" then
				if index == 2 then payload = m.type.String end
				child = call(m, node, templates[3-index], args[1])
			elseif s.kind == "settle" then
				child = call(m, node, templates[1], m.type.Integer)
			else
				assert(s.kind == "rotate" and #args <= LIMIT)
				local head = table.remove(args, 1)
				args[#args+1] = head
				child = call(m, node, templates[1], table.unpack(args))
			end
			local row = {value=payload}
			if s.shape == "cell" or s.shape == "node" then
				row.next = m:buildOrNil(node, child)
			elseif s.shape == "ret" then row.apply = m:checkedFn():Ret(child)
			elseif s.shape == "param" then row.apply = m:checkedFn(child):Ret()
			else
				assert(s.shape == "mixed")
				row.apply = m:checkedFn(child):Ret(child)
			end
			if s.shape == "cell" then return m:buildStruct(node, row) end
			return m:buildInterface(node, row)
		end)
	end
	define(1)
	if s.kind == "mutual" then define(2) end
	local args = {}
	for i, name in ipairs(s.args) do args[i] = assert(m.type[name]) end
	local function instantiate()
		return call(m, node, templates[1], table.unpack(args)):checkAtomUnion()
	end
	local a, b
	if s.manualFirst then b = expansion(m, node, s) end
	a = instantiate()
	if not b then b = expansion(m, node, s) end
	local function query(x, y, reverse)
		local answer = {}
		if reverse then answer.reverse = x:includeAll(y) end
		answer.forward = y:includeAll(x)
		if not reverse then answer.reverse = x:includeAll(y) end
		return answer
	end
	local facts = {instance=readCycle(m, a), expansion=readCycle(m, b)}
	facts.first = query(a, b, s.reverse)
	facts.tagged = query(tagged(m, a), tagged(m, b), not s.reverse)
	local again = instantiate()
	facts.repeated = readCycle(m, again)
	facts.warm = query(again, b, not s.reverse)
	return {facts=facts, trace={callbacks=callbacks, same=rawequal(a, again)}}
end

local function instantPair(mixed)
	local root, manager, count = nil, nil, 0
	local ok, err = pcall(H.withTypes, function(m, node)
		manager = m
		local a, b
		a = m:buildTemplate(node, function(t)
			count = count + 1
			assert(count <= LIMIT)
			local dependency = call(m, node, b, t)
			if mixed then
				local edge = call(m, node, a, t)
				local valid = m:buildInterface(node, {value=t, next=m:buildOrNil(node, edge)})
				return m:checkedUnion(valid, dependency)
			end
			return dependency
		end)
		b = m:buildTemplate(node, function(t)
			count = count + 1
			assert(count <= LIMIT)
			return call(m, node, a, t)
		end)
		root = call(m, node, a, m.type.Integer)
		root:checkAtomUnion()
	end)
	assert(root and count > 0)
	if not ok then assert(Exception.is(err) and err.msg == "recursive build type", tostring(err)) end
	return {facts={outcome=ok and "returned" or err.msg,
		unpublished=not manager:tryResolveType(root) and not root._listBuildEvent:isWaken()},
		trace={callbacks=count}}
end

-- The phase is an explicit argument, independent of scheduling or callback
-- count. Stop constructing before the boundary. Never trust a replay limit.
local function bounded(m, node, kind, limit)
	assert(limit == 3 or limit == 6)
	local chain, count = nil, 0
	local identity = m:buildTemplate(node, function(t) return t end)
	local box = m:buildTemplate(node, function(t) return m:buildInterface(node, {item=t}) end)
	chain = m:buildTemplate(node, function(t, phase)
		count = count + 1
		assert(count <= limit)
		local step = phase:getLiteral()
		local row = {value=t}
		if step < limit then
			local grow = kind == "grow" or kind == "late" and step >= 3
				or kind == "plateau" and step <= 2
			local wrapped = call(m, node, grow and box or identity, t)
			row.next = m:buildOrNil(node, call(m, node, chain, wrapped, m:Literal(step+1)))
		end
		return m:buildInterface(node, row)
	end)
	local cur = call(m, node, chain, m.type.Integer, m:Literal(1)):checkAtomUnion()
	local depths = json.array({})
	for i = 1, limit do
		local record = fields(cur)
		local depth, value = 0, record.value
		while not rawequal(value, m.type.Integer) do
			assert(depth < limit-1 and Interface.is(value))
			local inner = fields(value)
			assert(H.count(inner) == 1 and inner.item)
			depth, value = depth+1, inner.item
		end
		depths[i] = depth
		if i < limit then cur = edge(m, record.next) else assert(not record.next) end
	end
	return depths, count
end

local results = {}
for _, sample in ipairs(data.samples) do
	if sample.kind == "blocked" then
		results[sample.id] = instantPair(sample.mixed)
	elseif sample.kind == "prefix" then
		local row = {facts={}, trace={}}
		H.withTypes(function(m, node)
			row.facts.short, row.trace.short = bounded(m, node, sample.transform, 3)
		end)
		H.withTypes(function(m, node)
			row.facts.long, row.trace.long = bounded(m, node, sample.transform, 6)
		end)
		results[sample.id] = row
	elseif sample.kind == "bad" then
		results[sample.id] = immediate()
	else
		H.withTypes(function(m, node)
			if sample.shape then
				results[sample.id] = orbit(m, node, sample)
			elseif sample.kind == "identity" or sample.kind == "box" then
				results[sample.id] = prefix(m, node, sample)
			else
				results[sample.id] = compare(m, node, sample)
			end
		end)
	end
end
print(json.encode(results))
