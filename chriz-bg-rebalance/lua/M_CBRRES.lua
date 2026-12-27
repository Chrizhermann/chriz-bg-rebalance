-- Party physical resistance: full value through 80, half value above it.
-- Installed component 310 uses a 90% ceiling. A future 95% option needs a
-- pre-clamp engine integration; changing this constant alone is NOT enough.
-- Short immunity windows stay uncapped: while one timed effect by itself
-- grants 100% to a damage type (e.g. SCS Divine Protection), that type keeps
-- its native value. The window is read from the effect list on every stats
-- rebuild, so it lasts exactly as long as the engine keeps that effect.
-- Nothing is written to CRE base stats, effects, locals or saved games.
-- LuaJIT / Lua 5.1 compatible; use EEex's bit helpers, not Lua 5.3 operators.
local cap = %CBR_RES_CAP%
local markerState = %CBR_RES_STATE%

CBRPhysRes = CBRPhysRes or {apiVersion = 1, failed = false, registered = false, enabled = true}
local state = CBRPhysRes
state.apiVersion, state.failed = 1, false
if state.enabled == nil then state.enabled = true end
state.logged = state.logged or {}
local rawByPortrait = {}
local function report(reason)
    reason = tostring(reason)
    if state.logged[reason] then return end
    state.logged[reason] = true
    print("CBR physical resistance: unavailable sprite field; continuing. " .. reason)
end
local function fail(reason)
    if state.failed then return end
    state.failed = true
    print("CBR physical resistance: disabled; restart through InfinityLoader after checking EEex. " .. tostring(reason))
end

local function integer(value)
    return type(value) == "number" and value == value
        and value ~= math.huge and value ~= -math.huge
        and value == math.floor(value)
end

if not integer(cap) or (cap ~= 90 and cap ~= 95)
        or not integer(markerState) or markerState < 0 or markerState > 255 then
    fail("Invalid component configuration.")
    return
end
state.cap, state.markerState = cap, markerState

function state.Transform(value)
    if not integer(value) then return value end
    if value <= 80 then return value end
    return math.min(cap, 80 + math.floor((value - 80) / 2))
end

local required = {
    "EEex_Opcode_AddListsResolvedListener", "EEex_Sprite_GetPortraitIndex",
    "EEex_Utility_IterateCPtrList", "EEex_BAnd", "EEex_BOr", "EEex_LShift",
}
for _, name in ipairs(required) do
    if type(_G[name]) ~= "function" then
        fail("Missing " .. name .. ".")
        return
    end
end

local markerWord = math.floor(markerState / 32)
local markerMask = EEex_LShift(1, markerState % 32)
local fields = {
    "m_nResistSlashing", "m_nResistCrushing", "m_nResistPiercing", "m_nResistMissile",
}
-- Opcodes 86-89 set these four stats, in the order of `fields`.
local fieldOfOpcode = {[86] = 1, [87] = 2, [88] = 3, [89] = 4}
-- The engine stores an applied limited duration as an absolute expiry (4096).
-- Equipped (2), permanent (1, 9) and still-delayed effects never qualify.
local ABSOLUTE_EXPIRY = 4096

-- Which damage types a short immunity window covers right now. Only the
-- timed list is read: items and permanent passives are stacking sources.
-- A window is one effect that alone reaches 100: an increment (mode 0) or
-- a set (mode 1) of at least 100. A percentage (mode 2) never qualifies.
-- An EFF wrapped by opcode 177 is not inspected and stays capped.
local function immunityWindows(sprite)
    local list = assert(sprite.m_timedEffectList, "Timed effect list unavailable.")
    local windows = {}
    EEex_Utility_IterateCPtrList(list, function(effect)
        local opcode = effect.m_effectId
        local index = fieldOfOpcode[opcode]
        if index == nil or windows[index] then return end
        local amount, mode = effect.m_effectAmount, effect.m_dWFlags
        local timing, done = effect.m_durationType, effect.m_done
        if integer(amount) and (mode == 0 or mode == 1) and amount >= 100
                and timing == ABSOLUTE_EXPIRY and (done == 0 or done == false) then
            windows[index] = true
            return windows[1] and windows[2] and windows[3] and windows[4]
        end
    end)
    return windows
end

local function apply(sprite)
    -- Allegiance is not party membership: allies/summons are excluded, while
    -- a charmed roster member remains subject to the same player rule.
    local portrait = EEex_Sprite_GetPortraitIndex(sprite)
    if not integer(portrait) or portrait < 0 or portrait > 5 then return end

    -- Write the block being rebuilt, not getActiveStats(): during effect
    -- processing that helper can return the PREVIOUS snapshot (m_tempStats).
    local stats = assert(sprite.m_derivedStats, "Derived stats unavailable.")
    local states = assert(stats.m_spellStates, "Spell-state array unavailable.")
    local word = states:get(markerWord)
    assert(integer(word), "Invalid spell-state word.")
    if EEex_BAnd(word, markerMask) ~= 0 then return end

    -- Read each channel before applying the curve to the readable values.
    local before, after, lowered = {}, {}, false
    for i, field in ipairs(fields) do
        before[i] = stats[field]
        after[i] = state.Transform(before[i])
        if integer(before[i]) then
            lowered = lowered or after[i] ~= before[i]
        else
            report(field)
        end
    end
    -- Only a value the curve would lower needs the effect-list scan.
    if lowered then
        local windows = immunityWindows(sprite)
        for i = 1, #fields do
            if windows[i] then after[i] = before[i] end
        end
    end

    -- ListsResolved also runs on passes which did not rebuild stats. The
    -- private bit lives in THIS block and is cleared by the engine rebuild.
    -- Without it, repeated callbacks would shrink 100 -> 90 -> 85 -> ...
    states:set(markerWord, EEex_BOr(word, markerMask))
    assert(EEex_BAnd(stats.m_spellStates:get(markerWord), markerMask) ~= 0,
        "Rebuild marker did not persist.")
    local ok, reason = pcall(function()
        local changed = false
        for i, field in ipairs(fields) do
            if integer(after[i]) and before[i] ~= after[i] then
                stats[field] = after[i]
                changed = true
            end
        end
        if changed then
            rawByPortrait[portrait] = {before[1], before[2], before[3], before[4]}
        else
            rawByPortrait[portrait] = nil
        end
    end)
    if not ok then
        -- Defensive recovery if a binding rejects a write mid-update. Try
        -- every field even if one setter remains broken. Later callbacks retry;
        -- never leave the marker claiming a successful update.
        local restored = true
        for i, field in ipairs(fields) do
            local reset = pcall(function() stats[field] = before[i] end)
            restored = restored and reset
        end
        local reset = pcall(function() stats.m_spellStates:set(markerWord, word) end)
        if not (restored and reset) then
            error("Resistance write failed and rollback was incomplete: " .. tostring(reason))
        end
        error(reason)
    end
end

local function normalizeFlag(val, defaultVal)
    if val == nil then return defaultVal end
    if type(val) == "boolean" then return val and 1 or 0 end
    local n = tonumber(val)
    if n == nil then return defaultVal end
    return (n ~= 0) and 1 or 0
end

local function clearMarkerBit(states, word)
    if EEex_BAnd(word, markerMask) == 0 then return end
    local cleared
    if type(_G.EEex_BNot) == "function" then
        cleared = EEex_BAnd(word, _G.EEex_BNot(markerMask))
    else
        cleared = word - markerMask
    end
    states:set(markerWord, cleared)
end

local function challengeModeDefinesPhysCap()
    local chm = _G.CBRCHM
    return type(chm) == "table" and type(chm.OPTION_DEFAULTS) == "table"
        and chm.OPTION_DEFAULTS.PhysicalResCap ~= nil
end

local function challengeModeActive()
    local chm = _G.CBRCHM
    if not challengeModeDefinesPhysCap() then return false end
    if type(chm.IsActive) == "function" then
        local ok, active = pcall(chm.IsActive)
        return ok and active == true
    end
    return true
end

function state.LoadPreference()
    if type(_G.Infinity_GetINIValue) == "function" then
        local ok, val = pcall(_G.Infinity_GetINIValue, "Gameplay", "PhysicalResCap", 1)
        if ok and val ~= nil then
            state.enabled = normalizeFlag(val, 1) ~= 0
        end
    end
    return state.enabled ~= false
end

function state.IsEnabled()
    if challengeModeActive() and type(_G.CBRCHM.IsRuleActive) == "function" then
        local ok, active = pcall(_G.CBRCHM.IsRuleActive, "PhysicalResCap")
        if ok then return active == true end
    end
    return state.enabled ~= false
end

local function refreshPortrait(portrait, active)
    if type(_G.EEex_Sprite_GetInPortrait) ~= "function" then return end
    local okGet, sprite = pcall(_G.EEex_Sprite_GetInPortrait, portrait)
    if not okGet or sprite == nil then
        rawByPortrait[portrait] = nil
        return
    end
    if active then
        if not state.failed then
            pcall(state.Apply, sprite)
        end
        pcall(function() sprite.m_bAllowEffectListCall = 1 end)
        return
    end
    pcall(function()
        local stats = sprite.m_derivedStats
        local states = stats and stats.m_spellStates
        if stats and states then
            local word = states:get(markerWord)
            if integer(word) and EEex_BAnd(word, markerMask) ~= 0 then
                local saved = rawByPortrait[portrait]
                if saved then
                    for i, field in ipairs(fields) do
                        if integer(saved[i]) then stats[field] = saved[i] end
                    end
                end
                clearMarkerBit(states, word)
            end
        end
        rawByPortrait[portrait] = nil
        sprite.m_bAllowEffectListCall = 1
    end)
end

local function syncChallengeMode(active)
    if not challengeModeActive() then return end
    local chm = _G.CBRCHM
    if type(chm.SetOption) == "function" then
        local ok, cur = false, nil
        if type(chm.GetOption) == "function" then
            ok, cur = pcall(chm.GetOption, "PhysicalResCap")
        end
        local want = active and 1 or 0
        if not ok or normalizeFlag(cur, -1) ~= want then
            pcall(chm.SetOption, "PhysicalResCap", want)
            if type(_G.EEex_Options_Get) == "function" then
                pcall(function()
                    local opt = _G.EEex_Options_Get("CBRCHM_PhysicalResCap")
                    if opt then
                        if opt._set then opt:_set(want, true) end
                        if opt._setWorkingValue then opt:_setWorkingValue(want) end
                    end
                end)
            end
        end
    end
end

function state.SetEnabled(flag, fromChallengeSync)
    local active = normalizeFlag(flag, 1) ~= 0
    state.enabled = active
    if not fromChallengeSync then
        if type(_G.Infinity_SetINIValue) == "function" then
            pcall(_G.Infinity_SetINIValue, "Gameplay", "PhysicalResCap", active and 1 or 0)
        end
        syncChallengeMode(active)
    end
    for portrait = 0, 5 do
        refreshPortrait(portrait, active)
    end
    return active
end

function state.Apply(sprite)
    if state.failed or not state.IsEnabled() then return end
    local ok, reason = pcall(apply, sprite)
    if not ok then report(reason) end
end

local function cbrresDetectLang()
    if type(_G.Infinity_GetINIString) == "function" then
        local ok, lang = pcall(_G.Infinity_GetINIString, "Language", "Text", "en_US")
        if ok and type(lang) == "string" and lang:sub(1, 2):lower() == "de" then
            return "de"
        end
    end
    return "en"
end

local function cbrresPopulateStrings()
    _G.uiStrings = _G.uiStrings or {}
    local u = _G.uiStrings
    if cbrresDetectLang() == "de" then
        u.CBR_Gameplay_Tab = "Gameplay & Regeln"
        u.CBRRES_Enabled = "Physische Resistenz-Deckelung (80% -> " .. tostring(cap) .. "%)"
        u.CBRRES_Enabled_Desc = "Halbiert physische Schadensresistenz der Gruppe \195\188ber 80% bis maximal " .. tostring(cap) .. "%. Kurze Voll-Immunit\195\164tsfenster bleiben unver\195\164ndert. \195\132nderungen wirken sofort (auch in der Pause)."
    else
        u.CBR_Gameplay_Tab = "Gameplay"
        u.CBRRES_Enabled = "Party Physical DR Cap (80% -> " .. tostring(cap) .. "%)"
        u.CBRRES_Enabled_Desc = "Halves party physical damage resistance above 80% up to a " .. tostring(cap) .. "% cap while keeping short full-immunity windows intact. Changes apply live immediately, even while paused."
    end
end

local function cbrresBuildEntries()
    if not (_G.EEex_Options_DisplayEntry and _G.EEex_Options_ToggleWidget) then return {} end
    local widgetOpts = nil
    if challengeModeDefinesPhysCap() and type(_G.CBRCHM.MakePurityToggleWarning) == "function" then
        widgetOpts = {
            ["toggleWarning"] = _G.CBRCHM.MakePurityToggleWarning("PhysicalResCap", function()
                return state.IsEnabled() and 1 or 0
            end),
        }
    end
    return {
        {
            _G.EEex_Options_DisplayEntry.new({
                ["optionID"] = "CBRRES_Enabled",
                ["label"] = "CBRRES_Enabled",
                ["description"] = "CBRRES_Enabled_Desc",
                ["widget"] = _G.EEex_Options_ToggleWidget.new(widgetOpts),
            }),
        },
    }
end

local function cbrresRegisterGameplaySection(section)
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
    if not hub.tabQueued and type(_G.EEex_Options_AddTab) == "function" then
        hub.tabQueued = true
        local function flushHubTab()
            if hub.tabAdded then return end
            hub.tabAdded = true
            cbrresPopulateStrings()
            local tabLabel = hub.tabLabel or "CBR_Gameplay_Tab"
            _G.EEex_Options_AddTab(tabLabel, function()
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
        if type(_G.EEex_GameState_AddInitializedListener) == "function" then
            _G.EEex_GameState_AddInitializedListener(flushHubTab)
        else
            flushHubTab()
        end
    end
end

local function cbrresRegisterOptions()
    cbrresPopulateStrings()
    if type(_G.EEex_Menu_AddTranslationLoadedListener) == "function" then
        pcall(_G.EEex_Menu_AddTranslationLoadedListener, cbrresPopulateStrings)
    end
    if type(_G.EEex_Menu_AddAfterMainFileLoadedListener) == "function" then
        pcall(_G.EEex_Menu_AddAfterMainFileLoadedListener, cbrresPopulateStrings)
    end
    if not (_G.EEex_Options_Register and _G.EEex_Options_Option and _G.EEex_Options_DisplayEntry
        and _G.EEex_Options_ToggleType and _G.EEex_Options_ToggleWidget
        and _G.EEex_Options_ClampedAccessor and _G.EEex_Options_NumberLuaStorage) then
        state.LoadPreference()
        return
    end
    local opt = _G.EEex_Options_Register("CBRRES_Enabled", _G.EEex_Options_Option.new({
        ["default"] = 1,
        ["type"] = _G.EEex_Options_ToggleType.new(),
        ["accessor"] = _G.EEex_Options_ClampedAccessor.new({ ["min"] = 0, ["max"] = 1 }),
        ["storage"] = _G.EEex_Options_NumberLuaStorage.new({
            ["section"] = "Gameplay",
            ["key"] = "PhysicalResCap",
        }),
        ["onChange"] = function(self)
            local ok, val = pcall(function() return self:get() end)
            if ok and val ~= nil then
                state.SetEnabled(val, false)
            end
        end,
    }))
    if opt and type(opt.get) == "function" then
        local ok, cur = pcall(function() return opt:get() end)
        if ok and cur ~= nil then
            state.enabled = normalizeFlag(cur, 1) ~= 0
        end
    end
    cbrresRegisterGameplaySection({
        id = "cbr_physical_res_cap",
        provider = cbrresBuildEntries,
    })
end

-- Reloading the module keeps one callback calling the current implementation.
if not state.registered and not state.failed then
    local ok, reason = pcall(EEex_Opcode_AddListsResolvedListener, function(sprite)
        state.Apply(sprite)
    end)
    if ok then state.registered = true else fail(reason) end
end
if not state.failed then
    if not state.destroyHooked and type(_G.EEex_GameState_AddDestroyedListener) == "function" then
        state.destroyHooked = true
        pcall(_G.EEex_GameState_AddDestroyedListener, function()
            rawByPortrait = {}
        end)
    end
    pcall(cbrresRegisterOptions)
end
