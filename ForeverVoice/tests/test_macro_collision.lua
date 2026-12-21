local file = assert(io.open("addon/ForeverVoice/ForeverVoice.lua", "r"))
local src = file:read("*a"); file:close()
local function section(a,b)
  local x = assert(src:find(a,1,true)); local y = assert(src:find(b,x,true))
  return src:sub(x,y-1)
end
local mock = [[
local entries, names, picked, created = {}, {}, nil, 0
local function add(name, body)
  local id = #entries + 1
  entries[id] = {name, body}; names[name] = id
  return id
end
function GetMacroInfo(index)
  local e = entries[index]; if e then return e[1], 123, e[2] end
end
function GetMacroBody(index) return entries[index] and entries[index][2] end
function GetMacroIndexByName(name) return names[name] or 0 end
function CreateMacro(name, icon, body) created = created+1; return add(name, body) end
function PickupMacro(index) picked = index end
function GetCursorInfo() if picked then return "macro", picked end end
local icon = {mic={GetTextureFileID=function() return 123 end}}
ForeverVoiceDB = {}
local function chatNotice() end
local function updateHotbarMarker() end
]]
local checks = [[
local old = add("FV StartSend", "/cast Something")
pickupHotbarMacro()
assert(created == 1 and picked ~= old and entries[old][2] == "/cast Something")
assert(entries[picked][2] == "/fv voice" and ForeverVoiceDB.hotbarEnabled)
local valid = picked; picked = nil
pickupHotbarMacro()
assert(created == 1 and picked == valid)
entries[old][2] = "  /FV   voice\r\n"
picked = nil
pickupHotbarMacro()
assert(created == 1 and picked == old)
assert(not isVoiceBody("/fv voice\n/cast Something"))
assert(not isVoiceBody("/fv voice extra"))
print("Macro collision regression checks passed")
]]
assert(load(mock .. section("local HOTBAR_MACRO", "local hotbarSequence") ..
  section("local function pickupHotbarMacro()", "local function hotbarPress()") .. checks))()
