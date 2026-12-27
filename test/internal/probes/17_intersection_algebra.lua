local H = require "goal.support"

H.probe("G17", function(m, node)
	local T = m.type
	local one = m:Literal(1)
	local primitives = {
		T.Never, T.Nil, T.False, T.True, T.Integer, T.Number, T.String,
		T.Truth, one, m:Literal(2.5), m:Literal("s"),
	}
	for _, a in ipairs(primitives) do
		assert(H.equivalent(a:safeIntersect(a), a))
		for _, b in ipairs(primitives) do
			local ab, ba = a:intersectResult(b), b:intersectResult(a)
			local context = tostring(a) .. " & " .. tostring(b)
			local value = ab:getType()
			assert(value and ab:getKind() == ba:getKind(), context)
			assert(H.equivalent(value, ba:getType()), context)
			assert(a:includeAll(value) and b:includeAll(value), context)
			assert(a:intersectSome(b) == not ab:isEmpty(), context)
			assert(H.equivalent(a:safeIntersect(m:checkedUnion(a, b)), a), context)
		end
	end

	local choices = {T.Nil, T.False, T.Integer, T.String, one}
	for _, a in ipairs(choices) do
		for _, b in ipairs(choices) do
			for _, c in ipairs(choices) do
				local left = a:safeIntersect(m:checkedUnion(b, c))
				local right = m:checkedUnion(a:safeIntersect(b), a:safeIntersect(c))
				assert(H.equivalent(left, right), ("distribution: %s, %s, %s"):format(a, b, c))
			end
		end
	end

	local x = m:buildInterface(node, {x = T.Integer})
	local y = m:buildInterface(node, {y = T.String})
	local ax, ay = m:checkedUnion(x, T.Nil), m:checkedUnion(y, T.Nil)
	assert(ax:intersectResult(ay):getKind() == "overlap" and ax:intersectSome(ay))
	assert(ay:intersectResult(ax):getKind() == "overlap" and ax:safeIntersect(ay) == false)
	local both = m:checkedUnion(x, y)
	assert(both:includeAll(x) and both:includeAll(y))
	assert(both:safeIntersect(both) == both)
	assert(x:safeIntersect(both) == x and y:safeIntersect(both) == y)
end)
