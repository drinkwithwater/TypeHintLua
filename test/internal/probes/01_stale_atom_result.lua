local H = require "goal.support"

H.probe("G01", function(m)
	local T = m.type
	local builder = m:HashableTypeSet()
	builder:initFromAtom(T.Integer)
	local before = builder:frozen()
	assert(before:_buildType() == T.Integer)

	assert(builder:putAtom(T.String))
	assert(builder:putAtom(T.String) == false)
	local after = builder:frozen()
	H.members(before, T.Integer)
	H.members(after, T.Integer, T.String)
	assert(before:getResultType() == T.Integer)
	local union = after:_buildType()
	assert(union:includeAll(T.Integer) and union:includeAll(T.String))
	assert(not union:includeAll(T.Nil))
	assert(H.equivalent(union, m:unifyAndBuild(builder)))
end)
