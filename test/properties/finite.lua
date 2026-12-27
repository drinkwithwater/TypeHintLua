-- Emit observations only. Both the finite value sets and all expectations live in Python.
local H = require "goal.support"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local rows, pairsOut = {}, {}
H.withTypes(function(m)
	local T = m.type
	-- Never use numeric Lua keys here: 1 and 1.0 would index the same entry.
	local atoms = {
		["nil"]=T.Nil, ["false"]=T.False, ["true"]=T.True,
		["int:0"]=m:Literal(0), ["int:1"]=m:Literal(1), ["int:-1"]=m:Literal(-1),
		["float:1.0"]=m:Literal(1.0), ["float:2.5"]=m:Literal(2.5),
		["str:"]=m:Literal(""), ["str:1"]=m:Literal("1"), ["str:a"]=m:Literal("a"),
		Never=T.Never, Integer=T.Integer, Number=T.Number, String=T.String,
		Truth=T.Truth, Any=m:resolveType(T.Any), Boolean=m:resolveType(T.Boolean),
	}
	local names = {[T.Nil]="nil", [T.Integer]="Integer", [T.Number]="Number",
		[T.String]="String", [T.Truth]="Truth"}
	local function label(atom)
		if names[atom] then return names[atom] end
		local value = atom:getLiteral()
		if type(value) == "boolean" then return tostring(value) end
		if type(value) == "string" then return "str:" .. value end
		if math.type(value) == "integer" then return "int:" .. value end
		assert(math.type(value) == "float")
		return "float:" .. tostring(value)
	end

	-- Inspect actual atoms, including duplicates. Do not derive the members by asking
	-- includeAll or by consulting the input expression.
	local function members(t)
		if not t then return "unrepresentable" end
		local list = {}
		t:foreach(function(atom) list[#list + 1] = label(atom) end)
		table.sort(list)
		return table.concat(list, "|")
	end

	local function build(expr)
		if type(expr) == "string" then return assert(atoms[expr]) end
		local args = {}
		for i, child in ipairs(expr) do args[i] = build(child) end
		return m:unionReady(table.unpack(args))
	end

	-- Flatten the original input in reverse order. If normalization dropped a
	-- member, reconstructing from t:foreach would silently drop it here too.
	local function rebuild(expr, result)
		if type(expr) == "string" then
			local atom = atoms[expr]
			return m:checkedUnion(result, atom, atom)
		end
		for i = #expr, 1, -1 do result = rebuild(expr[i], result) end
		return result
	end

	local values, rebuilt, domain, projections = {}, {}, {}, {}
	for i, expr in ipairs(input.expressions) do
		local t = build(expr)
		values[i], domain[t] = t, true
		local alternate = rebuild(expr, T.Never)
		rebuilt[i] = alternate
		local yes, no, nonnil = t:trueType(), t:falseType(), t:notnilType()
		if input.cross then projections[i] = {yes, no, nonnil} end
		rows[i] = {
			members=members(t), truthy=members(yes), falsy=members(no),
			notnil=members(nonnil), nilable=t:isNilable(), empty=t:isNever(),
			rebuilt=members(alternate), interned=rawequal(t, alternate),
		}
	end
	-- Check the actual result objects, once every source is in the domain.
	for i, p in ipairs(projections) do
		rows[i].projectionsClosed = domain[p[1]] == true and domain[p[2]] == true and domain[p[3]] == true
	end

	local function observe(i, j)
		local a, b = values[i], values[j]
		local join = m:unionReady(a, b)
		local result = m:intersectReady(a, b)
		local meet = result:getType()
		local row = {
			identity=rawequal(a, b), equivalent=H.equivalent(a, b),
			subtype=b:includeAll(a), overlap=a:intersectSome(b),
			join=members(join), meet=members(meet), kind=result:getKind(),
			substitutedJoin=members(m:checkedUnion(rebuilt[i], b)),
			substitutedMeet=members(rebuilt[i]:intersectResult(b):getType()),
		}
		if input.exhaustive then
			-- Only these finite, interned results can be composed by table lookup.
			row.closed = domain[join] == true and domain[meet] == true
		end
		pairsOut[#pairsOut + 1] = row
	end
	if input.exhaustive then
		for i = 1, #values do
			for j = 1, #values do observe(i, j) end
		end
	else
		for i = 1, #values, 2 do
			observe(i, i + 1)
			observe(i + 1, i)
		end
	end
end)
print(json.encode({unary=rows, binary=pairsOut}))
