local H = require "goal.support"
local Frozen = require "thlua.type.FrozenTypeSet"

H.probe("G06", function(m)
	local a, b = m:Literal("intern-left"), m:Literal("intern-right")
	local forward, reverse = H.builder(m, a, b), H.builder(m, b, a)
	local allocations = 0
	local new = Frozen.new
	function Frozen.new(...)
		allocations = allocations + 1
		return new(...)
	end
	local ok, reason = pcall(function()
		local shared = m:unifyTypeSet(forward)
		assert(allocations == 1, "control miss must freeze once")
		for _ = 1, 5 do
			assert(m:unifyTypeSet(forward) == shared)
			assert(m:unifyTypeSet(reverse) == shared)
		end
		assert(allocations == 1, "intern hits allocated snapshots")
	end)
	Frozen.new = new
	assert(ok, reason)
end)
