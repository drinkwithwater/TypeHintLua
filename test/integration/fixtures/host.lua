local json = require "thlua.server.json"
local decoded = assert(json.decode('{"items":[],"object":{},"keys":[null,1],"label":"中文"}'))
assert(decoded.label == "中文")
assert(json.encode(decoded.items) == "[]" and json.encode(decoded.object) == "{}")
assert(decoded.keys[1] == json.null and json.encode(decoded.keys) == "[null,1]")
local value, reason = json.decode("broken")
assert(value == nil and type(reason) == "string")
local cyclic = {}
cyclic.next = cyclic
assert(not pcall(json.encode, cyclic))
print("json ok")

local uv = require "luv"
local order = {}
local handle
handle = uv.new_async(function()
	table.insert(order, "tick")
	if #order == 1 then
		handle:send()
	else
		handle:close(function() table.insert(order, "close") end)
		handle:send()
	end
end)
handle:send()
handle:send()
local cancelled = uv.new_async(function() error("closed callback ran") end)
cancelled:send()
cancelled:close()
uv.run()
assert(table.concat(order, ",") == "tick,tick,close" and handle:is_closing())
print("async ok")

local chrono = require "chrono"
local first, second = chrono.now(), chrono.now()
assert(second >= first and chrono.sub(second, first) == second - first)
print("clock ok")
