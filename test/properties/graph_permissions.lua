-- A concrete store. No type relation or permission result is computed here.
local json = require "thlua.server.json"
local file = assert(io.open("input.json", "r"))
local input = assert(json.decode(file:read("a")))
file:close()

local function observe(trace)
	local cells, ids = {}, {}
	for i, row in ipairs(trace.cells) do
		cells[i] = {value = row.value}
		ids[cells[i]] = i
	end
	for i, row in ipairs(trace.cells) do
		if row.next then cells[i].next = assert(cells[row.next]) end
	end
	local a, b = cells[trace.roots.left], cells[trace.roots.right]
	local oldA, oldB = a.next, b.next
	local function snapshot()
		local rows = json.array({})
		for i, obj in ipairs(cells) do
			rows[i] = {value = obj.value, next = ids[obj.next] or false}
		end
		return {
			cells = rows, equal = a == b, sameChild = a.next == b.next,
			saved = json.array({ids[oldA] or false, ids[oldB] or false}),
		}
	end
	local before = snapshot()
	local op = trace.write
	local receiver = cells[trace.roots[op.side]]
	for _ = 1, op.depth do receiver = assert(receiver.next) end
	if op.key == "value" then
		receiver.value = op.arg
	else
		assert(op.key == "next")
		if op.arg then receiver.next = assert(cells[op.arg]) else receiver.next = nil end
	end
	return {before = before, receiver = ids[receiver], after = snapshot()}
end

local result = {}
for _, sample in ipairs(input.samples) do
	local traces = {}
	for _, trace in ipairs(sample.traces) do
		traces[trace.name] = observe(trace)
	end
	result[sample.id] = traces
end
print(json.encode(result))
