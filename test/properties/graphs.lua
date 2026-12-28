-- Build real recursive records. The Python model owns the expected relations.
local H = require "goal.support"
local Interface = require "thlua.type.object.Interface"
local Struct = require "thlua.type.object.Struct"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local function build(m, node, spec)
	local refs, objects = {}, {}
	for i in ipairs(spec.nodes) do refs[i] = m:AsyncTypeCom(node) end
	local make = spec.kind == "Interface" and m.buildInterface or m.buildStruct
	for i, part in ipairs(spec.nodes) do
		local edge = assert(refs[part.next])
		local fields = {
			value = assert(m.type[part.value]),
			next = part.optional and m:buildOrNil(node, edge) or edge,
		}
		if part.fork then fields.fork = assert(refs[part.fork]) end
		local object = make(m, node, fields)
		objects[i] = object
		refs[i]:setTypeAsync(node, function() return object end)
	end
	return {objects = objects, root = assert(objects[spec.root])}
end

-- Number the actual objects locally, without recursively printing a cycle or
-- comparing them with the very relation under test. Read every published edge.
local function describe(m, graph)
	local ids, nodes = {}, json.array({})
	for i, object in ipairs(graph.objects) do
		assert(not ids[object], "graph nodes unexpectedly share one identity")
		ids[object] = i
	end
	local kind
	for i, object in ipairs(graph.objects) do
		local current = Interface.is(object) and "Interface" or Struct.is(object) and "Struct"
		assert(current and (not kind or kind == current), "unexpected graph node kind")
		kind = current
		local part = {}
		for key, field in pairs(object:getValueDict()) do
			local name = key:getLiteral()
			local value = field:checkAtomUnion()
			if name == "value" then
				for _, tag in ipairs({"Integer", "Number", "String"}) do
					if rawequal(value, m.type[tag]) then part.value = tag end
				end
			else
				assert(name == "next" or name == "fork", "unexpected graph edge")
				local optional = false
				value:foreach(function(atom)
					if rawequal(atom, m.type.Nil) then
						assert(name == "next", "unexpected nullable fork")
						optional = true
					else
						assert(not part[name], "ambiguous graph edge")
						part[name] = assert(ids[atom], "graph edge outside its component")
					end
				end)
				assert(part[name], "no graph edge target")
				if name == "next" then part.optional = optional end
			end
		end
		assert(part.value and part.next, "missing value or next field")
		nodes[i] = part
	end
	return {kind = kind, root = ids[graph.root], nodes = nodes}
end

local function wrap(m, name, root)
	if name == "param" then return m:checkedFn(root):Ret() end
	if name == "ret" then return m:checkedFn():Ret(root) end
	if name == "dots" then return m:checkedFn():RetDots(root) end
	assert(name == "tagged", "unknown graph wrapper")
	return m:checkedFn():Ret(m.type.True, root):Ret(m.type.False, m.type.String)
end

local function operand(pair, value)
	if rawequal(value, pair.left.root) then return "left" end
	if rawequal(value, pair.right.root) then return "right" end
	error("unexpected result outside the two graph roots")
end

local function intersection(m, pair, result)
	local kind, value = result:getKind(), result:getType()
	assert(result:isEmpty() == (kind == "empty"), "inconsistent isEmpty")
	if kind == "empty" then
		assert(rawequal(value, m.type.Never), "invalid empty intersection")
		return "Never"
	elseif kind == "overlap" then
		assert(value == false, "invalid overlap intersection")
		return "false"
	end
	assert(kind == "exact" and value and not value:isNever(), "invalid exact intersection")
	return operand(pair, value)
end

local function observe(m, node, sample, plan)
	local pair = {}
	for _, side in ipairs(plan.create) do pair[side] = build(m, node, sample[side]) end
	local l, r = pair.left.root, pair.right.root
	local row = {
		left = describe(m, pair.left),
		right = describe(m, pair.right),
		same = rawequal(l, r),
		cold = m:attachPairRelation(l, r, false) or "absent",
		queries = json.array({}),
	}
	for i, direction in ipairs(plan.query) do
		local a, b = pair.left, pair.right
		if direction == "rl" then a, b = b, a else assert(direction == "lr") end
		local q = {direction = direction}
		if plan.first == "overlap" then
			q.overlap = a.root:intersectSome(b.root)
			row.first = "overlap"
			q.include = a.root:includeAll(b.root)
		else
			q.include = a.root:includeAll(b.root)
			row.first = "include"
			q.overlap = a.root:intersectSome(b.root)
		end
		q.cache = m:attachPairRelation(a.root, b.root, false) or "absent"
		local result = a.root:intersectResult(b.root)
		q.kind = result:getKind()
		q.payload = intersection(m, pair, result)
		if sample.wrap ~= "record" then
			if i == 1 then
				for _, side in ipairs(plan.create) do
					pair[side].fn = wrap(m, sample.wrap, pair[side].root)
				end
			end
			q.fn = a.fn:includeAll(b.fn)
		end
		row.queries[i] = q
	end
	if sample.union then
		row.union = json.array({})
		m:checkedUnion(l, r):foreach(function(atom)
			row.union[#row.union + 1] = operand(pair, atom)
		end)
		table.sort(row.union)
	end
	return row
end

local result = json.array({})
for i, plan in ipairs(input.sessions) do
	H.withTypes(function(m, node)
		local row = {}
		for _, sample in ipairs(input.samples) do
			row[sample.id] = observe(m, node, sample, plan)
		end
		result[i] = row
	end)
end
print(json.encode(result))
