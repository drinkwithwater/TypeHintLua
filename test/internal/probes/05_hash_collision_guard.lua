local H = require "goal.support"
local Interner = require "thlua.type.TypeSetInterner"

H.probe("G05", function(m)
	-- Confine the forced hash to these builders and an isolated interner.
	local index = Interner.new(m)
	local function intern(...)
		local builder = H.builder(m, ...)
		function builder:getHash() return 5 end
		return index:intern(builder)
	end

	local a, b, c = m:Literal("a"), m:Literal("b"), m:Literal("c")
	local ab, ac, abc = intern(a, b), intern(a, c), intern(a, b, c)
	assert(ab:getHash() == ac:getHash() and ac:getHash() == abc:getHash())
	assert(ab ~= ac and ab ~= abc and ac ~= abc)
	H.members(ab, a, b)
	H.members(ac, a, c)
	H.members(abc, a, b, c)
	assert(ab:findAtom(c) == false and ac:findAtom(b) == false)
	assert(intern(c, a) == ac and intern(b, a) == ab)
	assert(intern(c, a, b, a) == abc)
end)
