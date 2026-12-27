local H = require "goal.support"
local QueryContext = require "thlua.type.QueryContext"

H.probe("G20", function(m, node)
	local T = m.type
	local function point() return m:buildInterface(node, {x = T.Integer}) end
	local function pixel() return m:buildInterface(node, {x = T.Integer, color = T.String}) end

	local function compare(a, b, ab, ba, forward, backward)
		assert(a ~= b and a.id ~= b.id)
		assert(a:getTypeSet() ~= b:getTypeSet())
		assert(m:attachPairRelation(a, b, false) == nil, "pair should be cold")
		assert(a:includeAll(b) == ab)
		assert(m:attachPairRelation(a, b, false) == forward)
		assert(m:attachPairRelation(b, a, false) == backward)

		-- Recheck both orientations after publication, then compare each
		-- against a structural walk starting with an empty hypothesis set.
		assert(b:includeAll(a) == ba and a:includeAll(b) == ab)
		assert(H.equivalent(a, b) == (ab and ba))
		assert(a:assumeIncludeObject(QueryContext.new(m), b) == ab)
		assert(b:assumeIncludeObject(QueryContext.new(m), a) == ba)
	end

	local base, colored = point(), pixel()
	compare(base, colored, true, false, ">", "<")
	assert(base:safeIntersect(colored) == colored and colored:safeIntersect(base) == colored)
	assert(m:checkedUnion(colored, base) == base)

	local secondBase, secondColored = point(), pixel()
	compare(secondColored, secondBase, false, true, "<", ">")
	compare(base, secondBase, true, true, "=", "=")
	compare(colored, secondColored, true, true, "=", "=")
end)
