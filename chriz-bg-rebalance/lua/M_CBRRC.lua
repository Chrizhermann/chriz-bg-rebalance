-- The clock hook belongs to the process. Loads only reset its session counters.
CBRRC = CBRRC or {}
if CBRRC.queued then return end
CBRRC.queued = true

local function cbrrcDetectLang()
    if type(Infinity_GetINIString) == "function" then
        local ok, lang = pcall(Infinity_GetINIString, "Language", "Text", "en_US")
        if ok and type(lang) == "string" and lang:sub(1, 2):lower() == "de" then
            return "de"
        end
    end
    return "en"
end

local function cbrrcPopulateStrings()
    _G.uiStrings = _G.uiStrings or {}
    local u = _G.uiStrings
    if cbrrcDetectLang() == "de" then
        u.CZQoL_TabTitle = "Chriz QoL"
        u.CBRRC_TabTitle = "Runden-Uhr"
        u.CBRRC_Enabled = "Pers\195\182nliche Runden-Uhr bei Zeitspr\195\188ngen"
        u.CBRRC_Enabled_Desc = "L\195\164sst pers\195\182nliche Runden- und Abklingzeit-Uhren (Zaubern, Angriff, Verstecken) bei Zeitspr\195\188ngen durch Rasten oder Reisen korrekt weiterlaufen. \195\132nderungen greifen sofort im laufenden Spiel."
    else
        u.CZQoL_TabTitle = "Chriz QoL"
        u.CBRRC_TabTitle = "Round Clock"
        u.CBRRC_Enabled = "Personal Round Clock Across Time Jumps"
        u.CBRRC_Enabled_Desc = "Advances personal round and action cooldown clocks (casting, attack, stealth) accurately across committed rest and travel time jumps. Changes apply live immediately."
    end
end

local function cbrrcBuildDisplayEntries()
    if not (EEex_Options_DisplayEntry and EEex_Options_ToggleWidget) then return {} end
    return {
        {
            EEex_Options_DisplayEntry.new({
                ["optionID"] = "CBRRC_Enabled",
                ["label"] = "CBRRC_Enabled",
                ["description"] = "CBRRC_Enabled_Desc",
                ["widget"] = EEex_Options_ToggleWidget.new(),
            }),
        },
    }
end

local function cbrrcRegisterSharedQoLSection(section)
    _G.CZQoL_Options = _G.CZQoL_Options or { sections = {}, tabQueued = false }
    local hub = _G.CZQoL_Options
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
            cbrrcPopulateStrings()
            local tabLabel = (#hub.sections == 1 and hub.sections[1].standaloneLabel) or "CZQoL_TabTitle"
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

local function cbrrcRegisterOptions()
    if not (EEex_Options_Register and EEex_Options_Option and EEex_Options_DisplayEntry
        and EEex_Options_ToggleType and EEex_Options_ToggleWidget
        and EEex_Options_ClampedAccessor and EEex_Options_NumberLuaStorage) then
        if type(CBRRC.LoadPreference) == "function" then
            CBRRC.LoadPreference()
        end
        return
    end
    cbrrcPopulateStrings()
    if type(EEex_Menu_AddTranslationLoadedListener) == "function" then
        pcall(EEex_Menu_AddTranslationLoadedListener, cbrrcPopulateStrings)
    end
    if type(EEex_Menu_AddAfterMainFileLoadedListener) == "function" then
        pcall(EEex_Menu_AddAfterMainFileLoadedListener, cbrrcPopulateStrings)
    end
    local opt = EEex_Options_Register("CBRRC_Enabled", EEex_Options_Option.new({
        ["default"] = 1,
        ["type"] = EEex_Options_ToggleType.new(),
        ["accessor"] = EEex_Options_ClampedAccessor.new({ ["min"] = 0, ["max"] = 1 }),
        ["storage"] = EEex_Options_NumberLuaStorage.new({
            ["section"] = "Quality of Life",
            ["key"] = "RoundClock",
        }),
        ["onChange"] = function(self)
            local ok, val = pcall(function() return self:get() end)
            if ok and val ~= nil and type(CBRRC.SetEnabled) == "function" then
                CBRRC.SetEnabled(val, true)
            end
        end,
    }))
    if opt and type(opt.get) == "function" and type(CBRRC.SetEnabled) == "function" then
        local ok, cur = pcall(function() return opt:get() end)
        if ok and cur ~= nil then
            CBRRC.SetEnabled(cur, true)
        end
    end
    cbrrcRegisterSharedQoLSection({
        id = "cbr_round_clock",
        standaloneLabel = "CBRRC_TabTitle",
        provider = cbrrcBuildDisplayEntries,
    })
end

local ok, why = pcall(function()
    assert(EEex_Active, "EEex is not active; start the game through InfinityLoader")
    assert(type(EEex_GameState_AddInitializedListener) == "function", "missing EEex_GameState_AddInitializedListener")
    assert(type(Infinity_DoFile) == "function", "missing Infinity_DoFile")
    Infinity_DoFile("CBRRC")
    assert(CBRRC.core and type(CBRRC.Start) == "function", "CBRRC.lua did not load")
    pcall(cbrrcRegisterOptions)
    EEex_GameState_AddInitializedListener(CBRRC.Start)
end)
if not ok then
    local okStr, text = pcall(tostring, why)
    if not okStr or type(text) ~= "string" then text = "unprintable error" end
    CBRRC.refused = text:gsub("[\r\n]+", " ")
    pcall(print, "[CBR Round Clock] off, the game stays native: "..CBRRC.refused)
end
