local ADDON_NAME = ...
ForeverVoiceDB = ForeverVoiceDB or {}

local DEFAULTS = {
  controllerToggle = "PADDUP",
  controllerModifier = "PADLTRIGGER",
  controllerUpButton = "PADDUP",
  controllerRightButton = "PADDRIGHT",
  controllerDownButton = "PADDDOWN",
  controllerLeftButton = "PADDLEFT",
  controllerUpChannel = "general",
  controllerRightChannel = "trade",
  controllerDownChannel = "reply",
  controllerLeftChannel = "party",
  firstRunComplete = false,
}

for k, v in pairs(DEFAULTS) do
  if ForeverVoiceDB[k] == nil or ForeverVoiceDB[k] == "" then
    ForeverVoiceDB[k] = v
  end
end

local function setting(key)
  local value = ForeverVoiceDB[key]
  if value == nil or value == "" then
    value = DEFAULTS[key]
    ForeverVoiceDB[key] = value
  end
  return value
end

local state = "idle"
local channel = "general"
local preview = false
local captureTarget = nil

local CHANNEL_INFO = {
  general = { label = "1", name = "General /1" },
  trade = { label = "2", name = "Trade /2" },
  party = { label = "P", name = "Party /p" },
  guild = { label = "G", name = "Guild /g" },
  say = { label = "S", name = "Say /s" },
  reply = { label = "W", name = "Reply to last whisper /r" },
  raid = { label = "R", name = "Raid /raid" },
  instance = { label = "I", name = "Instance /i" },
  custom = { label = "#", name = "Numbered channel" },
  off = { label = "-", name = "Off" },
}

if CHANNEL_INFO[ForeverVoiceDB.voiceChannel] and ForeverVoiceDB.voiceChannel ~= "off" then
  channel = ForeverVoiceDB.voiceChannel
end

local function channelInfo(which)
  if which and string.match(which, "^channel:%d+$") then
    local id = string.match(which, "^channel:(%d+)$")
    return { label = "#", name = "Channel /" .. tostring(id) }
  end
  return CHANNEL_INFO[which] or CHANNEL_INFO.general
end

local function savePosition(frame)
  local point, _, relativePoint, x, y = frame:GetPoint(1)
  ForeverVoiceDB.point = point
  ForeverVoiceDB.relativePoint = relativePoint
  ForeverVoiceDB.x = x
  ForeverVoiceDB.y = y
end

-- HUD ------------------------------------------------------------------------
local icon = CreateFrame("Frame", "ForeverVoiceStatusIcon", UIParent, "BackdropTemplate")
icon:SetSize(44, 44)
icon:SetFrameStrata("HIGH")
icon:SetClampedToScreen(true)
icon:SetMovable(true)
icon:EnableMouse(true)
icon:RegisterForDrag("LeftButton")
icon:SetBackdrop({
  bgFile = "Interface\\Buttons\\WHITE8X8",
  edgeFile = "Interface\\Buttons\\WHITE8X8",
  edgeSize = 1,
})
icon:SetBackdropColor(0.04, 0.04, 0.04, 0.88)
icon:SetBackdropBorderColor(0.25, 0.25, 0.25, 1)

if ForeverVoiceDB.point then
  icon:SetPoint(
    ForeverVoiceDB.point, UIParent,
    ForeverVoiceDB.relativePoint or ForeverVoiceDB.point,
    ForeverVoiceDB.x or 0, ForeverVoiceDB.y or 0
  )
else
  icon:SetPoint("TOP", UIParent, "TOP", 0, -105)
end

icon:SetScript("OnDragStart", function(self) self:StartMoving() end)
icon:SetScript("OnDragStop", function(self)
  self:StopMovingOrSizing()
  savePosition(self)
end)

icon.mic = icon:CreateTexture(nil, "ARTWORK")
icon.mic:SetSize(27, 27)
icon.mic:SetPoint("CENTER")
icon.mic:SetTexture("Interface\\COMMON\\VoiceChat-Speaker")

icon.badge = CreateFrame("Frame", nil, icon, "BackdropTemplate")
icon.badge:SetSize(18, 18)
icon.badge:SetPoint("BOTTOMRIGHT", icon, "BOTTOMRIGHT", 4, -4)
icon.badge:SetBackdrop({
  bgFile = "Interface\\Buttons\\WHITE8X8",
  edgeFile = "Interface\\Buttons\\WHITE8X8",
  edgeSize = 1,
})
icon.badge:SetBackdropColor(0.05, 0.05, 0.05, 0.96)
icon.badge:SetBackdropBorderColor(0.7, 0.7, 0.7, 1)
icon.badge.text = icon.badge:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
icon.badge.text:SetPoint("CENTER")

icon.dot = icon:CreateTexture(nil, "OVERLAY")
icon.dot:SetSize(9, 9)
icon.dot:SetPoint("TOPLEFT", icon, "TOPLEFT", 4, -4)
icon.dot:SetTexture("Interface\\Buttons\\WHITE8X8")

local pulse = icon:CreateAnimationGroup()
pulse:SetLooping("BOUNCE")
local fade = pulse:CreateAnimation("Alpha")
fade:SetFromAlpha(1)
fade:SetToAlpha(0.35)
fade:SetDuration(0.55)
fade:SetSmoothing("IN_OUT")

local refreshVoiceTiles
local function applyVisualState()
  -- In voice-button mode the action bar is the sole recording indicator.
  -- Keep the movable HUD for legacy direct controller mode and explicit preview.
  if refreshVoiceTiles then refreshVoiceTiles() end
  if ForeverVoiceDB.hotbarEnabled == true and (state ~= "idle" or not preview) then
    if pulse:IsPlaying() then pulse:Stop() end
    icon:SetAlpha(1)
    icon:Hide()
    return
  end
  local info = channelInfo(channel)
  icon.badge.text:SetText(info.label)

  if state == "recording" then
    icon.mic:SetVertexColor(1.0, 0.25, 0.25, 1)
    icon.dot:SetColorTexture(1.0, 0.1, 0.1, 1)
    if not pulse:IsPlaying() then pulse:Play() end
    icon:Show()
  elseif state == "transcribing" then
    if pulse:IsPlaying() then pulse:Stop() end
    icon:SetAlpha(1)
    icon.mic:SetVertexColor(1.0, 0.82, 0.15, 1)
    icon.dot:SetColorTexture(1.0, 0.72, 0.0, 1)
    icon:Show()
  elseif preview then
    if pulse:IsPlaying() then pulse:Stop() end
    icon:SetAlpha(1)
    icon.mic:SetVertexColor(0.35, 0.8, 1.0, 1)
    icon.dot:SetColorTexture(0.35, 0.8, 1.0, 1)
    icon:Show()
  else
    if pulse:IsPlaying() then pulse:Stop() end
    icon:SetAlpha(1)
    icon:Hide()
  end
end

-- Explicit action-bar macro -> helper visual signal. No external API calls.
-- Visible, small, non-interactive marker; enabled when the voice action is picked up.
local HOTBAR_MACRO = "FV StartSend"
local HOTBAR_BODY = "/fv voice"
-- Never replace unrelated macros. WoW may return trailing whitespace/newlines.
local function isVoiceBody(body)
  if type(body) ~= "string" then return false end
  return body:gsub("^%s+", ""):gsub("%s+$", ""):gsub("[ \t]+", " "):lower() == HOTBAR_BODY
end
local function voiceMacroBody(index)
  if not index then return nil end
  if GetMacroBody then
    local ok, body = pcall(GetMacroBody, index)
    if ok and type(body) == "string" then return body end
  end
  if GetMacroInfo then
    local ok, _, _, body = pcall(GetMacroInfo, index)
    if ok then return body end
  end
end
local function findVoiceMacro()
  if not GetMacroIndexByName then return nil, nil end
  local names = {HOTBAR_MACRO, "ForeverVoice", "FV Voice"}
  for n = 2, 20 do table.insert(names, "FV Voice " .. n) end
  local free
  for _, name in ipairs(names) do
    local index = GetMacroIndexByName(name)
    if index and index > 0 then
      if isVoiceBody(voiceMacroBody(index)) then return index, name end
    elseif not free then free = name end
  end
  return nil, free
end
local hotbarSequence = 0
local hotbarSession = math.random(0, 255)
local function chatNotice(message)
  print("|cff69ccf0ForeverVoice|r: " .. message)
end
local hotbarMarker = CreateFrame("Frame", "ForeverVoiceHotbarMarker", UIParent)
hotbarMarker:SetSize(110, 12)
hotbarMarker:SetPoint("TOPLEFT", UIParent, "TOPLEFT", 6, -6)
hotbarMarker:SetFrameStrata("TOOLTIP")
hotbarMarker:EnableMouse(false)
local markerBackground = hotbarMarker:CreateTexture(nil, "BACKGROUND")
markerBackground:SetAllPoints()
markerBackground:SetColorTexture(0, 0, 0, 1)
local markerColors = {
  R = {1,0,0}, G = {0,1,0}, B = {0,0,1},
  ["0"] = {1,1,0}, ["1"] = {1,0,1}, W = {1,1,1}, C = {0,1,1},
}
local cells = {}
for i = 1, 21 do
  local cell = hotbarMarker:CreateTexture(nil, "ARTWORK")
  cell:SetSize(5, 8)
  cell:SetPoint("TOPLEFT", hotbarMarker, "TOPLEFT", 2 + (i-1)*5, -2)
  cells[i] = cell
end
local function updateHotbarMarker()
  local pattern = {"R", "G", "B"}
  for bit = 7, 0, -1 do
    table.insert(pattern, tostring(math.floor(hotbarSession / (2^bit)) % 2))
    table.insert(pattern, "W")
  end
  table.insert(pattern, tostring(hotbarSequence))
  table.insert(pattern, "C")
  for i, symbol in ipairs(pattern) do
    local color = markerColors[symbol]
    cells[i]:SetColorTexture(color[1], color[2], color[3], 1)
  end
  hotbarMarker:SetShown(ForeverVoiceDB.hotbarEnabled == true)
  if refreshVoiceTiles then pcall(refreshVoiceTiles) end
end

local function pickupHotbarMacro()
  if InCombatLockdown and InCombatLockdown() then
    chatNotice("Leave combat to create or drag the voice macro.")
    return
  end
  if GetCursorInfo and GetCursorInfo() then
    chatNotice("Clear the cursor first, then drag the voice macro.")
    return
  end
  if not (GetMacroIndexByName and GetMacroInfo and CreateMacro and PickupMacro) then
    chatNotice("Create a macro manually with /fv voice, then drag it to your action bar.")
    ForeverVoiceDB.hotbarEnabled = true
    updateHotbarMarker()
    return
  end
  local index, name = findVoiceMacro()
  if not index then
    if not name then
      chatNotice("No available voice macro name. Create a new macro manually with /fv voice.")
      ForeverVoiceDB.hotbarEnabled = true
      updateHotbarMarker()
      return
    end
    local textureID = tonumber(icon.mic.GetTextureFileID and icon.mic:GetTextureFileID())
    if not textureID or textureID <= 0 then textureID = 134400 end
    local ok, result = pcall(CreateMacro, name, textureID, HOTBAR_BODY, false)
    if not ok or not result or result == 0 then
      chatNotice("Could not create a macro. Free a macro slot or create one manually with /fv voice.")
      ForeverVoiceDB.hotbarEnabled = true
      updateHotbarMarker()
      return
    end
    index = result
  end
  ForeverVoiceDB.hotbarEnabled = true
  updateHotbarMarker()
  local ok = pcall(PickupMacro, index)
  if ok and (not GetCursorInfo or GetCursorInfo() == "macro") then
    chatNotice("Drop the voice button on any action bar slot.")
  else
    chatNotice("Open /macro and drag " .. tostring(name) .. " to a slot.")
  end
end

local function hotbarPress()
  if not ForeverVoiceDB.hotbarEnabled then
    chatNotice("Drag the microphone from Options > AddOns > ForeverVoice to enable the voice button.")
    return
  end
  if hotbarSequence == 1 then return end
  hotbarSequence = 1
  updateHotbarMarker()
  C_Timer.After(0.40, function()
    hotbarSequence = 0
    updateHotbarMarker()
  end)
end
updateHotbarMarker()

-- Recording-only D-pad suppression -------------------------------------------
local overrideOwner = CreateFrame("Frame", "ForeverVoiceOverrideOwner", UIParent)
CreateFrame("Button", "ForeverVoiceSwallowUp", UIParent, "SecureActionButtonTemplate")
CreateFrame("Button", "ForeverVoiceSwallowRight", UIParent, "SecureActionButtonTemplate")
CreateFrame("Button", "ForeverVoiceSwallowDown", UIParent, "SecureActionButtonTemplate")
CreateFrame("Button", "ForeverVoiceSwallowLeft", UIParent, "SecureActionButtonTemplate")

local overridesInstalled = false
local overrideDeferred = false

local function clearRecordingOverrides()
  if InCombatLockdown and InCombatLockdown() then
    overrideDeferred = true
    return false
  end
  ClearOverrideBindings(overrideOwner)
  overridesInstalled = false
  overrideDeferred = false
  return true
end

local function installRecordingOverrides()
  if InCombatLockdown and InCombatLockdown() then
    overrideDeferred = true
    print("|cffffa500ForeverVoice|r: D-pad suppression will activate when combat ends.")
    return false
  end

  ClearOverrideBindings(overrideOwner)
  SetOverrideBindingClick(overrideOwner, true, tostring(setting("controllerUpButton")), "ForeverVoiceSwallowUp", "LeftButton")
  SetOverrideBindingClick(overrideOwner, true, tostring(setting("controllerRightButton")), "ForeverVoiceSwallowRight", "LeftButton")
  SetOverrideBindingClick(overrideOwner, true, tostring(setting("controllerDownButton")), "ForeverVoiceSwallowDown", "LeftButton")
  SetOverrideBindingClick(overrideOwner, true, tostring(setting("controllerLeftButton")), "ForeverVoiceSwallowLeft", "LeftButton")
  overridesInstalled = true
  overrideDeferred = false
  return true
end

local function syncRecordingOverrides()
  if state == "recording" and ForeverVoiceDB.hotbarEnabled ~= true then
    if not overridesInstalled then installRecordingOverrides() end
  elseif overridesInstalled or overrideDeferred then
    clearRecordingOverrides()
  end
end

-- Helper -> addon bridge ------------------------------------------------------
local bridge = CreateFrame("Frame", "ForeverVoiceBridgeObserver", UIParent)
bridge:SetSize(1, 1)
bridge:SetPoint("CENTER")
bridge:EnableKeyboard(true)
bridge:SetPropagateKeyboardInput(true)
bridge:Show()

bridge:SetScript("OnKeyDown", function(_, key)
  if not (IsControlKeyDown() and IsAltKeyDown() and IsShiftKeyDown()) then return end

  if key == "F5" then state, channel = "recording", "general"
  elseif key == "F6" then state, channel = "recording", "trade"
  elseif key == "F7" then state, channel = "recording", "party"
  elseif key == "F8" then state, channel = "recording", "guild"
  elseif key == "F9" then state, channel = "recording", "say"
  elseif key == "F10" then state, channel = "recording", "reply"
  elseif key == "F11" then state, channel = "recording", "raid"
  elseif key == "F12" then state, channel = "recording", "instance"
  elseif key == "HOME" then state, channel = "recording", "custom"
  elseif key == "END" then state = "transcribing"
  elseif key == "PAGEDOWN" then state = "idle"
  elseif key == "F1" then state, channel = "idle", "general"
  elseif key == "F2" then state, channel = "idle", "trade"
  elseif key == "F3" then state, channel = "idle", "party"
  elseif key == "F4" then state, channel = "idle", "guild"
  elseif key == "INSERT" then state, channel = "idle", "say"
  elseif key == "DELETE" then state, channel = "idle", "reply"
  elseif key == "PAGEUP" then state, channel = "idle", "raid"
  elseif key == "LEFT" then state, channel = "idle", "instance"
  elseif key == "RIGHT" then state, channel = "idle", "custom"
  else return end

  ForeverVoiceDB.voiceChannel = channel
  preview = false
  applyVisualState()
  syncRecordingOverrides()
end)

-- Smart channel choices -------------------------------------------------------
local function addChoice(list, value, text)
  table.insert(list, { value = value, text = text })
end

local function channelChoices()
  local list = {}
  addChoice(list, "off", "Off")
  addChoice(list, "general", "General /1")
  addChoice(list, "trade", "Trade /2")
  addChoice(list, "say", "Say /s")
  addChoice(list, "reply", "Reply to last whisper /r")

  if IsInGroup and IsInGroup() then
    addChoice(list, "party", "Party /p")
  else
    addChoice(list, "party", "Party /p (when grouped)")
  end

  if IsInGuild and IsInGuild() then
    addChoice(list, "guild", "Guild /g")
  end

  if IsInRaid and IsInRaid() then
    addChoice(list, "raid", "Raid /raid")
  end

  local instanceGroup = false
  if IsInGroup and LE_PARTY_CATEGORY_INSTANCE then
    instanceGroup = IsInGroup(LE_PARTY_CATEGORY_INSTANCE)
  end
  if instanceGroup then
    addChoice(list, "instance", "Instance /i")
  end

  if GetChannelList then
    local raw = { GetChannelList() }
    for i = 1, #raw, 3 do
      local id = tonumber(raw[i])
      local name = raw[i + 1]
      if id and name and id > 0 then
        addChoice(list, "channel:" .. tostring(id), "#" .. tostring(id) .. " " .. tostring(name))
      end
    end
  end

  return list
end

local function choiceText(value)
  for _, item in ipairs(channelChoices()) do
    if item.value == value then return item.text end
  end
  return channelInfo(value).name
end

-- Setup / onboarding ----------------------------------------------------------
local setup = CreateFrame("Frame", "ForeverVoiceSetupFrame", UIParent, "BackdropTemplate")
setup:SetSize(560, 490)
setup:SetPoint("CENTER")
setup:SetFrameStrata("DIALOG")
setup:SetMovable(true)
setup:EnableMouse(true)
setup:RegisterForDrag("LeftButton")
setup:SetScript("OnDragStart", setup.StartMoving)
setup:SetScript("OnDragStop", setup.StopMovingOrSizing)
setup:SetBackdrop({
  bgFile = "Interface\\DialogFrame\\UI-DialogBox-Background",
  edgeFile = "Interface\\DialogFrame\\UI-DialogBox-Border",
  tile = true, tileSize = 32, edgeSize = 32,
  insets = { left = 11, right = 12, top = 12, bottom = 11 },
})
setup:Hide()

setup.title = setup:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
setup.title:SetPoint("TOP", 0, -20)
setup.title:SetText("ForeverVoice Setup")

setup.help = setup:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
setup.help:SetPoint("TOP", setup.title, "BOTTOM", 0, -7)
setup.help:SetWidth(500)
setup.help:SetText("Legacy mode only: controller binding and channel shortcuts. Voice-button mode uses spoken channels instead.")

local function label(text, x, y, template)
  local fs = setup:CreateFontString(nil, "OVERLAY", template or "GameFontNormal")
  fs:SetPoint("TOPLEFT", x, y)
  fs:SetText(text)
  return fs
end

label("1. Controller", 28, -78, "GameFontNormalLarge")
label("Legacy Voice Start / Send", 42, -112)
label("Channel Select modifier", 42, -148)

local function makeCaptureButton(dbKey, y)
  local b = CreateFrame("Button", nil, setup, "UIPanelButtonTemplate")
  b:SetSize(180, 25)
  b:SetPoint("TOPRIGHT", -35, y + 5)
  b:SetText(setting(dbKey))
  b:SetScript("OnClick", function(self)
    captureTarget = { key = dbKey, button = self }
    self:SetText("Press controller button...")
  end)
  return b
end

local voiceButton = makeCaptureButton("controllerToggle", -112)
local modifierButton = makeCaptureButton("controllerModifier", -148)

label("2. Channel slots", 28, -196, "GameFontNormalLarge")
label("Legacy mode only. Set unused directions to Off.", 42, -226, "GameFontHighlightSmall")

local slotDefs = {
  { key = "controllerUpChannel", text = "Modifier + Up", y = -258 },
  { key = "controllerRightChannel", text = "Modifier + Right", y = -294 },
  { key = "controllerDownChannel", text = "Modifier + Down", y = -330 },
  { key = "controllerLeftChannel", text = "Modifier + Left", y = -366 },
}
local slotButtons = {}

local function cycleChoice(dbKey, button)
  local choices = channelChoices()
  local current = setting(dbKey)
  local index = 0
  for i, item in ipairs(choices) do
    if item.value == current then index = i break end
  end
  index = index + 1
  if index > #choices then index = 1 end
  ForeverVoiceDB[dbKey] = choices[index].value
  button:SetText(choices[index].text)
end

for _, def in ipairs(slotDefs) do
  label(def.text, 42, def.y)
  local b = CreateFrame("Button", nil, setup, "UIPanelButtonTemplate")
  b:SetSize(230, 25)
  b:SetPoint("TOPRIGHT", -35, def.y + 5)
  b:SetText(choiceText(setting(def.key)))
  b:SetScript("OnClick", function(self) cycleChoice(def.key, self) end)
  slotButtons[def.key] = b
end

local hotbarButton = CreateFrame("Button", nil, setup, "UIPanelButtonTemplate")
hotbarButton:SetSize(270, 28)
hotbarButton:SetPoint("TOPLEFT", 42, -400)
hotbarButton:SetText("Pick up voice button")
hotbarButton:RegisterForDrag("LeftButton")
hotbarButton:SetScript("OnDragStart", pickupHotbarMacro)
hotbarButton:SetScript("OnClick", pickupHotbarMacro)

local save = CreateFrame("Button", nil, setup, "UIPanelButtonTemplate")
save:SetSize(130, 26)
save:SetPoint("BOTTOMRIGHT", -28, 20)
save:SetText("Save + Reload")
save:SetScript("OnClick", function()
  ForeverVoiceDB.firstRunComplete = true
  setup:Hide()
  ReloadUI()
end)

local close = CreateFrame("Button", nil, setup, "UIPanelButtonTemplate")
close:SetSize(85, 26)
close:SetPoint("RIGHT", save, "LEFT", -8, 0)
close:SetText("Close")
close:SetScript("OnClick", function() setup:Hide() end)

local function refreshSetup()
  voiceButton:SetText(setting("controllerToggle"))
  modifierButton:SetText(setting("controllerModifier"))
  for _, def in ipairs(slotDefs) do
    slotButtons[def.key]:SetText(choiceText(setting(def.key)))
  end
end

setup:SetScript("OnHide", function() captureTarget = nil end)

-- First-run/action-bar UI: an actual icon on the cursor, no commands needed.
local function makeVoiceIcon(parent)
  local button = CreateFrame("Button", nil, parent)
  button:SetSize(52, 52)
  button:SetNormalTexture(icon.mic:GetTexture())
  button:SetHighlightTexture("Interface\\Buttons\\ButtonHilight-Square", "ADD")
  button:RegisterForDrag("LeftButton")
  button:SetScript("OnDragStart", pickupHotbarMacro)
  button:SetScript("OnClick", pickupHotbarMacro)
  button:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    GameTooltip:SetText("ForeverVoice")
    GameTooltip:AddLine("Drag onto an action bar. Press once to record, again to send.", 1, 1, 1, true)
    GameTooltip:Show()
  end)
  button:SetScript("OnLeave", function() GameTooltip:Hide() end)
  return button
end

local function makeVoicePage(parent)
  local title = parent:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
  title:SetPoint("TOPLEFT", 24, -24)
  title:SetText("ForeverVoice")
  local microphone = makeVoiceIcon(parent)
  microphone:SetPoint("TOPLEFT", 28, -66)
  local instructions = parent:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
  instructions:SetPoint("LEFT", microphone, "RIGHT", 16, 0)
  instructions:SetWidth(290)
  instructions:SetJustifyH("LEFT")
  instructions:SetText("Drag this microphone to your action bar.\nSay e.g. Guild, hello! Press again to send.")
  local advanced = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
  advanced:SetSize(210, 25)
  advanced:SetPoint("TOPLEFT", 28, -140)
  advanced:SetText("Controller & channel settings")
  advanced:SetScript("OnClick", function()
    if parent == ForeverVoiceWelcome then parent:Hide() end
    refreshSetup()
    setup:Show()
  end)
end

local welcome = CreateFrame("Frame", "ForeverVoiceWelcome", UIParent, "BackdropTemplate")
welcome:SetSize(450, 228)
welcome:SetPoint("CENTER")
welcome:SetFrameStrata("DIALOG")
welcome:EnableMouse(true)
welcome:SetBackdrop({
  bgFile = "Interface\\DialogFrame\\UI-DialogBox-Background",
  edgeFile = "Interface\\DialogFrame\\UI-DialogBox-Border",
  edgeSize = 32, insets = { left = 11, right = 12, top = 12, bottom = 11 },
})
welcome:Hide()
makeVoicePage(welcome)
local done = CreateFrame("Button", nil, welcome, "UIPanelButtonTemplate")
done:SetSize(90, 26)
done:SetPoint("BOTTOMRIGHT", -24, 20)
done:SetText("Done")
done:SetScript("OnClick", function() welcome:Hide() end)
welcome:SetScript("OnHide", function()
  ForeverVoiceDB.voiceButtonIntroSeen = true
end)

local options = CreateFrame("Frame", "ForeverVoiceOptions", UIParent)
options.name = "ForeverVoice"
options:Hide()
makeVoicePage(options)
if Settings and Settings.RegisterCanvasLayoutCategory and Settings.RegisterAddOnCategory then
  local category = Settings.RegisterCanvasLayoutCategory(options, "ForeverVoice")
  Settings.RegisterAddOnCategory(category)
elseif InterfaceOptions_AddCategory then
  InterfaceOptions_AddCategory(options)
end

-- Voice tile rendering: our own non-interactive regions, never change the
-- original icon, macro, secure type, action or bindings.
local actionTiles = {}
local stockButtons = {}
local actionPrefixes = {"ActionButton", "MultiBarBottomLeftButton", "MultiBarBottomRightButton",
  "MultiBarRightButton", "MultiBarLeftButton", "MultiBar5Button", "MultiBar6Button", "MultiBar7Button"}
local tilesDirty = true

local function isVoiceMacro(id)
  return isVoiceBody(voiceMacroBody(id))
end

local function isVoiceAction(button)
  local kind = button.GetAttribute and button:GetAttribute("type")
  if kind == "macro" then
    return isVoiceMacro(button:GetAttribute("macro")) or isVoiceBody(button:GetAttribute("macrotext"))
  end
  if kind and kind ~= "action" then return false end
  -- ConsolePort/LibActionButton publishes the resolved current action in the
  -- secure action attribute; stock buttons may expose the current slot as .action.
  local slot = button.GetAttribute and button:GetAttribute("action")
  if stockButtons[button] or kind == nil or slot == nil then slot = button.action or slot end
  if type(slot) ~= "number" or slot <= 0 or not GetActionInfo then return false end
  local actionKind, id = GetActionInfo(slot)
  if actionKind ~= "macro" then return false end
  if isVoiceMacro(id) then return true end
  return GetActionText and isVoiceMacro(GetActionText(slot)) or false
end

local function addVoiceTile(button)
  if not button or actionTiles[button] or not button.CreateTexture or not button.CreateFontString then return end
  local tint = button:CreateTexture(nil, "OVERLAY", nil, 6)
  local artwork = button.icon or button.Icon
  if (type(artwork) == "table" or type(artwork) == "userdata") and artwork.GetObjectType and artwork:GetObjectType() == "Texture" then
    tint:SetAllPoints(artwork)
  else
    tint:SetAllPoints(button)
  end
  local label = button:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall", 7)
  label:SetPoint("CENTER", tint, "CENTER", 0, 0)
  label:SetTextColor(1, 1, 1, 1)
  local badge = button:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall", 7)
  badge:SetPoint("BOTTOMRIGHT", tint, "BOTTOMRIGHT", -2, 2)
  badge:SetTextColor(1, 1, 1, 1)
  if badge.SetShadowColor then
    badge:SetShadowColor(0, 0, 0, 1)
    badge:SetShadowOffset(1, -1)
  end
  tint:Hide()
  label:Hide()
  badge:Hide()
  actionTiles[button] = {tint = tint, label = label, badge = badge}
end

local function discoverVoiceTiles()
  -- Preallocate cosmetic layers out of combat, including buttons that may
  -- page to the voice action during combat. No enumeration on every frame.
  if InCombatLockdown and InCombatLockdown() then return end
  for _, prefix in ipairs(actionPrefixes) do
    for n = 1, 12 do
      local button = _G[prefix .. n]
      if button then
        stockButtons[button] = true
        addVoiceTile(button)
      end
    end
  end
  if EnumerateFrames then
    local frame = EnumerateFrames()
    while frame do
      if frame.IsObjectType and frame:IsObjectType("Button") and frame.GetAttribute then
        local kind = frame:GetAttribute("type")
        local labState = frame:GetAttribute("state")
        if kind == "action" or kind == "macro" or
          (labState and frame:GetAttribute("labtype-" .. tostring(labState))) then
          addVoiceTile(frame)
        end
      end
      frame = EnumerateFrames(frame)
    end
  end
  tilesDirty = false
end

refreshVoiceTiles = function()
  local enabled = ForeverVoiceDB.hotbarEnabled == true
  if enabled and tilesDirty then discoverVoiceTiles() end
  for button, tile in pairs(actionTiles) do
    local voiceButton = enabled and isVoiceAction(button)
    local active = voiceButton and (state == "recording" or state == "transcribing")
    if active then
      tile.badge:Hide()
      if state == "recording" then
        tile.tint:SetColorTexture(0.76, 0.025, 0.035, 0.88)
        tile.label:SetText("REC " .. channelInfo(channel).label)
      else
        tile.tint:SetColorTexture(0.73, 0.39, 0.02, 0.88)
        tile.label:SetText("...")
      end
      tile.tint:Show()
      tile.label:Show()
    else
      tile.tint:Hide()
      tile.label:Hide()
      if voiceButton and state == "idle" then
        tile.badge:SetText(channelInfo(channel).label)
        tile.badge:Show()
      else
        tile.badge:Hide()
      end
    end
  end
end

local elapsedTiles = 0
local tilesFrame = CreateFrame("Frame")
tilesFrame:RegisterEvent("PLAYER_LOGIN")
tilesFrame:RegisterEvent("ADDON_LOADED")
tilesFrame:RegisterEvent("PLAYER_REGEN_ENABLED")
tilesFrame:RegisterEvent("ACTIONBAR_SLOT_CHANGED")
tilesFrame:RegisterEvent("ACTIONBAR_PAGE_CHANGED")
tilesFrame:SetScript("OnEvent", function()
  tilesDirty = true
end)
tilesFrame:SetScript("OnUpdate", function(_, elapsed)
  elapsedTiles = elapsedTiles + elapsed
  if elapsedTiles >= 0.20 then
    elapsedTiles = 0
    if tilesDirty or state ~= "idle" or next(actionTiles) then refreshVoiceTiles() end
  end
end)

local controllerCapture = CreateFrame("Frame", "ForeverVoiceControllerCapture", UIParent)
controllerCapture:EnableGamePadButton(true)
controllerCapture:SetPropagateKeyboardInput(true)
controllerCapture:Show()
controllerCapture:SetScript("OnGamePadButtonDown", function(_, button)
  if not captureTarget then return end
  ForeverVoiceDB[captureTarget.key] = button
  captureTarget.button:SetText(button)
  captureTarget = nil
end)

-- Slash commands --------------------------------------------------------------
SLASH_FOREVERVOICE1 = "/fv"
SlashCmdList.FOREVERVOICE = function(msg)
  msg = (msg or ""):lower():gsub("^%s+",""):gsub("%s+$","")
  if msg == "setup" or msg == "controller" then
    refreshSetup()
    setup:Show()
  elseif msg == "hotbar" then
    pickupHotbarMacro()
  elseif msg == "voice" then
    hotbarPress()
  elseif msg == "hotbaroff" then
    ForeverVoiceDB.hotbarEnabled = false
    updateHotbarMarker()
    applyVisualState()
    chatNotice("Hotbar marker hidden. Disable Hotbar mode in the helper to restore direct control.")
  elseif msg == "show" or msg == "move" then
    preview = true
    applyVisualState()
  elseif msg == "hide" then
    preview = false
    applyVisualState()
  elseif msg == "reset" then
    icon:ClearAllPoints()
    icon:SetPoint("TOP", UIParent, "TOP", 0, -105)
    savePosition(icon)
    preview = true
    applyVisualState()
  elseif msg == "slots" then
    print("|cff69ccf0ForeverVoice|r slots:")
    print("  Up: " .. choiceText(setting("controllerUpChannel")))
    print("  Right: " .. choiceText(setting("controllerRightChannel")))
    print("  Down: " .. choiceText(setting("controllerDownChannel")))
    print("  Left: " .. choiceText(setting("controllerLeftChannel")))
  else
    print("|cff69ccf0ForeverVoice|r")
    print("/fv setup - controller + channel onboarding")
    print("/fv slots - show current channel slots")
    print("/fv hotbar - create and pick up Start/Send macro")
    print("/fv hotbaroff - hide the opt-in signal marker")
    print("/fv move - move status icon")
  end
end

-- Events ---------------------------------------------------------------------
local events = CreateFrame("Frame")
events:RegisterEvent("PLAYER_LOGIN")
events:RegisterEvent("PLAYER_REGEN_ENABLED")
events:RegisterEvent("GROUP_ROSTER_UPDATE")
events:RegisterEvent("PLAYER_GUILD_UPDATE")
events:SetScript("OnEvent", function(_, event)
  if event == "PLAYER_LOGIN" then
    state = "idle"
    preview = false
    applyVisualState()
    syncRecordingOverrides()
    C_Timer.After(1.0, function()
      if not ForeverVoiceDB.voiceButtonIntroSeen or (ForeverVoiceDB.hotbarEnabled == true and not findVoiceMacro()) then
        welcome:Show()
      end
    end)
    print("|cff69ccf0ForeverVoice|r loaded. Options > AddOns > ForeverVoice for the voice button.")
  elseif event == "PLAYER_REGEN_ENABLED" and overrideDeferred then
    syncRecordingOverrides()
  elseif setup:IsShown() then
    refreshSetup()
  end
end)
