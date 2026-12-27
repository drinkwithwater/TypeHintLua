local H = require "goal.support"

-- Use deterministic builtin IDs for the collision, independent of scheduling order.
local foreign, foreignNever, builder, frozen
H.withTypes(function(m)
	foreign, foreignNever = m.type.Integer, m.type.Never
	builder = H.builder(m, foreign)
	frozen = m:unifyTypeSet(builder)
end)

H.probe("G13", function(m)
	local own = m.type.Integer
	assert(own.id == foreign.id and own ~= foreign and foreign:getManager() ~= m)
	local localSet = H.set(m, own)
	local empty = m:HashableTypeSet()
	for _, operation in ipairs({
		function() empty:putAtom(foreign) end,
		function() empty:putType(foreignNever) end,
		function() empty:putSet(frozen) end,
		function() m:unifyTypeSet(builder) end,
		function() m:checkedUnion(own, foreign) end,
		function() m:tryResolveType(foreign) end,
		function() own:includeAll(foreign) end,
		function() own:intersectResult(foreign) end,
		function() m:makePair(own, foreign) end,
		function() localSet:unionSet(frozen) end,
		function() localSet:intersectSet(frozen) end,
		function() localSet:subtractSet(frozen) end,
		function() localSet:containsSet(frozen) end,
	}) do
		H.rejects("another TypeManager", operation)
	end
	H.members(empty)
	assert(empty:putAtom(own))
	assert(empty:findAtom(foreign) == false and empty:frozen():findAtom(foreign) == false)
	assert(m:unifyTypeSet(empty) == localSet)
	H.members(localSet, own)
end)
