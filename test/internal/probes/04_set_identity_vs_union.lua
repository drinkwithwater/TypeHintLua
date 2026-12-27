local H = require "goal.support"

H.probe("G04", function(m)
	for _, example in ipairs({
		{m.type.Integer, m:Literal(1)},
		{m.type.String, m:Literal("four")},
		{m.type.Number, m:Literal(4.25)},
	}) do
		local base, literal = table.unpack(example)
		local singleton = H.set(m, base)
		local expanded = H.set(m, base, literal)
		H.members(singleton, base)
		H.members(expanded, base, literal)
		assert(singleton ~= expanded)
		assert(expanded == H.set(m, literal, base, literal))
		assert(singleton:_buildType() == base and expanded:_buildType() == base)
		assert(singleton:findAtom(literal) == false)
		assert(base:includeAtom(literal) == base)
		assert(expanded:containsSet(singleton) and not singleton:containsSet(expanded))
	end
end)
