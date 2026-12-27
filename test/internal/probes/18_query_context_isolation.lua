local H = require "goal.support"
local QueryContext = require "thlua.type.QueryContext"

H.probe("G18", function(m, node)
	local ctx = QueryContext.new(m)
	local a, b = m.type.Integer, m.type.String
	local function no() return false end
	local function unexpected() error("active hypothesis was recomputed") end

	assert(ctx:include(a, b, function()
		assert(ctx:include(a, b, unexpected))
		assert(not ctx:include(b, a, no), "inclusion must be directed")
		assert(not ctx:overlap(a, b, no), "inclusion leaked into overlap")
		return true
	end))
	assert(not ctx:include(a, b, no))
	assert(ctx:overlap(a, b, function()
		assert(ctx:overlap(b, a, unexpected), "overlap must be symmetric")
		assert(not ctx:include(a, b, no), "overlap leaked into inclusion")
		return true
	end))
	assert(not ctx:overlap(b, a, no))

	-- An exception unwinds both hypotheses. Re-invoke on a sibling path
	-- with the same context to make stale positive assumptions observable.
	H.rejects("failed nested query", function()
		ctx:include(a, b, function()
			return ctx:overlap(a, b, function() error("failed nested query") end)
		end)
	end)
	assert(not ctx:include(a, b, no) and not ctx:overlap(a, b, no))

	local function list(value)
		local ref = m:AsyncTypeCom(node)
		local object = m:buildInterface(node, {value = value, next = m:buildOrNil(node, ref)})
		ref:setTypeAsync(node, function() return object end)
		return object
	end
	local left, right, other = list(a), list(a), list(b)
	assert(H.equivalent(left, right) and not left:intersectSome(other))
	assert(not left:includeAll(other) and not other:intersectSome(left))
	assert(H.equivalent(left, right))
end)
