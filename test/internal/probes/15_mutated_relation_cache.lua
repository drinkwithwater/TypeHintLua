local H = require "goal.support"
local Interface = require "thlua.type.object.Interface"
local QueryContext = require "thlua.type.QueryContext"

H.probe("G15", function(m, node)
	local T = m.type
	local key = m:Literal("value")
	local fields = {[key] = T.Integer}
	local left = m:buildInterface(node, {value = T.Integer})
	-- Retain the actual dictionary passed to lateInit, not just a literal
	-- passed to buildInterface and converted to a different dictionary.
	local right = Interface.new(m, node)
	right:buildInKeyAsync(node, function()
		return H.builder(m, key), function()
			right:lateInit({}, fields, false, false)
		end
	end)
	assert(left:includeAll(right))
	assert(m:attachPairRelation(left, right, false) == "=")
	fields[key] = T.String
	right:getValueDict()[key] = T.String
	assert(right:getValueDict()[key] == T.Integer)
	assert(left:includeAll(right) == true)
	assert(left:assumeIncludeObject(QueryContext.new(m), right) == true)
	H.rejects("already published", function() right:lateInit({}, {}, false, false) end)

	local changed = m:buildInterface(node, {value = T.String})
	assert(right.id ~= changed.id and not left:includeAll(changed))
	assert(left:includeAll(right) and H.equivalent(left, right))
end)
