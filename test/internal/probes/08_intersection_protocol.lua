local H = require "goal.support"

H.probe("G08", function(m, node)
	local T = m.type
	local x = m:buildInterface(node, {x = T.Integer})
	local y = m:buildInterface(node, {y = T.String})
	local one = m:Literal(1)
	local function check(a, b, kind, value, atomResult)
		local result = a:intersectResult(b)
		assert(result:getKind() == kind and result:getType() == value)
		assert(result:isEmpty() == (kind == "empty"))
		assert(a:intersectAtom(b) == atomResult)
		assert(a:intersectSome(b) == (kind ~= "empty"))
		assert(a:safeIntersect(b) == value)
		if kind == "overlap" then
			H.rejects("unexpected intersect", function() m:checkedIntersect(a, b) end)
		else
			assert(m:checkedIntersect(a, b) == value)
		end
	end
	check(x, y, "overlap", false, true)
	check(y, x, "overlap", false, true)
	check(T.Integer, T.String, "empty", T.Never, false)
	check(T.Integer, one, "exact", one, one)
	check(one, T.Integer, "exact", one, one)
end)
