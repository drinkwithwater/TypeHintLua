local function add(price, fee)
	return price + fee
end

local subtotal = add(18, 2)
assert(subtotal == 20)
assert(add(add(3, 5), subtotal) == 28)
print("ok")
