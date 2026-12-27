local wide = (12  )
local missing = (nil  )
local exact = (wide  )
local forced = ("twelve"  )

assert(wide == 12 and exact == wide)
assert(missing == nil and forced == "twelve")
print("ok")
