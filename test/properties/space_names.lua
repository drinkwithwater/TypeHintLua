-- Interpret validated slot operations on real LetSpace, NameSpace and proxies.
local H = require "goal.support"
local SpaceValue = require "thlua.space.SpaceValue"
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local data = assert(json.decode(file:read("a")))
file:close()

local function localRef(space, key)
	-- The frozen compiler has no explicit read-only slot lookup.
	if space.lookupLocal then return space:lookupLocal(key) end
	return space._key2child[key]
end

local function attempt(body)
	local ok, value = pcall(body)
	if ok then return value or "ok" end
	local message = tostring(value)
	for pattern, kind in pairs({
		["key with empty value, key="]="missing",
		["space has been closed"]="closed",
		["refer has been setted:"]="duplicate",
		["'let' can only get symbol in current level"]="parent",
		["namespace expected when indexing string key"]="namespace",
	}) do
		if message:find(pattern, 1, true) then return kind end
	end
	error(value)
end

local function lexical(m, node, sm, s)
	local frames, values, envs, seen, reverse = {}, {}, {}, {}, {}
	for i=1, s.depth do
		frames[i] = sm:LetSpace(node, frames[i-1] or sm:getRootSpace())
		values[i], envs[i] = frames[i]:export()
	end
	local out = {}
	for _, event in ipairs(s.events) do
		local number, op, level, col = table.unpack(event)
		local frame, key = frames[level], "HSProbe"..col
		local row = {stable=true, pure=true, rhs=0, key=0}
		local function dynamic()
			row.key = row.key+1
			return key
		end
		local function rhs()
			row.rhs = row.rhs+1
			return m.type.Integer
		end
		local function owner(proxy)
			if not proxy then return "missing" end
			for i, f in ipairs(frames) do
				local ref = localRef(f, key)
				if ref and rawequal(ref:getSpaceValue(), proxy) then return tostring(i) end
			end
			return "foreign"
		end
		local before = {}
		for i, f in ipairs(frames) do
			local ref = f._key2child[key]
			before[i] = {ref, ref and ref:getAssignNode(), ref and #ref:getReferNodes()}
		end
		row.result = attempt(function()
			if op == "close" then frame:close()
			elseif op == "bare" then return owner(envs[level][key])
			elseif op == "reserve" then return owner(values[level][dynamic()])
			elseif op == "put" then values[level][dynamic()] = rhs()
			else
				local ref
				if op == "local" then ref = localRef(frame, key)
				else
					assert(op == "lookup")
					ref = frame:chainGet(key)
				end
				return owner(ref and ref:getSpaceValue())
			end
		end)
		for i, f in ipairs(frames) do
			local ref = f._key2child[key]
			if op == "local" or op == "lookup" or op == "bare" then
				local old = before[i]
				if not rawequal(ref, old[1]) or ref and (
					not rawequal(ref:getAssignNode(), old[2]) or #ref:getReferNodes() ~= old[3]) then
					row.pure = false
				end
			end
			local name = i.."/"..key
			local handle = ref and ref:getSpaceValue()
			if seen[name] and not rawequal(handle, seen[name]) then row.stable = false end
			if handle then
				if reverse[handle] and reverse[handle] ~= name then row.stable = false end
				seen[name], reverse[handle] = handle, name
			end
		end
		local ref = frame._key2child[key]
		row.slot = ref and (ref:getAssignNode() and "defined" or "reserved") or "none"
		out["e"..number] = row
	end
	return out
end

local function component(value)
	return assert(SpaceValue.checkRefer(value)):getComAwait()
end

local function label(m, async)
	local t = async:checkAtomUnion()
	if rawequal(t, m.type.Integer) then return "Integer" end
	if rawequal(t, m.type.String) then return "String" end
	error("unexpected component payload")
end

local function special(m, node, sm, s)
	local frame = sm:LetSpace(node, sm:getRootSpace())
	local let, env = frame:export()
	if s.kind == "completion" then
		local Completion = require "thlua.stack.context.FieldCompletion"
		local Kind = require "thlua.stack.context.CompletionKind"
		local inner = sm:LetSpace(node, frame)
		local child, childEnv = inner:export()
		local pending, orphan = child.HSProbeCandidate, child.HSProbeOrphan
		let.HSProbeCandidate = m.type.Integer
		component(let.HSProbeCandidate)
		local calls = 0
		local function labels()
			local items = Completion.new()
			inner:spaceCompletion(items, childEnv)
			local byName = {}
			items:foreach(function(k, v) byName[k] = v end)
			return byName
		end
		local first = labels()
		local untouched = not SpaceValue.checkRefer(pending):getAssignNode()
		child.HSProbeCandidate = m:buildTemplate(node, function(t)
			calls = calls+1
			return t
		end)
		component(pending)
		local second = labels()
		return {omitReservation=first.HSProbeOrphan == nil and second.HSProbeOrphan == nil,
			inheritedClass=first.HSProbeCandidate == Kind.Class,
			localTemplate=second.HSProbeCandidate == Kind.Function,
			readOnly=untouched and not SpaceValue.checkRefer(orphan):getAssignNode() and calls == 0}
	elseif s.kind == "alias" then
		let.Alias = let.Origin
		local visible = rawequal(env.Alias, let.Alias)
		let.Origin = m.type.Integer
		frame:close()
		local a, b = let.Alias, let.Origin
		local target = component(a)
		return {visible=visible, distinctNames=not rawequal(a,b),
			sameComponent=rawequal(target, component(b)), value=label(m, target)}
	elseif s.kind == "easy" then
		let.Map = sm:buildEasyMap(node)
		local map = let.Map
		component(map)
		map[m.type.True] = m.type.String
		return {byKey=label(m, map[m.type.True]), call=label(m, map(m.type.True)),
			noSlot=rawget(map, m.type.True) == nil}
	end
	let.Models = sm:NameSpace(node, false)
	local ns = let.Models
	local space = component(ns)
	if s.kind == "shared" then
		let.Other = sm:NameSpace(node, false)
		let.Same = ns
		local alias, other = let.Same, let.Other
		local sameSpace = rawequal(component(alias), space)
		component(other)
		local first = ns.Item
		frame:close()
		alias.Item = m.type.Integer
		return {distinctNames=not rawequal(ns, alias), sameSpace=sameSpace,
			isolated=not rawequal(other.Item, first), afterClose=rawequal(env.Models, ns),
			member=label(m, component(alias.Item)), sameMember=rawequal(alias.Item, first)}
	end
	local access = attempt(function()
		if s.kind == "nestedRead" then
			local _ = ns.Inner.Field
		else
			assert(s.kind == "nestedWrite")
			ns.Inner.Field = m.type.String
		end
	end)
	local ref = localRef(space, "Inner")
	local implicit = ref and ref:getAssignNode() and true or false
	local define = attempt(function() ns.Inner = sm:NameSpace(node, false) end)
	component(ns.Inner)
	ns.Inner.Test = m.type.Integer
	return {access=access, implicit=implicit, define=define,
		member=label(m, component(ns.Inner.Test))}
end

local rows = {}
H.withTypes(function(m, node)
	local sm = m:getSpaceManager()
	for _, s in ipairs(data.samples) do
		local run = s.kind == "lexical" and lexical or special
		rows[s.id] = run(m, node, sm, s)
	end
end)
print(json.encode(rows))
