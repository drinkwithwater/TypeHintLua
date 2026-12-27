local H = require "goal.support"
local IntegerLiteral = require "thlua.type.basic.IntegerLiteral"
local FloatLiteral = require "thlua.type.basic.FloatLiteral"

H.probe("G21", function(m)
	local T = m.type
	local whole, real = m:Literal(1), m:Literal(1.0)
	assert(whole:getLiteral() == real:getLiteral(), "Lua numeric values compare equal")
	assert(math.type(whole:getLiteral()) == "integer" and math.type(real:getLiteral()) == "float")
	assert(IntegerLiteral.is(whole) and FloatLiteral.is(real))
	assert(whole ~= real and whole.id ~= real.id)
	assert(m:Literal(1.0) == real and m:Literal(1) == whole)
	assert(not whole:includeAll(real) and not real:includeAll(whole))
	assert(T.Integer:includeAll(whole) and not T.Integer:includeAll(real))
	assert(T.Number:includeAll(whole) and T.Number:includeAll(real))
	local mixed = m:checkedUnion(real, whole)
	H.members(mixed:getTypeSet(), whole, real)
	assert(mixed:includeAll(real) and mixed:includeAll(whole))

	for _, atom in ipairs({whole, real, m:Literal(0), m:Literal(""), T.True}) do
		assert(T.Truth:containsAtom(atom))
		assert(atom:trueType() == atom and atom:falseType() == T.Never)
	end
	for _, atom in ipairs({T.Nil, T.False}) do
		assert(not T.Truth:containsAtom(atom))
		assert(atom:trueType() == T.Never and atom:falseType() == atom)
	end
	assert(T.Never:isNever() and m:checkedUnion() == T.Never)
	H.members(T.Never:getTypeSet())
	for _, value in ipairs({T.Nil, T.False, T.Truth, mixed}) do
		assert(value:includeAll(T.Never) and not T.Never:includeAll(value))
		assert(m:checkedUnion(T.Never, value) == value)
		assert(value:intersectResult(T.Never):isEmpty())
	end
end)
