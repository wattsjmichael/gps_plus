-- Standalone Lua regression harness with mocked WoW action-bar and HUD APIs.
-- Run from ForeverVoice with: lua tests/test_action_tiles.lua
local input = assert(io.open("addon/ForeverVoice/ForeverVoice.lua", "r"))
local source = input:read("*a")
input:close()
local function section(first, last)
  local a = assert(source:find(first, 1, true))
  local b = assert(source:find(last, a, true))
  return source:sub(a, b - 1)
end

local mock = [[
local function region()
  return {
    visible = false,
    Show = function(self) self.visible = true end,
    Hide = function(self) self.visible = false end,
    SetColorTexture = function(self, r,g,b,a) self.color = {r,g,b,a} end,
    SetText = function(self, value) self.text = value end,
    SetPoint = function() end, SetAllPoints = function() end,
    SetTextColor = function() end, SetVertexColor = function() end,
    SetAlpha = function() end,
  }
end
local function makeButton(attributes, action)
  local b = {attrs = attributes, action = action, created = 0}
  function b:GetAttribute(key) return self.attrs[key] end
  function b:IsObjectType(kind) return kind == "Button" end
  function b:CreateTexture()
    self.created = self.created + 1
    self.tint = region()
    return self.tint
  end
  function b:CreateFontString()
    if not self.label then self.label = region(); return self.label end
    self.badge = region(); return self.badge
  end
  return b
end
local stock = makeButton({type="action", action=9}, 1)
local other = makeButton({type="action", action=2}, 2)
local custom = makeButton({type="action", action=1, state="1", ["labtype-1"]="action"}, 2)
local direct = makeButton({type="macro", macrotext="/fv voice"})
local unrelated = makeButton({type="macro", macrotext="/cast Something"})
local late = makeButton({type="action", action=1})
ActionButton1, ActionButton2 = stock, other
local frames = {custom, direct, unrelated}
function EnumerateFrames(prev)
  if not prev then return frames[1] end
  for i, frame in ipairs(frames) do if frame == prev then return frames[i+1] end end
end
local combat = false
function InCombatLockdown() return combat end
function GetActionInfo(slot)
  if slot == 1 then return "macro", 5 end
  if slot == 2 then return "macro", 6 end
  if slot == 3 then return "spell", 5 end
  return "spell", 9
end
function GetMacroInfo(id)
  if id == 5 or id == "FV StartSend" then return "FV StartSend", 1, "/fv voice" end
  if id == 6 then return "Other", 2, "/cast Something" end
end
function GetActionText(slot) return slot == 1 and "FV StartSend" or "Other" end
function CreateFrame()
  return {RegisterEvent=function() end, SetScript=function(self, kind, fn) self[kind] = fn end,
    SetSize=function() end, SetPoint=function() end, EnableKeyboard=function() end,
    SetPropagateKeyboardInput=function() end, Show=function() end}
end
function IsControlKeyDown() return true end
local altHeld = false
function IsAltKeyDown() return altHeld end
function IsShiftKeyDown() return true end
local overrideCount = 0
function ClearOverrideBindings() end
function SetOverrideBindingClick() overrideCount = overrideCount + 1 end
local function setting(key) return key end
ForeverVoiceDB = {hotbarEnabled=true}
local state, channel, preview = "idle", "guild", false
local function channelInfo(ch) return {label=ch == "party" and "P" or "G"} end
local icon = region()
icon.mic, icon.dot, icon.badge = region(), region(), {text=region()}
local pulse = {IsPlaying=function() return false end, Play=function() end, Stop=function() end}
]]
local checks = [[
applyVisualState()
assert(stock.created == 1 and custom.created == 1 and not stock.tint.visible and stock.badge.visible and stock.badge.text == "G")
state = "recording"; applyVisualState()
assert(stock.tint.visible and stock.label.text == "REC G" and not stock.badge.visible and not icon.visible)
assert(custom.tint.visible and direct.tint.visible and stock.tint.color[1] > stock.tint.color[2])
assert(not other.tint.visible and not unrelated.tint.visible)
combat = true
stock.action = 3; custom.attrs.action = 2
refreshVoiceTiles()
assert(not stock.tint.visible and not custom.tint.visible)
stock.action = 1; custom.attrs.action = 1
state = "transcribing"; applyVisualState()
assert(stock.tint.visible and stock.label.text == "..." and custom.tint.visible and not icon.visible)
assert(stock.tint.color[2] > 0.3)
table.insert(frames, late); tilesDirty = true
refreshVoiceTiles(); assert(late.created == 0)
combat = false; refreshVoiceTiles(); assert(late.tint.visible)
state = "idle"; applyVisualState()
assert(not stock.tint.visible and not custom.tint.visible and not late.tint.visible and not icon.visible)
assert(stock.badge.visible and stock.badge.text == "G" and not other.badge.visible)
ForeverVoiceDB.hotbarEnabled = false; state = "recording"; applyVisualState()
assert(icon.visible and not stock.tint.visible and not custom.tint.visible)
ForeverVoiceDB.hotbarEnabled = true
bridge.OnKeyDown(bridge, "F7")
assert(state == "recording" and channel == "party" and overrideCount == 0 and not icon.visible)
bridge.OnKeyDown(bridge, "UP")
assert(state == "idle" and channel == "guild" and ForeverVoiceDB.voiceChannel == "guild")
assert(stock.badge.visible and stock.badge.text == "G" and not stock.tint.visible)
altHeld = true; bridge.OnKeyDown(bridge, "F7"); assert(state == "idle" and channel == "guild")
altHeld = false; bridge.OnKeyDown(bridge, "F4"); assert(state == "idle" and channel == "guild")
ForeverVoiceDB.hotbarEnabled = false
bridge.OnKeyDown(bridge, "F7")
assert(state == "recording" and overrideCount == 4 and icon.visible)
print("Action tile regression checks passed")
]]
assert(load(mock .. section("local HOTBAR_MACRO", "local hotbarSequence") .. section("local refreshVoiceTiles", "-- Explicit action-bar macro") ..
  section("-- Recording-only D-pad suppression", "-- Smart channel choices") ..
  section("-- Voice tile rendering:", "local controllerCapture =") .. checks))()
