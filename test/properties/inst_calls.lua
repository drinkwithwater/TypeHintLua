-- Query the checker on a real method declaration. All source fragments below
-- are trusted constants. The input only chooses a finite call history.
local Case = require "thlua.TestCase"
local json = require "thlua.server.json"
local uv = require "luv"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local prefix = [[
const a = {tag=1}
function a:echo@<T>(value:T):Ret(Self, T)
	(@do
		lua.bodies = lua.bodies or {}
		lua.table.insert(lua.bodies, {Self, $self, T, $value})
	end)
	return self, value
end
const b = {tag="b", echo=a.echo}
(@do
	lua.left, lua.right = $a, $b
	lua.f, lua.g = $a.echo, $b.echo
	lua.calls = {}
end)
]]

local function program(sample)
	local parts = {prefix}
	for i, call in ipairs(sample.calls) do
		local owner = assert(({a="a", b="b"})[call.receiver])
		local name, arg = table.unpack(assert(({Integer={"Integer", "7"}, String={"String", '"s"'}})[call.arg]))
		local expr
		if call.syntax == "colon" then
			expr = owner .. ":echo@<" .. name .. ">(" .. arg .. ")"
		else
			assert(call.syntax == "dot")
			-- Use the same lookup expression even when b receives the call.
			expr = "a.echo@<$" .. owner .. ", " .. name .. ">(" .. owner .. ", " .. arg .. ")"
		end
		local x, y = "owner" .. i, "value" .. i
		parts[#parts+1] = "const " .. x .. ", " .. y .. " = " .. expr
		parts[#parts+1] = "(@do lua.calls[" .. i .. "] = {$" .. x .. ", $" .. y .. "} end)"
	end
	return table.concat(parts, "\n")
end

local function keys(set)
	local result = json.array({})
	for key in pairs(set) do result[#result+1] = key end
	table.sort(result)
	return result
end

local function observe(sample)
	local runtime = Case.new(program(sample)):getRuntime()
	local ready, failure
	runtime:promiseMain("[test]"):next(function()
		ready = true
	end, function(reason)
		failure = tostring(reason)
	end):forget()
	uv.run()
	assert(ready and not runtime:isReadyFail(), failure or "method check did not complete")
	local facts = {diagnostics = json.array({})}
	for fileName, list in pairs(runtime:getAllDiagnostic()) do
		for _, d in ipairs(list) do
			facts.diagnostics[#facts.diagnostics+1] = {file=fileName, line=d.node.l, column=d.node.c,
				message=d.msg, severity=d.severity}
		end
	end
	local g = runtime:getSpaceManager().spaceG
	local types = runtime:getTypeManager().type
	assert(g.left and g.right and g.f and g.g and g.bodies and g.calls, "missing method observation")
	facts.receivers = not rawequal(g.left, g.right) and rawequal(g.f, g.g)
	local function label(t)
		assert(t, "missing type")
		if rawequal(t, g.left) then return "a" end
		if rawequal(t, g.right) then return "b" end
		if rawequal(t, types.Integer) then return "Integer" end
		if rawequal(t, types.String) then return "String" end
		return "other"
	end

	local bodies, signatures = {}, {}
	for _, row in ipairs(g.bodies) do
		local k = table.concat({label(row[1]), label(row[2]), label(row[3]), label(row[4])}, "/")
		bodies[k] = true
	end
	-- Read completed instances. Do not call makeFn or use the expected cache
	-- key: either would hide wrong argument selection by the original calls.
	for _, instance in pairs(g.f._fnDict) do
		assert(instance._lateBuildEvent:isWaken(), "method body still pending")
		local params, ret = assert(instance._typeFn):buildParRet()
		assert(#params == 2 and not params:getRepeatType())
		local n = 0
		for _, out in pairs(ret:waitFirstToTuple()) do
			n = n + 1
			assert(#out == 2 and not out:getRepeatType())
			local k = table.concat({label(params:get(1)), label(out:get(1)),
				label(params:get(2)), label(out:get(2))}, "/")
			signatures[k] = true
		end
		assert(n == 1, "expected one fixed return")
	end
	facts.bodies, facts.signatures = keys(bodies), keys(signatures)
	assert(#g.calls == #sample.calls and #g.calls == 8)
	for i, row in ipairs(g.calls) do
		local stage = (i <= 4 and "first" or "repeat") .. ((i-1) % 4 + 1)
		facts[stage] = {label(row[1]), label(row[2])}
	end
	return facts
end

local rows = {}
for _, sample in ipairs(input.samples) do rows[sample.id] = observe(sample) end
print(json.encode(rows))
