-- Two separate questions: whole assignments and pointwise instance obligations.
-- Source text is constructed only from these declared forms, never from replay text.
local Case = require "thlua.TestCase"
local Interface = require "thlua.type.object.Interface"
local Struct = require "thlua.type.object.Struct"
local json = require "thlua.server.json"
local uv = require "luv"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local function check(source)
	local rt = Case.new(source):getRuntime()
	local ready, failure
	rt:promiseMain("[test]"):next(function()
		ready = true
	end, function(reason)
		failure = tostring(reason)
	end):forget()
	uv.run()
	assert(ready and not rt:isReadyFail(), failure or "incomplete universal check")
	local diagnostics = json.array({})
	for name, list in pairs(rt:getAllDiagnostic()) do
		for _, d in ipairs(list) do
			assert(name == "[test]", "diagnostic outside the sample")
			diagnostics[#diagnostics+1] = {file=name, line=d.node.l, column=d.node.c,
				severity=d.severity, message=d.msg:match("^%s*(.-)%s*$")}
		end
	end
	return rt, rt:getSpaceManager().spaceG, diagnostics
end

local atoms = {"Integer", "Number", "String", "Boolean"}
local function label(m, t)
	t = t:checkAtomUnion()
	for _, k in ipairs(atoms) do
		if rawequal(t, m.type[k]:checkAtomUnion()) then return k end
	end
	assert(Interface.is(t) or Struct.is(t), "unexpected result")
	local fields = t:getValueDict()
	local key, value = next(fields)
	assert(key:getLiteral() == "item" and not next(fields, key))
	return (Interface.is(t) and "read/" or "write/") .. label(m, value)
end

local function signature(m, fn)
	local params, ret = fn:buildParRet()
	assert(not params:getRepeatType() and rawequal(ret:getErrType(), m.type.String))
	local branches = ret:waitFirstToTuple()
	local key, tuple = next(branches)
	assert(key and not next(branches, key) and #tuple == 1 and not tuple:getRepeatType())
	local types = json.array({})
	for i = 1, #params do types[i] = label(m, params:get(i)) end
	return {params=types, result=label(m, tuple:get(1))}
end

local forms = {
	id = "Pfn(function(T) return Fn(T):Ret(T) end)",
	renamed = "Pfn(function(U) return Fn(U):Ret(U) end)",
	wide = "Pfn(function(T) return Fn(Number,T):Ret(T) end)",
	narrow = "Pfn(function(T) return Fn(Integer,T):Ret(T) end)",
	first = "Pfn(function(A,B) return Fn(A,B):Ret(A) end)",
	second = "Pfn(function(A,B) return Fn(A,B):Ret(B) end)",
	readI = "Pfn(function(T) return Fn(T):Ret(Interface {item=Integer}) end)",
	readN = "Pfn(function(T) return Fn(T):Ret(Interface {item=Number}) end)",
	writeI = "Pfn(function(T) return Fn(T):Ret(Struct {item=Integer}) end)",
	writeN = "Pfn(function(T) return Fn(T):Ret(Struct {item=Number}) end)",
}
local function family(sample)
	local source = "(@let.L = " .. assert(forms[sample.left]) .. ")\n"
		.. "(@let.R = " .. (sample.alias and "let.L" or assert(forms[sample.right])) .. ")\n"
		.. [[const function compare(x:L, y:R)
	(@do lua.left, lua.right = $x, $y end)
	const a:R = x
	const b:L = y
end
]]
	local rt, g, diagnostics = check(source)
	local left, right = assert(g.left), assert(g.right)
	local function whole()
		return {toRight=not not right:includeAll(left), toLeft=not not left:includeAll(right)}
	end
	local trace = {assignment=diagnostics, before=whole(), same=rawequal(left, right)}
	local facts = {}
	local m, node = rt:getTypeManager(), rt:getRootNode()
	local schedule = rt:getScheduleManager()
	local done, why
	schedule:newHintTask(node):runAsync(function()
		done, why = xpcall(function()
			for i, args in ipairs(sample.arguments) do
				local types = {}
				for j, name in ipairs(args) do types[j] = assert(m.type[name]) end
				local function specialize(f)
					return f:noCtxCastPoly(node, m:getSpaceManager():spacePack(node, table.unpack(types)))
				end
				local a, b = specialize(left), specialize(right)
				local key = "p" .. i
				facts[key .. "/left"] = signature(m, a)
				facts[key .. "/right"] = signature(m, b)
				facts[key .. "/toRight"] = not not b:includeAll(a)
				facts[key .. "/toLeft"] = not not a:includeAll(b)
			end
		end, debug.traceback)
	end)
	schedule:lateSchedule()
	assert(done, why or "instance comparison not completed")
	trace.after = whole()
	return {facts=facts, trace=trace}
end

local fixed = [[const function fixed@<T>():Ret(T)
	(@do lua.table.insert(lua.bodies, T) end)
	return 1
end
]]
local choose = [[const function choose@<T>(ok:Boolean):Ret(T)
	(@do lua.table.insert(lua.bodies, T) end)
	if ok then
		return 1
	end
	return "word"
end
]]
local function history(sample)
	local split = sample.body == "choose"
	local name = split and "choose" or "fixed"
	local source = {split and choose or fixed, "(@do lua.bodies = {} end)"}
	if sample.mode == "alias" then
		source[#source+1] = "const alias = " .. name
		name = "alias"
	elseif sample.mode == "callback" then
		source[#source+1] = "const function run(f:Fn():Ret(String)) return f() end"
	end
	for i, arg in ipairs(sample.types) do
		assert(arg == "Integer" or arg == "String")
		local expr = name .. "@<" .. arg .. ">"
		if sample.mode == "take" then
			expr = "const f" .. i .. " = " .. expr
		elseif sample.mode == "callback" then
			expr = "run(" .. expr .. ")"
		else
			expr = expr .. (split and "(true)" or "()")
		end
		source[#source+1] = expr
	end
	source[#source+1] = "(@do lua.f = $" .. name .. [[
		local seen = {ready=0, finished=0, total=0, entered=#lua.bodies}
		for _, f in lua.pairs(lua.f._fnDict) do
			seen.total = seen.total + 1
			if f._typeFn then seen.ready = seen.ready + 1 end
			if f._lateBuildEvent:isWaken() then seen.finished = seen.finished + 1 end
		end
		lua.seen = seen
	end)]]
	local rt, g, diagnostics = check(table.concat(source, "\n"))
	local m = rt:getTypeManager()
	local bodies, signatures, complete = json.array({}), json.array({}), true
	for _, t in ipairs(assert(g.bodies)) do bodies[#bodies+1] = label(m, t) end
	for _, f in pairs(assert(g.f._fnDict)) do
		complete = complete and f._lateBuildEvent:isWaken()
		local row = signature(m, assert(f._typeFn))
		assert(split and #row.params == 1 and row.params[1] == "Boolean" or not split and #row.params == 0)
		signatures[#signatures+1] = row.result
	end
	table.sort(bodies)
	table.sort(signatures)
	return {bodies=bodies, signatures=signatures, complete=complete, diagnostics=diagnostics, early=assert(g.seen)}
end

local function application(sample)
	local out = {used=history(sample)}
	if sample.contrast then
		local mode = sample.contrast
		local args = mode == "take" and sample.types or {}
		out.contrast = history({body=sample.body, mode=mode, types=args})
	end
	return out
end

local rows = {}
for _, sample in ipairs(input.samples) do
	rows[sample.id] = (input.plan == "families" and family or application)(sample)
end
print(json.encode(rows))
