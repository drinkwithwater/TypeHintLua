local H = require "goal.support"

H.probe("G11", function(m, node)
	-- A cycle of one record exercises self recursion. A two-record cycle
	-- puts the incompatible payload one step beyond the initial comparison.
	local function cycle(values)
		local refs, records = {}, {}
		for i in ipairs(values) do refs[i] = m:AsyncTypeCom(node) end
		for i, value in ipairs(values) do
			local nextRef = refs[i % #values + 1]
			records[i] = m:buildInterface(node, {value = value, next = m:buildOrNil(node, nextRef)})
			refs[i]:setTypeAsync(node, function() return records[i] end)
		end
		return records[1]
	end
	local T = m.type
	for depth = 1, 2 do
		local expected, changed = {}, {}
		for i = 1, depth do
			expected[i] = T.Integer
			changed[i] = i == depth and T.String or T.Integer
		end
		local a, b, bad = cycle(expected), cycle(expected), cycle(changed)
		assert(a ~= b and H.equivalent(a, b))
		for _ = 1, 3 do
			assert(not a:includeAll(bad) and not bad:includeAll(a))
			assert(H.equivalent(a, b))
			assert(m:attachPairRelation(a, b, false) == "=")
			assert(m:attachPairRelation(b, a, false) == "=")
		end
	end
end)
