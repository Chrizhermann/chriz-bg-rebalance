-- Chriz BG Rebalance, Time Stop and Haste effect clocks (component 360): switches the correction
-- (CBRTC.lua) on once EEex reports the game state initialized, before the main menu, and keeps it
-- on across every load. Without EEex, on another executable or on anything else unexpected the
-- game stays native, and only the log says why.
if CBRTC and CBRTC.queued then return end
local function off(reason)
    print("[CBR Time Stop/Haste] off, the game stays native: "..reason)
end
if not EEex_Active then
    off("EEex is not active; start the game through InfinityLoader")
    return
end
if type(EEex_GameState_AddInitializedListener) ~= "function" then
    off("this EEex lacks EEex_GameState_AddInitializedListener")
    return
end
local loaded, why = pcall(Infinity_DoFile, "CBRTC")
if not (loaded and type(CBRTC) == "table" and CBRTC.core and type(CBRTC.Start) == "function") then
    off("CBRTC.lua did not load"..(loaded and "" or ": "..tostring(why)))
    return
end
CBRTC.queued = true

local function cbrtcDetectLang()
    if type(Infinity_GetINIString) == "function" then
        local ok, lang = pcall(Infinity_GetINIString, "Language", "Text", "en_US")
        if ok and type(lang) == "string" and lang:sub(1, 2):lower() == "de" then
            return "de"
        end
    end
    return "en"
end

local function cbrtcPopulateStrings()
    _G.uiStrings = _G.uiStrings or {}
    local u = _G.uiStrings
    if cbrtcDetectLang() == "de" then
        u.CBR_Gameplay_Tab = "Gameplay & Regeln"
        u.CBRTC_Enabled = "Fairer Zeitstopp, Hast & Verlangsamen"
        u.CBRTC_Enabled_Desc = "Pausiert Effekte eingefrorener Kreaturen w\195\164hrend Zeitstopp und h\195\164lt periodische Effekte (Gift, Krankheit, Regeneration) unter Hast und Verlangsamen im normalen Welttakt. \195\132nderungen w\195\164hrend eines laufenden Zeitstopps greifen sauber nach dessen Ende."
    else
        u.CBR_Gameplay_Tab = "Gameplay"
        u.CBRTC_Enabled = "True Time Stop, Haste & Slow Clocks"
        u.CBRTC_Enabled_Desc = "Freezes effect durations on Time-Stopped creatures and keeps periodic effects (poison, disease, regeneration) ticking at normal world time under Haste and Slow. Changes made during an active Time Stop take effect cleanly once it ends."
    end
end

local function cbrtcBuildEntries()
    if not (EEex_Options_DisplayEntry and EEex_Options_ToggleWidget) then return {} end
    return {
        {
            EEex_Options_DisplayEntry.new({
                ["optionID"] = "CBRTC_Enabled",
                ["label"] = "CBRTC_Enabled",
                ["description"] = "CBRTC_Enabled_Desc",
                ["widget"] = EEex_Options_ToggleWidget.new(),
            }),
        },
    }
end

local function cbrtcRegisterGameplaySection(section)
    _G.CBR_Gameplay_Options = _G.CBR_Gameplay_Options or { sections = {}, tabQueued = false }
    local hub = _G.CBR_Gameplay_Options
    local replaced = false
    for i = 1, #hub.sections do
        if hub.sections[i].id == section.id then
            hub.sections[i] = section
            replaced = true
            break
        end
    end
    if not replaced then
        hub.sections[#hub.sections + 1] = section
    end
    if not hub.tabQueued and type(EEex_Options_AddTab) == "function" then
        hub.tabQueued = true
        local function flushHubTab()
            if hub.tabAdded then return end
            hub.tabAdded = true
            cbrtcPopulateStrings()
            local tabLabel = hub.tabLabel or "CBR_Gameplay_Tab"
            EEex_Options_AddTab(tabLabel, function()
                local flat = {}
                for i = 1, #hub.sections do
                    local ok, secGroups = pcall(hub.sections[i].provider)
                    if ok and type(secGroups) == "table" then
                        for g = 1, #secGroups do
                            local grp = secGroups[g]
                            if type(grp) == "table" then
                                for e = 1, #grp do
                                    flat[#flat + 1] = grp[e]
                                end
                            end
                        end
                    end
                end
                local groups, cur = {}, {}
                for i = 1, #flat do
                    cur[#cur + 1] = flat[i]
                    if #cur >= 8 then
                        groups[#groups + 1] = cur
                        cur = {}
                    end
                end
                if #cur > 0 then groups[#groups + 1] = cur end
                return groups
            end)
        end
        if type(EEex_GameState_AddInitializedListener) == "function" then
            EEex_GameState_AddInitializedListener(flushHubTab)
        else
            flushHubTab()
        end
    end
end

local function cbrtcRegisterOptions()
    cbrtcPopulateStrings()
    if type(EEex_Menu_AddTranslationLoadedListener) == "function" then
        pcall(EEex_Menu_AddTranslationLoadedListener, cbrtcPopulateStrings)
    end
    if type(EEex_Menu_AddAfterMainFileLoadedListener) == "function" then
        pcall(EEex_Menu_AddAfterMainFileLoadedListener, cbrtcPopulateStrings)
    end
    if not (EEex_Options_Register and EEex_Options_Option and EEex_Options_DisplayEntry
        and EEex_Options_ToggleType and EEex_Options_ToggleWidget
        and EEex_Options_ClampedAccessor and EEex_Options_NumberLuaStorage) then
        if type(CBRTC.LoadPreference) == "function" then
            CBRTC.LoadPreference()
        end
        return
    end
    local opt = EEex_Options_Register("CBRTC_Enabled", EEex_Options_Option.new({
        ["default"] = 1,
        ["type"] = EEex_Options_ToggleType.new(),
        ["accessor"] = EEex_Options_ClampedAccessor.new({ ["min"] = 0, ["max"] = 1 }),
        ["storage"] = EEex_Options_NumberLuaStorage.new({
            ["section"] = "Gameplay",
            ["key"] = "TrueTimeStop",
        }),
        ["onChange"] = function(self)
            local ok, val = pcall(function() return self:get() end)
            if ok and val ~= nil and type(CBRTC.SetEnabled) == "function" then
                CBRTC.SetEnabled(val, true)
            end
        end,
    }))
    if opt and type(opt.get) == "function" and type(CBRTC.SetEnabled) == "function" then
        local ok, cur = pcall(function() return opt:get() end)
        if ok and cur ~= nil then
            CBRTC.SetEnabled(cur, true)
        end
    end
    cbrtcRegisterGameplaySection({
        id = "cbr_true_time_stop",
        provider = cbrtcBuildEntries,
    })
end

pcall(cbrtcRegisterOptions)
if type(EEex_Action_AddSpriteStartedActionListener) == "function" then
    pcall(EEex_Action_AddSpriteStartedActionListener, function()
        if CBRTC.pendingEnabled ~= nil and type(CBRTC.FlushPending) == "function" then
            pcall(CBRTC.FlushPending)
        end
    end)
end

-- Start() checks everything before its first change and never raises; the pcall only keeps an
-- unforeseen error out of EEex's listener loop and in the log.
EEex_GameState_AddInitializedListener(function()
    local ok, err = pcall(CBRTC.Start)
    if not ok then off(tostring(err)) end
end)
