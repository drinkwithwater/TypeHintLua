local H = require "goal.support"
local StringLiteral = require "thlua.type.basic.StringLiteral"

H.probe("G14", function(m)
	local atom = m:Literal("proxy")
	local real = {[atom] = "branch facts"}
	assert(StringLiteral.is(atom) and real[m:Literal("proxy")] == "branch facts")

	-- Simulate two wrapper tables for one real atom. Lua metamethod equality
	-- alone does not establish table-key identity or class membership.
	local meta = {__eq = function(a, b) return a.owner == b.owner and a.id == b.id end}
	local function wrap()
		return setmetatable({owner = m, id = atom.id}, meta)
	end
	local left, right = wrap(), wrap()
	assert(left == right and not rawequal(left, right))
	local facts = {[left] = "proof"}
	assert(facts[right] == nil and real[left] == nil)
	assert(not StringLiteral.is(left) and not StringLiteral.is(right))
	local canonical = {[atom.id] = left}
	assert(facts[canonical[right.id]] == "proof")
end)
