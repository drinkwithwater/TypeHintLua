-- The CLI and this batch use the same ParseEnv.compile function. Never run module bodies here.
local parser = require "thlua.code.ParseEnv"
local json = require "thlua.server.json"
local function read(path)
	local f = assert(io.open(path, "rb"))
	local data = assert(f:read("a"))
	f:close()
	return data
end
local result = json.array({})
for i, item in ipairs(json.decode(read(arg[1]))) do
	local path = item.path
	local source = read(path)
	local code, reason = parser.compile(source, path)
	local row = {path=path}
	if not code then
		row.failure = assert(reason)
	else
		local fn, err = load(code, "@" .. path, "t", {})
		if not fn then
			row.failure = assert(err)
		else
			row.bytes = #code
			local out = assert(io.open(item.out, "wb"))
			assert(out:write(code))
			assert(out:close())
		end
	end
	result[i] = row
end
print(json.encode(result))
