local H = require "goal.support"

H.probe("G09", function(m, node)
	local T = m.type
	local a = m:buildInterface(node, {left = T.Integer})
	local b = m:buildInterface(node, {right = T.String})
	assert(a:intersectAtom(b) == true)
	local function overlap(left, right)
		assert(left:intersectSome(right))
		local result = left:intersectResult(right)
		assert(result:getKind() == "overlap" and not result:isEmpty())
		assert(result:getType() == false and left:safeIntersect(right) == false)
	end
	for _, extra in ipairs({T.Nil, T.False, T.Integer}) do
		local optional = m:checkedUnion(b, extra)
		overlap(a, optional)
		overlap(optional, a)
		-- An exact contribution must not hide a second, unrepresentable contribution.
		local shared = m:checkedUnion(extra, a)
		overlap(shared, optional)
		overlap(optional, shared)
		assert(shared:safeIntersect(extra) == extra)
	end
end)
