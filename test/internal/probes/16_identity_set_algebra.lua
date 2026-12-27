local H = require "goal.support"

H.probe("G16", function(m)
	-- A small bit mask is the independent oracle for the *identity* algebra.
	-- Integer and Literal(1) deliberately occupy distinct bits.
	local T = m.type
	local atoms = {T.Integer, T.String, T.Nil, m:Literal(1)}
	local last = (1 << #atoms) - 1
	local sets = {}
	for mask = 0, last do
		local selected = {}
		for i, atom in ipairs(atoms) do
			if mask & (1 << (i - 1)) ~= 0 then selected[#selected + 1] = atom end
		end
		sets[mask] = H.set(m, table.unpack(selected))
		H.members(sets[mask], table.unpack(selected))
	end
	for i = 0, last do
		for j = 0, last do
			local a, b = sets[i], sets[j]
			local both, only = a:intersectSet(b), a:subtractSet(b)
			local context = ("mask %d vs %d"):format(i, j)
			assert(a:unionSet(b) == sets[i | j], context)
			assert(both == sets[i & j] and only == sets[i & ~j], context)
			assert(a:containsSet(b) == (i & j == j), context)
			assert(only:unionSet(both) == a, context)
		end
	end
	assert(T.Integer:containsAtom(atoms[4]) and sets[1]:intersectSet(sets[8]) == sets[0])

	local builder = H.builder(m, T.Integer)
	local snapshot = m:unifyTypeSet(builder)
	builder:getDict()[T.Integer.id] = nil
	H.members(builder, T.Integer)
	builder:initFromUnion(m:checkedUnion(T.String, T.Nil))
	assert(snapshot == sets[1])
	H.members(snapshot, T.Integer)
	assert(m:unifyTypeSet(builder) == sets[7])
	assert(H.equivalent(m:unifyAndBuild(builder), m:checkedUnion(T.Integer, T.String, T.Nil)))
end)
