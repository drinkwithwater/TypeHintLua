local H = require "goal.support"

H.probe("G02", function(m)
	local T = m.type
	local required = m:checkedUnion(T.Integer, T.String)
	local expected = m:checkedUnion(T.Nil, T.String, T.Integer)
	local builder = m:HashableTypeSet()
	builder:initFromUnion(required)
	local pair = m:unifyTypeSet(builder)
	assert(pair:_buildType() == required)
	builder:putAtom(T.Nil)
	local optional = builder:frozen():_buildType()
	assert(optional:isNilable() and H.equivalent(optional, expected))
	assert(H.equivalent(optional:notnilType(), required))
	assert(not required:isNilable() and pair:getResultType() == required)

	-- Re-initializing also adds members when the builder is nonempty.
	local reversed = H.builder(m, T.Nil)
	reversed:initFromUnion(required)
	reversed:initFromUnion(required)
	H.members(reversed, T.Integer, T.Nil, T.String)
	assert(m:unifyTypeSet(reversed) == m:unifyTypeSet(builder))
end)
