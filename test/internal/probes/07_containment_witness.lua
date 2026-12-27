local H = require "goal.support"

H.probe("G07", function(m)
	local T = m.type
	local branches = {[T.Integer] = "integer", [T.String] = "string"}
	local one = m:Literal(1)
	for _, container in ipairs({T.Integer, m:checkedUnion(T.String, T.Integer)}) do
		local witness = container:findCoveringAtom(one)
		assert(container:includeAll(one) == true and container:containsAtom(one) == true)
		assert(witness == T.Integer and container:includeAtom(one) == witness)
		assert(branches[witness] == "integer" and branches[true] == nil)
		assert(container:findCoveringAtom(T.Nil) == false)
		assert(container:containsAtom(T.Nil) == false and container:includeAtom(T.Nil) == false)
		assert(container:includeAll(T.Never) == true)
	end
	assert(T.Integer:containsAtom(T.String) == false and T.Integer:includeAtom(T.String) == false)
	local both = m:checkedUnion(T.Integer, T.String)
	assert(branches[both:findCoveringAtom(m:Literal("x"))] == "string")
	assert(T.Integer:includeAll(both) == false)
end)
