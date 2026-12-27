local function firstPositive(samples)
	for i=1,#samples do
		if samples[i] <= 0 then goto continue end
		do return i, samples[i]
	end ::continue:: end
	return nil
end
local index, value = firstPositive({-4, 0, 8, 9})
assert(index == 3 and value == 8)
assert(firstPositive({0, -1}) == nil)
print("ok")
