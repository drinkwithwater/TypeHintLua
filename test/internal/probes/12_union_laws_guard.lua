local H = require "goal.support"

H.probe("G12", function(m)
	local T = m.type
	local function union(...) return m:checkedUnion(...) end
	assert(union() == T.Never)
	assert(union(T.Integer) == T.Integer)
	assert(union(T.Integer, T.Integer) == T.Integer)
	assert(union(T.Integer, m:Literal(1)) == T.Integer)

	local choices = {T.Never, T.Nil, T.False, T.Integer, T.String, m:Literal(1)}
	for _, a in ipairs(choices) do
		assert(union(a, T.Never) == a)
		for _, b in ipairs(choices) do
			local ab = union(a, b)
			assert(H.equivalent(ab, union(b, a)))
			assert(ab:includeAll(a) and ab:includeAll(b))
			for _, c in ipairs(choices) do
				local expected = union(ab, c)
				assert(H.equivalent(expected, union(a, union(b, c))))
				assert(H.equivalent(expected, union(c, b, a, c)))
			end
		end
	end

	local optional = union(T.Nil, T.Integer)
	assert(optional:isNilable() and optional:notnilType() == T.Integer)
	local falsable = union(T.False, T.Nil, T.String)
	assert(falsable:trueType() == T.String)
	assert(H.equivalent(falsable:falseType(), union(T.False, T.Nil)))
	assert(H.equivalent(falsable:notnilType(), union(T.False, T.String)))
	assert(H.equivalent(union(falsable:trueType(), falsable:falseType()), falsable))
end)
