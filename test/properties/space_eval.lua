-- SPACE-07..13. Replay selects a bounded scenario. All hint text is local to this file.
local H = require "goal.support"
local TestCase = require "thlua.TestCase"
local CodeEnv = require "thlua.code.CodeEnv"
local json = require "thlua.server.json"
local uv = require "luv"
local f = assert(io.open("input.json", "r"))
local input = json.decode(f:read("a"))
f:close()

local function observation(runtime, facts)
	-- The scheduler can change task layouts without changing the semantics.
	local trace = {tasks=0, waiting=0}
	for _, task in pairs(runtime:getScheduleManager()._coToTask) do
		trace.tasks = trace.tasks + 1
		if task:getWaitEvent() then trace.waiting = trace.waiting + 1 end
	end
	return {facts=facts, trace=trace}
end

local function label(m, t)
	for _, name in ipairs({"Integer", "String", "Number", "Nil", "Never"}) do
		if rawequal(t, m.type[name]) then return name end
	end
	return "other"
end

-- Force the member list without allowing normalization of the two interfaces.
-- Each extra layer forwards both publication events to a fresh component.
local function publication(s)
	local runtime, head, m, target
	local facts = {started=0, completed=0, correct=0}
	local function status()
		local result = m:tryResolveType(head)
		return {members=head._listBuildEvent:isWaken(), final=head._resultBuildEvent:isWaken(),
			resolved=not not result, target=rawequal(result, target)}
	end
	H.withTypes(function(manager, node, rt)
		runtime, m = rt, manager
		local gate = m:AsyncTypeCom(node)
		local left = m:buildInterface(node, {item=gate})
		target = m:buildInterface(node, {item=m.type.Number})
		local source = m:AsyncTypeCom(node)
		source:setSetAsync(node, function()
			if s.reverse then return H.builder(m, target, left) end
			return H.builder(m, left, target)
		end)
		head = source
		for _=2,s.depth do
			local prev = head
			head = m:AsyncTypeCom(node)
			head:setTypeAsync(node, function() return prev end)
		end
		for _=1,s.width do
			rt:getScheduleManager():newHintTask(node):runAsync(function()
				facts.started = facts.started + 1
				local result = head:checkAtomUnion()
				if rawequal(result, target) then facts.correct = facts.correct + 1 end
				facts.completed = facts.completed + 1
			end)
		end
		local members = head:getSetAwait()
		facts.list = {count=members:getNum(), left=members:findAtom(left)==left,
			right=members:findAtom(target)==target}
		facts.middle, facts.arrived, facts.early = status(), facts.started, facts.completed
		gate:setTypeAsync(node, function() return m.type.Integer end)
	end)
	facts.after = status()
	return observation(runtime, facts)
end

-- Isolate failed waiters from a fresh, independent request in the SAME runtime.
local function recovery(s)
	local rt, m, root, head
	local facts = {started=0, failed=0, answered=0, prior="none"}
	local tasks = {}
	local marker = "hint-space producer failed"
	local function independent()
		local other = m:AsyncTypeCom(root)
		other:setTypeAsync(root, function() return m.type.Number end)
		return label(m, other:checkAtomUnion())
	end
	local ok, err = pcall(H.withTypes, function(manager, node, runtime)
		rt, m, root = runtime, manager, node
		if s.reverse then facts.prior = independent() end
		local schedule = rt:getScheduleManager()
		local gate = m:AsyncTypeCom(node)
		-- Queue the sentinel first. In the late scheduler's LIFO queue all
		-- subsequently enqueued wrappers and readers reach their waits first.
		local ready = m:AsyncTypeCom(node)
		ready:setTypeAsync(node, function() return m.type.String end)
		head = gate
		for _=2,s.depth do
			local prev = head
			head = m:AsyncTypeCom(node)
			head:setTypeAsync(node, function() return prev end)
		end
		for i=1,s.width do
			local task = schedule:newHintTask(node)
			tasks[i] = task
			task:runAsync(function()
				facts.started = facts.started + 1
				local answered, value = pcall(head.checkAtomUnion, head)
				if answered then
					facts.answered = facts.answered + 1
					facts.result = label(m, value)
				elseif tostring(value):find(marker, 1, true) then
					facts.failed = facts.failed + 1
				else error(value) end
			end)
		end
		ready:checkAtomUnion()
		facts.atGate = 0
		for _, task in ipairs(tasks) do
			if task:getWaitEvent() == head._resultBuildEvent then facts.atGate = facts.atGate+1 end
		end
		gate:setTypeAsync(node, function()
			if s.kind == "failure" then error(marker, 0) end
			return s.reverse and m.type.String or m.type.Integer
		end)
	end)
	if not ok and not tostring(err):find(marker, 1, true) then error(err) end
	facts.production = ok and "ready" or "failed"
	local schedule = rt:getScheduleManager()
	schedule:lateSchedule()
	schedule:newHintTask(root):runAsync(function()
		facts.independent = independent()
	end)
	schedule:lateSchedule()
	facts.result = facts.result or "none"
	facts.published = not not m:tryResolveType(head)
	facts.finished = 0
	for _, task in ipairs(tasks) do
		if coroutine.status(task:getSelfCo()) == "dead" and not task:getWaitEvent() then
			facts.finished = facts.finished + 1
		end
	end
	return observation(rt, facts)
end

-- Exercise actual parsing, typing code, main scheduling and module loading.
local function program(source, dep)
	local rt = TestCase.new(source):getRuntime()
	if dep then
		local stage = rt:getStage()
		local old = stage.parseFile
		stage.searchPath = function(_, name)
			assert(name == "types")
			return true, "[types]"
		end
		stage.parseFile = function(name)
			if name == "[types]" then return CodeEnv.new(dep, name) end
			return old(name)
		end
	end
	local complete, failure
	rt:promiseMain("[test]"):next(function() complete = true end, function(reason)
		failure = tostring(reason)
	end):forget()
	uv.run()
	assert(complete, failure or "main not completed")
	local errors = json.array({})
	for file, list in pairs(rt:getAllDiagnostic()) do
		for _, d in ipairs(list) do
			errors[#errors+1] = {file=file, line=d.node.l, column=d.node.c,
				message=d.msg, severity=d.severity}
		end
	end
	return rt, rt:getSpaceManager().spaceG, errors
end

local function result(rt, key)
	local stack = rt._loadedDict["[test]"].stack
	local ref = stack and stack:getLetSpace():chainGet(key)
	local com = ref and ref:getComNowait()
	if com then return rt:getTypeManager():tryResolveType(com) end
end

local function readFields(t)
	local fields = {}
	if t then
		for k, v in pairs(t:getValueDict()) do
			fields[k:getLiteral()] = v:checkAtomUnion()
		end
	end
	return fields
end

local function recursion(s)
	local lines = {"(@do"}
	for i=1,s.depth do
		local k = s.reverse and s.depth+1-i or i
		local ref = "let.HS"..(k % s.depth+1)
		if s.kind ~= "loop" then
			local fields = {"next=OrNil("..ref..")"}
			for j=1,s.width do
				fields[j+1] = "p"..j.."="..((k+j)%2==0 and "Integer" or "String")
			end
			ref = "Interface {"..table.concat(fields, ",").."}"
		end
		lines[i+1] = "let.HS"..k.."="..ref
	end
	lines[#lines+1] = "end)"
	local rt, _, errors = program(table.concat(lines, "\n"))
	local facts = {errors=errors}
	local first = result(rt, "HS1")
	facts.published = not not first
	if s.kind ~= "loop" then
		local m, item = rt:getTypeManager(), first
		facts.nodes = json.array({})
		for k=1,s.depth do
			local fields = readFields(item)
			local values = json.array({})
			for j=1,s.width do values[j] = label(m, fields["p"..j]) end
			local nils, count = 0, 0
			item = nil
			if fields.next then fields.next:foreach(function(t)
				count = count+1
				if t == m.type.Nil then nils = nils+1 else item = t end
			end) end
			facts.nodes[k] = {values=values, nils=nils, count=count}
		end
		facts.closed = rawequal(item, first)
	end
	return observation(rt, facts)
end

local function template(s)
	local a, b = "Integer", "String"
	if s.reverse then a, b = b, a end
	local src = ([[
(@do
	lua.calls=0
	local forward=let.Wrap(%s, %s)
	lua.before=lua.calls
	local saved=%s
	let.Wrap=Template(function(a,b)
		lua.calls=lua.calls+1
		return Interface {first=a, second=b, capture=saved}
	end)
	for i=1,%d do
		let["Forward"..i]=forward
		forward=let["Forward"..i]
	end
	for i=1,%d do let["Direct"..i]=Wrap(%s, %s) end
	let.Swapped=Wrap(%s, %s)
end)
]]):format(a,b,s.reverse and "Number" or "Nil",s.depth,s.width,a,b,b,a)
	local rt, g, errors = program(src)
	local function describe(name)
		local fields = readFields(result(rt, name))
		local m = rt:getTypeManager()
		return {label(m, fields.first), label(m, fields.second), label(m, fields.capture)}
	end
	local direct = json.array({})
	for i=1,s.width do direct[i] = describe("Direct"..i) end
	return observation(rt, {errors=errors, forward=describe("Forward"..s.depth),
		direct=direct, swapped=describe("Swapped"), before=g.before, calls=g.calls})
end

local function effects(s)
	local rt, g, errors = program(([[
(@do
	lua.calls,lua.build,lua.keys=0,0,0
	local function init()
		lua.build=lua.build+1
		return String
	end
	local function key(i)
		lua.keys=lua.keys+1
		return "Unused"..i
	end
	for i=1,%d do let[key(i)]=init() end
	lua.before=lua.build
	let.Counter=Template(function(t)
		lua.calls=lua.calls+1
		return t
	end)
	lua.empty=lua.calls
	for i=1,%d do
		let["Res"..i]=Counter(%s)
		local unused=let.Unused1
	end
end)
]]):format(s.depth,s.width,s.reverse and "String" or "Integer"))
	local answers = json.array({})
	for i=1,s.width do answers[i] = label(rt:getTypeManager(), result(rt, "Res"..i)) end
	return observation(rt, {errors=errors, before=g.before, builds=g.build, keys=g.keys,
		unused=g.empty, calls=g.calls, answers=answers})
end

local function modules(s)
	local binding = s.reverse and '{[let.Remote]="Family"}' or '{let.Family}'
	local src = ([[
const base = require@<%s> "types"
(@do
	let.FromValue=import($base).Family
	let.FromPath=import("types").Family
	local ns=%s
	for i=1,%d do
		let["Public"..i]=ns
		ns=let["Public"..i]
	end
	lua.seen=0
	for i=1,%d do
		local key="Item"..i
		local before=ns[key]
		FromValue[key]=(i%%2==0 and Integer or String)
		if lua.rawequal(before,FromPath[key]) then lua.seen=lua.seen+1 end
		let["Read"..i]=FromPath[key]
	end
end)
]]):format(binding,s.reverse and "Remote" or "Family",s.depth,s.width)
	local rt, g, errors = program(src, [[
(@do
	lua.loads=(lua.loads or 0)+1
	let.Family=namespace()
end)
return {unit="each"}
]])
	local answers = json.array({})
	for i=1,s.width do answers[i] = label(rt:getTypeManager(), result(rt,"Read"..i)) end
	return observation(rt, {errors=errors, loads=g.loads, shared=g.seen, answers=answers})
end

local probes = {publication=publication, loop=recursion, recursive=recursion, template=template,
	effects=effects, failure=recovery, release=recovery, modules=modules}
local out = {}
for _, s in ipairs(input.samples) do
	if s.steps then s.depth = #s.steps end
	assert(math.type(s.depth)=="integer" and 1<=s.depth and s.depth<=4)
	assert(math.type(s.width)=="integer" and 1<=s.width and s.width<=4)
	out[s.id] = assert(probes[s.kind])(s)
end
print(json.encode(out))
