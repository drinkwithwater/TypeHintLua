local H = require "goal.support"

H.probe("G19", function(m, node)
	local T = m.type
	local function fn(input, output) return m:checkedFn(input):Ret(output) end
	local function includes(outer, inner)
		assert(outer:includeAll(inner) and not inner:includeAll(outer))
	end

	-- Isolate parameter and return variance before changing both together.
	local identity = fn(T.Integer, T.Integer)
	local acceptsNumbers = fn(T.Number, T.Integer)
	local returnsNumbers = fn(T.Integer, T.Number)
	includes(identity, acceptsNumbers)
	includes(returnsNumbers, identity)
	includes(returnsNumbers, acceptsNumbers)

	local text = fn(T.String, T.String)
	local third = fn(T.False, T.False)
	local union = m:checkedUnion(identity, text)
	assert(union:includeAll(identity) and union:includeAll(text))
	assert(union:intersectSome(T.AnyFunction) and T.AnyFunction:intersectSome(union))
	assert(union:safeIntersect(T.AnyFunction) == union)
	assert(not union:intersectSome(third) and not third:intersectSome(union))
	assert(union:safeIntersect(third):isNever() and third:safeIntersect(union):isNever())
	H.rejects("already published", function() union:putAwait(third) end)
	assert(not union:includeAll(third))

	local any = m:checkedUnion(T.AnyFunction, identity, text)
	assert(any == T.AnyFunction and any:includeAll(identity) and any:includeAll(third))
	local open = m:newNativeOpenFunction()
	assert(m:checkedUnion(open, any) == any and m:checkedUnion(any, open) == any)
	for _, literal in ipairs({m:Literal(1.25), m:Literal("one")}) do
		assert(m:checkedUnion(literal, literal) == literal)
	end
	local broad = m:buildInterface(node, {x = T.Integer})
	local narrow = m:buildInterface(node, {x = T.Integer, y = T.String})
	assert(m:checkedUnion(narrow, broad) == broad and m:checkedUnion(broad, narrow) == broad)
	assert(m:checkedUnion(acceptsNumbers, identity) == identity)
end)
