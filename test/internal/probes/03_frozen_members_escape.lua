local H = require "goal.support"

H.probe("G03", function(m)
	local T = m.type
	local source = H.builder(m, T.String, T.Integer)
	local frozen = source:frozen()
	local hash = frozen:getHash()
	local cached = frozen:_buildType()
	for _, set in ipairs({source, frozen}) do
		local copy = set:getDict()
		copy[T.String.id] = nil
		copy[T.Integer.id] = T.String
		copy[T.False.id] = T.False
		local iterator, state = set:atoms()
		assert(type(iterator) == "function" and state == nil)
		assert(select("#", iterator()) == 1)
		H.members(set, T.Integer, T.String)
		assert(set:getHash() == hash and set:findAtom(T.False) == false)
	end
	source:putAtom(T.False)
	H.members(source, T.Integer, T.String, T.False)
	H.members(frozen, T.Integer, T.String)
	assert(frozen:getHash() == hash and frozen:getResultType() == cached)
	assert(not cached:containsAtom(T.False))
end)
