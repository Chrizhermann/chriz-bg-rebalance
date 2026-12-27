-- Chriz Easy BG: Live-toggleable Challenge Mode runtime (Component 370).
-- Pure Lua core so offline lupa suites and live EEex 2.7.3.0 share one module.

CBRCHM = CBRCHM or {}
CBRCHM.core = true

CBRCHM.TICKS_PER_SECOND = 15
CBRCHM.ROUND_TICKS = 90              -- 1 round = 6s = 90 game ticks
CBRCHM.TIME_STOP_DURATION_TICKS = 270 -- ~18s (3 rounds) personal freeze
CBRCHM.COMBAT_END_GRACE_TICKS = 15    -- 1s grace before resetting combat trackers
CBRCHM.SKULL_TRAP_COMBAT_LIMIT = 2
CBRCHM.SKULL_TRAP_OOC_LIMIT = 1

CBRCHM.OPTION_DEFAULTS = {
    Enabled = 1,
    BlockWands = 0,        -- Optional strict mode; leave off with Rebalanced Wands (225)
    BlockTraps = 1,
    BlockWishMulti = 1,
    BlockTimeStopChain = 1,
    TimeStopNoHostile = 0, -- Optional 2e RAW hard rule; never taints purity
    LockReformInCombat = 1,
    SyncArenaLocks = 1,
    DungeonPursuit = 1,
    BlockBalthazarBargain = 1,
    NoCombatQuickLoot = 1,
    OncePerSpellLearnXP = 1,
    ChapterXpCaps = 1,
    PhysicalResCap = 1,
    StoreVigilance = 1,
}

CBRCHM.CORE_PURITY_KEYS = {
    "Enabled",
    "BlockTraps",
    "BlockWishMulti",
    "BlockTimeStopChain",
    "LockReformInCombat",
    "SyncArenaLocks",
    "BlockBalthazarBargain",
    "NoCombatQuickLoot",
    "OncePerSpellLearnXP",
    "ChapterXpCaps",
    "PhysicalResCap",
    "StoreVigilance",
}

CBRCHM._CORE_PURITY_SET = {}
for _, _k in ipairs(CBRCHM.CORE_PURITY_KEYS) do
    CBRCHM._CORE_PURITY_SET[_k] = true
end

-- Whitelisted category-35 (Wand/Rod) quest devices, bard flutes, rods, and HLAs.
CBRCHM.WAND_WHITELIST = {
    MISC5C = true,   -- Rift Device (Underdark / Demogorgon)
    BDMISC07 = true, -- SoD quest item
    BDMISC47 = true, -- SoD quest item
    BDMISX47 = true, -- SoD quest item
    PLOT02A = true, PLOT02B = true,
    PLOT03A = true, PLOT03B = true, PLOT03C = true, PLOT03D = true,
    X3WART = true, X3WROD = true,
    BRDFLUTE = true, BRDFLUT1 = true, BRDFLUT2 = true, BRDFLUT3 = true,
    C0AKEG2 = true, C0AUTT01 = true, C0AUTT02 = true, C0AUTT04 = true, C0AUTT11 = true,
    OHBREW03 = true,
    RODS01 = true, RODS02 = true, RODS02A = true, RODS03 = true, RODS06 = true,
    OHDROD = true,
}

CBRCHM.KNOWN_WANDS = {
    WAND02 = true, WAND03 = true, WAND04 = true, WAND05 = true, WAND06 = true,
    WAND07 = true, WAND08 = true, WAND09 = true, WAND10 = true, WAND11 = true,
    WAND12 = true, WAND12_ = true, WAND13 = true, WAND14 = true, WAND15 = true,
    WAND16 = true, WAND17 = true, WAND18 = true, WAND19 = true,
    TTWAND = true, BDWAND01 = true, OHDWAND1 = true, OHNWAND1 = true,
    ["RR#WND01"] = true, MISC7N = true, IRENBRCH = true, IRENPRCE = true,
    C0SWAND = true,
}

CBRCHM.SNARE_SPELLS = {
    SPCL412 = true, -- Set Snare
    SPCL414 = true, -- Set Special Snare
    SPCL910 = true, -- Set Spike Trap
    SPCL911 = true, -- Set Exploding Trap
    SPCL912 = true, -- Set Time Trap
    RA412 = true,
}

CBRCHM.WISH_SPELLS = { SPWI915 = true }
CBRCHM.WISH_SCROLLS = { SCRL9X = true }
CBRCHM.TIMESTOP_SPELLS = { SPWI909 = true }
CBRCHM.TIMESTOP_SCROLLS = { SCRL9R = true }
CBRCHM.SKULL_TRAP_SPELLS = { SPWI313 = true }
CBRCHM.SKULL_TRAP_SCROLLS = { SCRL1P = true }
CBRCHM.CLONE_SPELLS = { SPWI703 = true, SPWI804 = true }

local ACTION_ATTACK = { [3] = true, [94] = true, [98] = true, [105] = true, [134] = true }
local ACTION_SPELL = { [31] = true, [95] = true, [113] = true, [114] = true, [160] = true, [181] = true, [191] = true, [192] = true, [318] = true, [319] = true, [337] = true, [476] = true, [477] = true, [478] = true, [479] = true }
local ACTION_USE_ITEM = { [34] = true, [97] = true }
local PLAYER_EAS = { [2] = true, [3] = true, [5] = true } -- PC, FAMILIAR, CONTROLLED

local function _norm(s)
    if type(s) ~= "string" then return "" end
    return (s:gsub("%z.*", ""):match("^%s*(.-)%s*$")):upper()
end

local function _asFlag(v, default)
    if v == true then return 1 end
    if v == false then return 0 end
    local n = tonumber(v)
    if n == nil then return default end
    return (n ~= 0) and 1 or 0
end

local function _makeState()
    return {
        config = nil,
        optionsRegistered = false,
        hooksInstalled = false,
        uiHooked = false,
        inCombatSince = nil,
        outOfCombatSince = 0,
        lastAreaPtr = nil,
        skullTraps = {},            -- list of { tick, inCombat, oocSince, expired }
        wishUsedInCombat = {},      -- ownerKey -> true
        sorcererCastUsed = {},      -- ownerKey -> { [res] = true }
        sorcererPrevSlots = {},     -- ownerKey -> { [res] = availCount }
        timeStopActiveUntil = nil,
        timeStopCooldownUntil = nil,
        timeStopCasterKey = nil,
        trapSpellCache = {},        -- res -> boolean (has op252)
        wandItemCache = {},         -- res -> boolean
        lastMsgTick = {},           -- msgKey -> tick
        lastTickChecked = nil,
        timeStopWasLive = false,
        cachedCombatTick = nil,
        cachedCombatVal = nil,
        lastArenaApi = nil,
        lastArenaEnabled = nil,
        lastCbrArnEnabled = nil,
        lastCbrArnPursuit = nil,
        lastCzstlEnabled = nil,
        lastCzqlEnabled = nil,
        lastCzsxpEnabled = nil,
        lastXpCapEnabled = nil,
        lastPhysCapEnabled = nil,
        lastSyncedSaveKey = nil,
        lastSyncedSaveTick = nil,
        confirmMenuLoaded = false,
        pendingToggleFn = nil,
        taintConfirmedInSession = false,
    }
end

CBRCHM._state = CBRCHM._state or _makeState()

function CBRCHM._notify(key, text)
    local now = CBRCHM._getWorldTick() or 0
    local prev = CBRCHM._state.lastMsgTick[key]
    if prev and (now - prev) >= 0 and (now - prev) < 30 then
        return
    end
    CBRCHM._state.lastMsgTick[key] = now
    if type(_G.Infinity_DisplayString) == "function" then
        pcall(_G.Infinity_DisplayString, "[Challenge Mode] " .. text)
    end
end

function CBRCHM._getWorldTick()
    if type(CBRCHM._tickOverride) == "number" then
        return CBRCHM._tickOverride
    end
    local ok, ticks = pcall(function()
        return EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_worldTime.m_gameTime
    end)
    if ok and type(ticks) == "number" then
        return ticks
    end
    return nil
end

function CBRCHM._loadConfig()
    if CBRCHM._state.config then return CBRCHM._state.config end
    local cfg = {}
    for key, def in pairs(CBRCHM.OPTION_DEFAULTS) do
        local raw = def
        if type(_G.Infinity_GetINIValue) == "function" then
            local ok, v = pcall(_G.Infinity_GetINIValue, "Challenge Mode", key, def)
            if ok and v ~= nil and v ~= "" then raw = v end
        end
        cfg[key] = _asFlag(raw, def)
    end
    CBRCHM._state.config = cfg
    return cfg
end

function CBRCHM.GetOption(key)
    local cfg = CBRCHM._loadConfig()
    return cfg[key] ~= nil and cfg[key] or (CBRCHM.OPTION_DEFAULTS[key] or 0)
end

function CBRCHM.IsActive()
    return CBRCHM.GetOption("Enabled") == 1
end

function CBRCHM.IsRuleActive(key)
    if not CBRCHM.IsActive() then return false end
    if key == "Enabled" then return true end
    return CBRCHM.GetOption(key) == 1
end

function CBRCHM.IsCorePurityKey(key)
    return CBRCHM._CORE_PURITY_SET[key] == true
end

function CBRCHM.IsPurityEligible()
    for _, key in ipairs(CBRCHM.CORE_PURITY_KEYS) do
        if CBRCHM.GetOption(key) ~= 1 then return false end
    end
    return true
end

local function _isGermanUI()
    if type(_G.Infinity_GetINIString) ~= "function" then return false end
    local ok, lang = pcall(_G.Infinity_GetINIString, "Language", "Text", "")
    return ok and type(lang) == "string" and lang:lower():find("de_de", 1, true) ~= nil
end

function CBRCHM.GetTaintConfirmBodyText()
    if _isGermanUI() then
        return "Bist du sicher? Wenn du diese Regel deaktivierst, wird dieser Spielstand dauerhaft als 'Tainted' markiert und zählt nicht mehr als reiner Challenge-Mode-Run."
    end
    return "Are you sure? Disabling this rule will permanently mark your save as Tainted, and this playthrough will no longer count as a pure Challenge Mode run."
end

function CBRCHM.GetTaintConfirmYesText()
    return _isGermanUI() and "Deaktivieren" or "Disable & Taint Run"
end

function CBRCHM.GetTaintConfirmNoText()
    return _isGermanUI() and "Abbrechen" or "Keep Challenge Run"
end

function CBRCHM._ensureConfirmMenuLoaded()
    if CBRCHM._state.confirmMenuLoaded then return true end
    if type(_G.EEex_Menu_Eval) ~= "function" then return false end
    local ok = pcall(_G.EEex_Menu_Eval, [[
menu
{
    name 'CBRCHM_TAINT_CONFIRM'
    align center center
    modal
    ignoreEsc
    onOpen ""

    label
    {
        area 0 0 657 234
        mosaic GUIERR6
    }

    label
    {
        area 36 22 585 126
        text lua "CBRCHM.GetTaintConfirmBodyText()"
        text style "label"
        text align center center
    }

    button
    {
        name "CBRCHM_TAINT_CONFIRM_YES"
        area 20 170 302 44
        bam GUIOSTCL
        text lua "CBRCHM.GetTaintConfirmYesText()"
        text style "button"
        action "CBRCHM.OnConfirmTaintYes()"
    }

    button
    {
        name "CBRCHM_TAINT_CONFIRM_NO"
        area 335 170 302 44
        bam GUIOSTCL
        text lua "CBRCHM.GetTaintConfirmNoText()"
        text style "button"
        action "CBRCHM.OnConfirmTaintNo()"
    }
}
]])
    if ok then
        CBRCHM._state.confirmMenuLoaded = true
    end
    return ok
end

function CBRCHM.ShouldConfirmTaint(key, currentWorkingValue)
    if not CBRCHM.IsCorePurityKey(key) then return false end
    if _asFlag(currentWorkingValue, 1) ~= 1 then return false end
    if not CBRCHM._isSaveActive() then return false end
    if (tonumber(_G.EEex_GameState_GetGlobalInt and _G.EEex_GameState_GetGlobalInt("CEBG_CHALLENGE_TAINTED") or nil) or 0) ~= 0 then
        return false
    end
    if CBRCHM._state.taintConfirmedInSession then return false end
    return true
end

function CBRCHM.PromptTaintConfirm(doToggle)
    if type(doToggle) ~= "function" then return false end
    if not CBRCHM._ensureConfirmMenuLoaded() then return false end
    if type(_G.Infinity_PushMenu) ~= "function" then return false end
    CBRCHM._state.pendingToggleFn = doToggle
    local ok = pcall(_G.Infinity_PushMenu, "CBRCHM_TAINT_CONFIRM")
    if not ok then
        CBRCHM._state.pendingToggleFn = nil
        return false
    end
    return true
end

function CBRCHM.OnConfirmTaintYes()
    local fn = CBRCHM._state.pendingToggleFn
    CBRCHM._state.pendingToggleFn = nil
    CBRCHM._state.taintConfirmedInSession = true
    if type(_G.Infinity_PopMenu) == "function" then
        pcall(_G.Infinity_PopMenu, "CBRCHM_TAINT_CONFIRM")
    end
    if type(fn) == "function" then
        pcall(fn)
    end
end

function CBRCHM.OnConfirmTaintNo()
    CBRCHM._state.pendingToggleFn = nil
    if type(_G.Infinity_PopMenu) == "function" then
        pcall(_G.Infinity_PopMenu, "CBRCHM_TAINT_CONFIRM")
    end
end

function CBRCHM.MakePurityToggleWarning(key, getCurrentFn)
    return function(doToggle)
        local cur
        if type(getCurrentFn) == "function" then
            local ok, v = pcall(getCurrentFn)
            if ok then cur = v end
        end
        if cur == nil then
            cur = CBRCHM.GetOption(key)
        end
        if CBRCHM.ShouldConfirmTaint(key, cur) then
            return CBRCHM.PromptTaintConfirm(doToggle)
        end
        return false
    end
end

function CBRCHM._syncCompanionModules()
    local st = CBRCHM._state

    -- 1. Store Vigilance (Modpack 701 / CZSTL)
    local wantStore = CBRCHM.IsRuleActive("StoreVigilance") and 1 or 0
    local czstl = _G.CZSTL
    if type(czstl) == "table" and type(czstl.SetEnabled) == "function" and st.lastCzstlEnabled ~= wantStore then
        local ok = pcall(czstl.SetEnabled, wantStore, true)
        if ok then
            st.lastCzstlEnabled = wantStore
            if type(_G.EEex_Options_Get) == "function" then
                pcall(function()
                    local opt = _G.EEex_Options_Get("CZSTL_Enabled")
                    if opt then
                        if opt._set then opt:_set(wantStore, true) end
                        if opt._setWorkingValue then opt:_setWorkingValue(wantStore) end
                    end
                end)
            end
        end
    end

    -- 2. Combat Quick Loot (Modpack 696 / CZCombatQuickLoot)
    local wantQL = CBRCHM.IsRuleActive("NoCombatQuickLoot") and 1 or 0
    local czql = _G.CZCombatQuickLoot
    if type(czql) == "table" and type(czql.SetEnabled) == "function" and st.lastCzqlEnabled ~= wantQL then
        if pcall(czql.SetEnabled, wantQL) then
            st.lastCzqlEnabled = wantQL
        end
    end

    -- 3. Once-per-Spell Scribing XP (Modpack 710 / CZSpellLearnXP)
    local wantSxp = CBRCHM.IsRuleActive("OncePerSpellLearnXP") and 1 or 0
    local czsxp = _G.CZSpellLearnXP
    if type(czsxp) == "table" and type(czsxp.SetEnabled) == "function" and st.lastCzsxpEnabled ~= wantSxp then
        if pcall(czsxp.SetEnabled, wantSxp) then
            st.lastCzsxpEnabled = wantSxp
        end
    end

    -- 4. Chapter XP Caps & Bank (Modpack 650/652 / CBMBank)
    local wantXpCap = CBRCHM.IsRuleActive("ChapterXpCaps")
    _G.CBMBank_ChallengeCapActive = wantXpCap
    if st.lastXpCapEnabled ~= wantXpCap then
        if type(_G.CBMBank_OnCapToggleChanged) == "function" then
            if pcall(_G.CBMBank_OnCapToggleChanged, wantXpCap) then
                st.lastXpCapEnabled = wantXpCap
            end
        else
            st.lastXpCapEnabled = wantXpCap
        end
    end

    -- 5. Party Physical Resistance Soft-Cap (Rebalance 310 / CBRPhysRes)
    local wantPhys = CBRCHM.IsRuleActive("PhysicalResCap")
    local wantPhysVal = wantPhys and 1 or 0
    local phys = _G.CBRPhysRes
    if type(phys) == "table" and type(phys.SetEnabled) == "function" and st.lastPhysCapEnabled ~= wantPhys then
        if pcall(phys.SetEnabled, wantPhys, true) then
            st.lastPhysCapEnabled = wantPhys
            if type(_G.EEex_Options_Get) == "function" then
                pcall(function()
                    local opt = _G.EEex_Options_Get("CBRRES_Enabled")
                    if opt then
                        if opt._set then opt:_set(wantPhysVal, true) end
                        if opt._setWorkingValue then opt:_setWorkingValue(wantPhysVal) end
                    end
                end)
            end
        end
    end
end

function CBRCHM._syncArena()
    local st = CBRCHM._state
    local wantLocks = CBRCHM.IsRuleActive("SyncArenaLocks")
    local wantPursuit = CBRCHM.IsRuleActive("DungeonPursuit")

    local cbrArn = _G.CBRARN
    if type(cbrArn) == "table" and type(cbrArn.SetConfig) == "function" then
        if st.lastCbrArnEnabled ~= wantLocks or st.lastCbrArnPursuit ~= wantPursuit then
            local ok = pcall(cbrArn.SetConfig, wantLocks, wantPursuit)
            if ok then
                st.lastCbrArnEnabled = wantLocks
                st.lastCbrArnPursuit = wantPursuit
            end
        end
        -- When standalone Component 372 (CBRARN) owns Rule #24, keep BGSE arena.lua yielded.
        local api = _G._bgseArenaApi
        if api and (st.lastArenaApi ~= api or st.lastArenaEnabled ~= false) then
            local ok = pcall(function() api:setEnabled(false) end)
            if ok then
                st.lastArenaApi = api
                st.lastArenaEnabled = false
            end
        end
        return
    end

    local api = _G._bgseArenaApi
    if api then
        if st.lastArenaApi == api and st.lastArenaEnabled == wantLocks then
            return
        end
        local ok = pcall(function()
            api:setEnabled(wantLocks)
        end)
        if ok then
            st.lastArenaApi = api
            st.lastArenaEnabled = wantLocks
        end
    end
end

local function _getGlobalInt(name)
    local fn = _G.EEex_GameState_GetGlobalInt or _G.EEex_GameState_GetGlobal
    if type(fn) ~= "function" then return nil end
    local ok, v = pcall(fn, name)
    if ok then return tonumber(v) end
    return nil
end

local function _setGlobalInt(name, val)
    local fn = _G.EEex_GameState_SetGlobalInt or _G.EEex_GameState_SetGlobal
    if type(fn) ~= "function" then return false end
    return pcall(fn, name, val) == true
end

function CBRCHM._isSaveActive()
    if not (_G.EEex_GameState_GetGlobalInt or _G.EEex_GameState_GetGlobal)
        or not (_G.EEex_GameState_SetGlobalInt or _G.EEex_GameState_SetGlobal)
        or type(_G.EEex_Sprite_GetInPortrait) ~= "function" then
        return false
    end
    local ok, p0 = pcall(_G.EEex_Sprite_GetInPortrait, 0)
    return ok and p0 ~= nil
end

function CBRCHM._syncSaveGlobals(force)
    if not (_G.EEex_GameState_GetGlobalInt or _G.EEex_GameState_GetGlobal)
        or not (_G.EEex_GameState_SetGlobalInt or _G.EEex_GameState_SetGlobal)
        or type(_G.EEex_Sprite_GetInPortrait) ~= "function" then
        return
    end
    local okP0, p0 = pcall(_G.EEex_Sprite_GetInPortrait, 0)
    if not okP0 or p0 == nil then return end

    local st = CBRCHM._state
    local okId, p0Id = pcall(function() return p0.m_id end)
    local active = CBRCHM.IsActive() and 1 or 0
    local noBalth = CBRCHM.IsRuleActive("BlockBalthazarBargain") and 1 or 0
    local pureElig = CBRCHM.IsPurityEligible() and 1 or 0
    local saveKey = string.format("%s:%d:%d:%d", tostring(okId and p0Id or 0), active, noBalth, pureElig)
    local now = CBRCHM._getWorldTick()
    if not force and st.lastSyncedSaveKey == saveKey then
        if now == nil or st.lastSyncedSaveTick == nil
            or ((now - st.lastSyncedSaveTick) >= 0 and (now - st.lastSyncedSaveTick) < 75) then
            return
        end
    end

    local okSync = pcall(function()
        _setGlobalInt("CEBG_CHALLENGE_ACTIVE", active)
        _setGlobalInt("CBR_CHM_NO_BALTH_ALLY", noBalth)
        local tainted = _getGlobalInt("CEBG_CHALLENGE_TAINTED") or 0
        local pure = _getGlobalInt("CEBG_CHALLENGE_PURE") or 0
        if pureElig == 1 then
            if tainted ~= 0 then
                if pure ~= 0 then _setGlobalInt("CEBG_CHALLENGE_PURE", 0) end
            elseif pure == 0 then
                _setGlobalInt("CEBG_CHALLENGE_PURE", 1)
            end
        else
            if pure ~= 0 then _setGlobalInt("CEBG_CHALLENGE_PURE", 0) end
            if tainted == 0 then _setGlobalInt("CEBG_CHALLENGE_TAINTED", 1) end
        end
    end)
    if okSync then
        st.lastSyncedSaveKey = saveKey
        st.lastSyncedSaveTick = now
    end
end

function CBRCHM.SetOption(key, val)
    if CBRCHM.OPTION_DEFAULTS[key] == nil then return end
    local cfg = CBRCHM._loadConfig()
    local clean = _asFlag(val, CBRCHM.OPTION_DEFAULTS[key])
    cfg[key] = clean
    local st = CBRCHM._state
    st.lastTickChecked = nil
    st.cachedCombatTick = nil
    st.cachedCombatVal = nil
    st.lastArenaApi = nil
    st.lastCbrArnEnabled = nil
    st.lastCbrArnPursuit = nil
    st.lastCzstlEnabled = nil
    st.lastCzqlEnabled = nil
    st.lastCzsxpEnabled = nil
    st.lastXpCapEnabled = nil
    st.lastPhysCapEnabled = nil
    st.lastSyncedSaveKey = nil
    if type(_G.Infinity_SetINIValue) == "function" then
        pcall(_G.Infinity_SetINIValue, "Challenge Mode", key, clean)
    end
    CBRCHM._syncArena()
    CBRCHM._syncCompanionModules()
    CBRCHM._syncSaveGlobals(true)
end

local function _spriteId(sprite)
    if not sprite then return nil end
    local ok, id = pcall(function() return sprite.m_id end)
    if ok and id ~= nil then return id end
    return nil
end

local function _spriteEA(sprite)
    if type(_G.EEex_Sprite_GetEA) == "function" then
        local ok, ea = pcall(_G.EEex_Sprite_GetEA, sprite)
        if ok and type(ea) == "number" then return ea end
    end
    local ok, ea = pcall(function() return sprite.m_typeAI.m_EnemyAlly end)
    if ok and type(ea) == "number" then return ea end
    return nil
end

function CBRCHM._isPartyControlled(sprite)
    local id = _spriteId(sprite)
    if not id then return false end
    if type(_G.EEex_Sprite_GetInPortrait) == "function" then
        for i = 0, 5 do
            local ok, p = pcall(_G.EEex_Sprite_GetInPortrait, i)
            if ok and p and _spriteId(p) == id then
                return true
            end
        end
    end
    local ea = _spriteEA(sprite)
    return ea ~= nil and PLAYER_EAS[ea] == true
end

function CBRCHM._resolveOwnerKey(sprite)
    local id = _spriteId(sprite)
    -- 1. Direct portrait PCs own themselves.
    if id and type(_G.EEex_Sprite_GetInPortrait) == "function" then
        for i = 0, 5 do
            local ok, p = pcall(_G.EEex_Sprite_GetInPortrait, i)
            if ok and p and _spriteId(p) == id then
                return id
            end
        end
    end
    -- 2. Puppets / clones (Project Image / Simulacrum): PUPPETMASTERID stat 138 or m_nPuppetMasterId.
    local okStat, masterId = pcall(function()
        if sprite.getStat ~= nil then return sprite:getStat(138) end
        return sprite.m_derivedStats and sprite.m_derivedStats.m_nPuppetMasterId
    end)
    if okStat and type(masterId) == "number" and masterId > 0 then
        return masterId
    end
    -- 3. Fallback for clones: match portrait member name if EA == CONTROLLED (5).
    local ea = _spriteEA(sprite)
    if ea == 5 and type(_G.EEex_Sprite_GetInPortrait) == "function" then
        local okN, myName = pcall(function() return sprite:getName() end)
        if okN and type(myName) == "string" and myName ~= "" then
            for i = 0, 5 do
                local ok, p = pcall(_G.EEex_Sprite_GetInPortrait, i)
                if ok and p then
                    local okPN, pName = pcall(function() return p:getName() end)
                    if okPN and pName == myName then
                        return _spriteId(p) or id
                    end
                end
            end
        end
    end
    return id
end

local function _isSpriteAlive(sprite)
    local ok, stateBits = pcall(function() return sprite.m_baseStats.m_generalState end)
    if not ok or type(stateBits) ~= "number" then return true end
    if type(_G.EEex_BAnd) == "function" then
        return _G.EEex_BAnd(stateBits, 0xFC0) == 0
    end
    return (stateBits % 4096) < 64
end

local function _getParsedEnemyType()
    if CBRCHM._parsedEnemyType == nil then
        if type(_G.EEex_Object_ParseString) == "function" then
            local ok, obj = pcall(_G.EEex_Object_ParseString, "[ENEMY]")
            CBRCHM._parsedEnemyType = (ok and obj ~= nil) and obj or false
        else
            CBRCHM._parsedEnemyType = false
        end
    end
    return CBRCHM._parsedEnemyType
end

function CBRCHM._isInCombat(now)
    if type(CBRCHM._inCombatOverride) == "boolean" then
        return CBRCHM._inCombatOverride
    end
    local okCtr, ctr = pcall(function()
        return EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nCombatCounter
    end)
    if okCtr and type(ctr) == "number" and ctr > 0 then
        return true
    end
    local st = CBRCHM._state
    now = now or CBRCHM._getWorldTick()
    if now ~= nil and st.cachedCombatTick == now and st.cachedCombatVal ~= nil then
        return st.cachedCombatVal
    end
    local inCombat = false
    if type(_G.EEex_Sprite_GetInPortrait) == "function" then
        local parsedEnemy = _getParsedEnemyType()
        for i = 0, 5 do
            local ok, p = pcall(_G.EEex_Sprite_GetInPortrait, i)
            if ok and p and _isSpriteAlive(p) then
                local okArea, areaCtr = pcall(function()
                    return p.m_pArea and p.m_pArea.m_combatCounter
                end)
                if okArea and type(areaCtr) == "number" and areaCtr > 0 then
                    inCombat = true
                    break
                end
                local okCnt, cnt
                if parsedEnemy and p.countAllOfTypeInRange ~= nil then
                    okCnt, cnt = pcall(function() return p:countAllOfTypeInRange(parsedEnemy, 400) end)
                else
                    okCnt, cnt = pcall(function() return p:countAllOfTypeStringInRange("[ENEMY]", 400) end)
                end
                if okCnt and type(cnt) == "number" and cnt > 0 then
                    inCombat = true
                    break
                end
            end
        end
    end
    if now ~= nil then
        st.cachedCombatTick = now
        st.cachedCombatVal = inCombat
    end
    return inCombat
end

local function _decodeSpellId(specId)
    local n = tonumber(specId)
    if not n or n <= 0 then return "" end
    if type(_G.EEex_Resource_SpellIDToResref) == "function" then
        local ok, r = pcall(_G.EEex_Resource_SpellIDToResref, n)
        if ok and type(r) == "string" and r ~= "" then return _norm(r) end
    end
    local prefixMap = { [1] = "SPPR", [2] = "SPWI", [3] = "SPIN", [4] = "SPCL" }
    local kind = math.floor(n / 1000)
    local num = n % 1000
    local prefix = prefixMap[kind]
    if prefix then
        return string.format("%s%03d", prefix, num)
    end
    return ""
end

function CBRCHM._actionSpellRes(action)
    if not action then return "" end
    local okS, str = pcall(function()
        return action.m_string1 and action.m_string1.m_pchData and action.m_string1.m_pchData:get()
    end)
    if okS and type(str) == "string" and str ~= "" then
        return _norm(str)
    end
    local okId, specId = pcall(function() return action.m_specificID end)
    if okId and specId then
        return _decodeSpellId(specId)
    end
    return ""
end

function CBRCHM._actionItemRes(sprite, action)
    if not action then return "" end
    local okS, str = pcall(function()
        return action.m_string1 and action.m_string1.m_pchData and action.m_string1.m_pchData:get()
    end)
    if okS and type(str) == "string" and str ~= "" then
        return _norm(str)
    end
    local okSlot, slot = pcall(function() return action.m_specificID end)
    if okSlot and type(slot) == "number" and sprite then
        local okItm, res = pcall(function()
            local itm = sprite.m_equipment.m_items:get(slot)
            if not itm then return "" end
            if itm.pRes and itm.pRes.resref and itm.pRes.resref.get then
                return itm.pRes.resref:get()
            end
            return itm.m_resref and itm.m_resref:get() or ""
        end)
        if okItm and type(res) == "string" and res ~= "" then
            return _norm(res)
        end
    end
    return ""
end

function CBRCHM._isBlockedWandRes(res)
    res = _norm(res)
    if res == "" or CBRCHM.WAND_WHITELIST[res] then return false end
    if CBRCHM.KNOWN_WANDS[res] then return true end
    local cached = CBRCHM._state.wandItemCache[res]
    if cached ~= nil then return cached end
    local isWand = false
    if res:match("^WAND") or res:match("^BDWAND") or res:match("^OH.WAND") then
        isWand = true
    elseif type(_G.EEex_Resource_Demand) == "function" then
        local ok, hdr = pcall(_G.EEex_Resource_Demand, res, "ITM")
        if ok and hdr then
            local okT, itemType = pcall(function() return hdr.itemType end)
            if not okT or itemType == nil then
                okT, itemType = pcall(function() return hdr.m_itemType end)
            end
            if okT and itemType == 35 then isWand = true end
        end
    end
    CBRCHM._state.wandItemCache[res] = isWand
    return isWand
end

function CBRCHM._isSnareSpellRes(res)
    res = _norm(res)
    if res == "" then return false end
    if CBRCHM.SNARE_SPELLS[res] then return true end
    local cached = CBRCHM._state.trapSpellCache[res]
    if cached ~= nil then return cached end
    local isSnare = false
    if type(_G.EEex_Resource_Demand) == "function" and type(_G.EEex_Resource_IterateSpellAbilityEffects) == "function" then
        pcall(function()
            local spl = _G.EEex_Resource_Demand(res, "SPL")
            if spl then
                _G.EEex_Resource_IterateSpellAbilityEffects(spl, 0, function(eff)
                    if eff.effectID == 252 then isSnare = true return true end
                end)
            end
        end)
    end
    CBRCHM._state.trapSpellCache[res] = isSnare
    return isSnare
end

function CBRCHM._cancelAction(sprite, reasonKey, msg)
    local ok, didClear = pcall(function()
        if sprite.virtual_ClearActions ~= nil then
            sprite:virtual_ClearActions(false)
            return true
        end
        return false
    end)
    if not (ok and didClear) and type(_G.EEex_Action_QueueResponseStringOnAIBase) == "function" then
        pcall(_G.EEex_Action_QueueResponseStringOnAIBase, "ClearActions(Myself)", sprite)
    end
    CBRCHM._notify(reasonKey, msg)
end

function CBRCHM._pruneSkullTraps(now, inCombat)
    if inCombat == nil then inCombat = CBRCHM._isInCombat(now) end
    local kept = {}
    for _, tr in ipairs(CBRCHM._state.skullTraps) do
        if inCombat then
            -- Active combat traps survive until combat ends (or safety cap 900 ticks).
            if (now - tr.tick) < 900 then
                kept[#kept + 1] = tr
            end
        else
            tr.oocSince = tr.oocSince or tr.tick
            if (now - tr.oocSince) < CBRCHM.ROUND_TICKS then
                kept[#kept + 1] = tr
            end
        end
    end
    CBRCHM._state.skullTraps = kept
    return inCombat
end

function CBRCHM._expireAreaSkullTraps(now, inCombat)
    -- Clean expired OOC Skull Trap projectiles on current area if engine exposes them.
    if inCombat == nil then inCombat = CBRCHM._isInCombat(now) end
    if inCombat then return end
    pcall(function()
        local p0 = _G.EEex_Sprite_GetInPortrait and _G.EEex_Sprite_GetInPortrait(0)
        local area = p0 and p0.m_pArea
        local list = area and area.m_lVertSortTraps
        if not list or not _G.EEex_Utility_IterateCPtrList then return end
        _G.EEex_Utility_IterateCPtrList(list, function(node)
            -- Best-effort mark-expired on SPWI313 traps whose lifetime exceeded 1 round OOC.
            if node and node.m_resref and _norm(node.m_resref:get()) == "SPWI313" then
                if type(node.m_nTimeRemaining) == "number" and node.m_nTimeRemaining > 0 then
                    if not node._cbrchmOocMark then node._cbrchmOocMark = now end
                    if (now - node._cbrchmOocMark) >= CBRCHM.ROUND_TICKS then
                        node.m_nTimeRemaining = 0
                    end
                end
            end
        end)
    end)
end

function CBRCHM._updateTimeStopClock(now)
    local st = CBRCHM._state
    local liveStop = false
    pcall(function()
        local g = EngineGlobals.g_pBaldurChitin.m_pObjectGame
        if g and type(g.m_nTimeStopCaster) == "number" and g.m_nTimeStopCaster > 0 then
            liveStop = true
        end
    end)
    if liveStop then
        st.timeStopWasLive = true
        st.timeStopCooldownUntil = now + CBRCHM.ROUND_TICKS
    elseif st.timeStopWasLive then
        st.timeStopWasLive = false
        st.timeStopActiveUntil = nil
        st.timeStopCasterKey = nil
        st.timeStopCooldownUntil = now + CBRCHM.ROUND_TICKS
    elseif st.timeStopActiveUntil and now >= st.timeStopActiveUntil then
        st.timeStopActiveUntil = nil
        st.timeStopCasterKey = nil
    end
end

function CBRCHM._isTimeStopActive(now)
    CBRCHM._updateTimeStopClock(now)
    if CBRCHM._state.timeStopActiveUntil and now < CBRCHM._state.timeStopActiveUntil then
        return true
    end
    local ok, caster = pcall(function()
        return EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nTimeStopCaster
    end)
    return ok and type(caster) == "number" and caster > 0
end

function CBRCHM._isEnemyTargetAction(sprite, action)
    local targetObj = nil
    local okT, t = pcall(function()
        if type(_G.EEex_GameObject_Get) == "function" and type(action.m_targetID) == "number" and action.m_targetID > 0 then
            return _G.EEex_GameObject_Get(action.m_targetID)
        end
        return action.m_targetObject
    end)
    if okT then targetObj = t end
    if not targetObj then return false end
    local casterId = _spriteId(sprite)
    local targetId = _spriteId(targetObj)
    if casterId and targetId and casterId == targetId then return false end
    local tea = _spriteEA(targetObj)
    if tea == nil then return true end
    return tea >= 200 -- ENEMY (255) / EVILCUTOFF (>=200)
end

local function _enforceMemorizationCap(sprite, spellRes, maxAllowed)
    local lists = sprite and sprite.m_memorizedSpellsMage
    if not lists or type(_G.EEex_Utility_IterateCPtrList) ~= "function" then
        return
    end
    local ok, list = pcall(function() return lists:getReference(8) end) -- level 9 is index 8
    if not ok or not list then return end
    local okCnt, nCnt = pcall(function() return list.m_nCount end)
    if okCnt and type(nCnt) == "number" and nCnt == 0 then return end
    local availSeen = 0
    _G.EEex_Utility_IterateCPtrList(list, function(entry)
        local okR, id = pcall(function() return entry.m_spellId:get() end)
        if okR and _norm(id) == spellRes then
            local flags = tonumber(entry.m_flags) or 0
            local avail = (type(_G.EEex_BAnd) == "function")
                and (_G.EEex_BAnd(flags, 1) ~= 0)
                or (flags % 2 == 1)
            if avail then
                availSeen = availSeen + 1
                if availSeen > maxAllowed then
                    entry.m_flags = flags - 1 -- preserve bit 1 (flags 3 -> 2), clear available bit 0
                end
            end
        end
    end)
end

local function _checkSorcererCap(sprite, ownerKey, spellRes)
    local okC, cls = pcall(function() return sprite.m_typeAI.m_Class end)
    if not okC or cls ~= 19 then return true end -- 19 = SORCERER
    local used = CBRCHM._state.sorcererCastUsed[ownerKey]
    if used and used[spellRes] then
        return false
    end
    return true
end

local function _markSorcererCast(sprite, ownerKey, spellRes)
    local okC, cls = pcall(function() return sprite.m_typeAI.m_Class end)
    if not okC or cls ~= 19 then return end
    CBRCHM._state.sorcererCastUsed[ownerKey] = CBRCHM._state.sorcererCastUsed[ownerKey] or {}
    CBRCHM._state.sorcererCastUsed[ownerKey][spellRes] = true
end

local function _refreshSorcererRestState(sprite)
    local okC, cls = pcall(function() return sprite.m_typeAI.m_Class end)
    if not okC or cls ~= 19 then return end
    local ownerKey = CBRCHM._resolveOwnerKey(sprite)
    if not ownerKey then return end
    local okL, avail = pcall(function()
        local lvls = sprite.m_memorizedSpellsLevelMage
        local info = lvls and lvls:get(8)
        return info and tonumber(info.m_count)
    end)
    if not okL or not avail then return end
    local prev = CBRCHM._state.sorcererPrevSlots[ownerKey]
    if prev and avail > prev then
        CBRCHM._state.sorcererCastUsed[ownerKey] = {}
    end
    CBRCHM._state.sorcererPrevSlots[ownerKey] = avail
end

function CBRCHM.OnActionStarted(sprite, action)
    if not CBRCHM.IsActive() then return end
    if type(_G.Infinity_GetInCutsceneMode) == "function" and _G.Infinity_GetInCutsceneMode() then
        return
    end
    if not CBRCHM._isPartyControlled(sprite) or not action then return end

    local actionId = tonumber(action.m_actionID)
    if not actionId then return end
    local now = CBRCHM._getWorldTick() or 0
    local st = CBRCHM._state
    local ownerKey = CBRCHM._resolveOwnerKey(sprite)

    -- Refresh combat window
    local inCombat = CBRCHM._isInCombat(now)
    if inCombat then
        st.outOfCombatSince = nil
    elseif st.outOfCombatSince == nil then
        st.outOfCombatSince = now
    end
    if st.outOfCombatSince and (now - st.outOfCombatSince) >= CBRCHM.COMBAT_END_GRACE_TICKS then
        st.wishUsedInCombat = {}
    end

    -- 1. Item use actions (UseItem / UseItemSlot / UseItemPoint*)
    if ACTION_USE_ITEM[actionId] then
        local itmRes = CBRCHM._actionItemRes(sprite, action)
        if itmRes ~= "" then
            if CBRCHM.IsRuleActive("BlockWands") and CBRCHM._isBlockedWandRes(itmRes) then
                CBRCHM._cancelAction(sprite, "wand", "Wands are disabled in Challenge Mode (selling is allowed).")
                return
            end
            if CBRCHM.IsRuleActive("BlockTraps") and CBRCHM.SKULL_TRAP_SCROLLS[itmRes] then
                CBRCHM._pruneSkullTraps(now, inCombat)
                local limit = inCombat and CBRCHM.SKULL_TRAP_COMBAT_LIMIT or CBRCHM.SKULL_TRAP_OOC_LIMIT
                if #st.skullTraps >= limit then
                    CBRCHM._cancelAction(sprite, "skull", inCombat
                        and "Skull Trap is limited to 2 active traps in combat."
                        or "Skull Trap cannot be pre-stacked before combat.")
                    return
                end
                st.skullTraps[#st.skullTraps + 1] = { tick = now, inCombat = inCombat, oocSince = inCombat and nil or now }
                return
            end
            if CBRCHM.IsRuleActive("BlockWishMulti") and CBRCHM.WISH_SCROLLS[itmRes] then
                if ownerKey and st.wishUsedInCombat[ownerKey] then
                    CBRCHM._cancelAction(sprite, "wish", "At most 1 Wish per character (including clones) per combat.")
                    return
                end
                if inCombat and ownerKey then st.wishUsedInCombat[ownerKey] = true end
                return
            end
            if CBRCHM.IsRuleActive("BlockTimeStopChain") and CBRCHM.TIMESTOP_SCROLLS[itmRes] then
                if CBRCHM._isTimeStopActive(now) or (st.timeStopCooldownUntil and now < st.timeStopCooldownUntil) then
                    CBRCHM._cancelAction(sprite, "ts_chain", "Time Stop cannot be chained (1-round cooldown after ending).")
                    return
                end
                st.timeStopActiveUntil = now + CBRCHM.TIME_STOP_DURATION_TICKS
                st.timeStopCooldownUntil = st.timeStopActiveUntil + CBRCHM.ROUND_TICKS
                st.timeStopCasterKey = ownerKey
                return
            end
        end
        if CBRCHM.IsRuleActive("TimeStopNoHostile") and CBRCHM._isTimeStopActive(now)
            and CBRCHM._isEnemyTargetAction(sprite, action) then
            CBRCHM._cancelAction(sprite, "ts_hostile", "2e RAW Time Stop: hostile actions against enemies are blocked.")
            return
        end
        return
    end

    -- 2. Hostile attacks during Time Stop (optional 2e RAW rule)
    if ACTION_ATTACK[actionId] then
        if CBRCHM.IsRuleActive("TimeStopNoHostile") and CBRCHM._isTimeStopActive(now) then
            CBRCHM._cancelAction(sprite, "ts_hostile", "2e RAW Time Stop: attacks against enemies are blocked.")
        end
        return
    end

    -- 3. Spell casting actions (Spell / SpellPoint / ForceSpell / SpellNoDec / EEex_*)
    if ACTION_SPELL[actionId] then
        local spellRes = CBRCHM._actionSpellRes(action)
        if CBRCHM.IsRuleActive("BlockTraps") then
            if CBRCHM._isSnareSpellRes(spellRes) then
                CBRCHM._cancelAction(sprite, "snare", "Traps / Snares are disabled in Challenge Mode.")
                return
            end
            if CBRCHM.SKULL_TRAP_SPELLS[spellRes] then
                CBRCHM._pruneSkullTraps(now, inCombat)
                local limit = inCombat and CBRCHM.SKULL_TRAP_COMBAT_LIMIT or CBRCHM.SKULL_TRAP_OOC_LIMIT
                if #st.skullTraps >= limit then
                    CBRCHM._cancelAction(sprite, "skull", inCombat
                        and "Skull Trap is limited to 2 active traps in combat."
                        or "Skull Trap cannot be pre-stacked before combat.")
                    return
                end
                st.skullTraps[#st.skullTraps + 1] = { tick = now, inCombat = inCombat, oocSince = inCombat and nil or now }
                return
            end
        end
        if CBRCHM.IsRuleActive("BlockWishMulti") and CBRCHM.WISH_SPELLS[spellRes] then
            if ownerKey and st.wishUsedInCombat[ownerKey] then
                CBRCHM._cancelAction(sprite, "wish", "At most 1 Wish per character (including clones) per combat.")
                return
            end
            if ownerKey and not _checkSorcererCap(sprite, ownerKey, "SPWI915") then
                CBRCHM._cancelAction(sprite, "wish_mem", "Sorcerers may cast at most 1 Wish per rest.")
                return
            end
            if inCombat and ownerKey then st.wishUsedInCombat[ownerKey] = true end
            if ownerKey then _markSorcererCast(sprite, ownerKey, "SPWI915") end
            return
        end
        if CBRCHM.IsRuleActive("BlockTimeStopChain") and CBRCHM.TIMESTOP_SPELLS[spellRes] then
            if CBRCHM._isTimeStopActive(now) or (st.timeStopCooldownUntil and now < st.timeStopCooldownUntil) then
                CBRCHM._cancelAction(sprite, "ts_chain", "Time Stop cannot be chained (1-round cooldown after ending).")
                return
            end
            if ownerKey and not _checkSorcererCap(sprite, ownerKey, "SPWI909") then
                CBRCHM._cancelAction(sprite, "ts_mem", "Sorcerers may cast at most 1 Time Stop per rest.")
                return
            end
            st.timeStopActiveUntil = now + CBRCHM.TIME_STOP_DURATION_TICKS
            st.timeStopCooldownUntil = st.timeStopActiveUntil + CBRCHM.ROUND_TICKS
            st.timeStopCasterKey = ownerKey
            if ownerKey then _markSorcererCast(sprite, ownerKey, "SPWI909") end
            return
        end
        if CBRCHM.IsRuleActive("TimeStopNoHostile") and CBRCHM._isTimeStopActive(now)
            and CBRCHM._isEnemyTargetAction(sprite, action) then
            CBRCHM._cancelAction(sprite, "ts_hostile", "2e RAW Time Stop: hostile spells against enemies are blocked.")
            return
        end
    end
end

function CBRCHM.OnTick()
    local now = CBRCHM._getWorldTick() or 0
    local st = CBRCHM._state
    if st.lastTickChecked == now then return end
    st.lastTickChecked = now

    CBRCHM._syncArena()
    CBRCHM._syncCompanionModules()
    CBRCHM._syncSaveGlobals(false)
    if not CBRCHM.IsActive() then return end

    local portraits = nil
    if type(_G.EEex_Sprite_GetInPortrait) == "function" then
        portraits = {}
        for i = 0, 5 do
            local ok, p = pcall(_G.EEex_Sprite_GetInPortrait, i)
            if ok and p then
                portraits[i] = p
            end
        end
        local p0 = portraits[0]
        if p0 and type(_G.EEex_UDToPtr) == "function" and p0.m_pArea then
            local okPtr, areaPtr = pcall(_G.EEex_UDToPtr, p0.m_pArea)
            if okPtr and areaPtr then
                if st.lastAreaPtr and st.lastAreaPtr ~= areaPtr then
                    st.skullTraps = {}
                end
                st.lastAreaPtr = areaPtr
            end
        end
    end

    local hasSkullTraps = (#st.skullTraps > 0)
    local hasWishCombat = (next(st.wishUsedInCombat) ~= nil)
    if hasSkullTraps or hasWishCombat then
        local inCombat = CBRCHM._isInCombat(now)
        if hasSkullTraps then
            CBRCHM._pruneSkullTraps(now, inCombat)
            if not inCombat then
                CBRCHM._expireAreaSkullTraps(now, inCombat)
            end
        end
        if inCombat then
            st.outOfCombatSince = nil
        elseif st.outOfCombatSince == nil then
            st.outOfCombatSince = now
        end
        if st.outOfCombatSince and (now - st.outOfCombatSince) >= CBRCHM.COMBAT_END_GRACE_TICKS then
            st.wishUsedInCombat = {}
        end
    else
        st.outOfCombatSince = now
    end
    CBRCHM._updateTimeStopClock(now)

    if portraits then
        local blockWish = CBRCHM.IsRuleActive("BlockWishMulti")
        local blockTS = CBRCHM.IsRuleActive("BlockTimeStopChain")
        for i = 0, 5 do
            local p = portraits[i]
            if p then
                _refreshSorcererRestState(p)
                if blockWish then
                    _enforceMemorizationCap(p, "SPWI915", 1)
                end
                if blockTS then
                    _enforceMemorizationCap(p, "SPWI909", 1)
                end
            end
        end
    end
end

function CBRCHM._HookReformButton()
    if CBRCHM._state.uiHooked then return end
    local ok = pcall(function()
        if type(_G.characterScreen) ~= "table" then return end
        local cs = _G.characterScreen
        if not cs._cbrchmWrapped and type(cs.IsReformPartyButtonClickable) == "function" then
            local origClickable = cs.IsReformPartyButtonClickable
            local origClick = cs.OnReformPartyButtonClick
            cs.IsReformPartyButtonClickable = function(self, ...)
                if CBRCHM.IsRuleActive("LockReformInCombat") and CBRCHM._isInCombat() then
                    return false
                end
                return origClickable(self, ...)
            end
            if type(origClick) == "function" then
                cs.OnReformPartyButtonClick = function(self, ...)
                    if CBRCHM.IsRuleActive("LockReformInCombat") and CBRCHM._isInCombat() then
                        CBRCHM._notify("reform", "Cannot remove party members while in combat.")
                        return
                    end
                    return origClick(self, ...)
                end
            end
            cs._cbrchmWrapped = true
            CBRCHM._state.uiHooked = true
        end
    end)
    if not ok then CBRCHM._state.uiHooked = false end
end

function CBRCHM._populateUiStrings()
    _G.uiStrings = _G.uiStrings or {}
    local strings = {
        CBRCHM_Tab = "Challenge Mode",
        CBRCHM_Enabled = "Challenge Mode Active",
        CBRCHM_Enabled_Desc = "Master switch for Chriz Easy BG Challenge Mode. Disabling during an active run permanently clears CEBG_CHALLENGE_PURE and sets CEBG_CHALLENGE_TAINTED on the save.",
        CBRCHM_BlockWands = "Strict No-Wands Mode (Optional)",
        CBRCHM_BlockWands_Desc = "Optional classic restriction: block activating combat wands completely (leave off when playing with Rebalanced Wands). Does not affect run purity.",
        CBRCHM_BlockTraps = "Block Traps & Limit Skull Trap",
        CBRCHM_BlockTraps_Desc = "Disable Thief snares and prevent out-of-combat Skull Trap stacking (max 2 active in combat; out-of-combat traps expire after 1 round).",
        CBRCHM_BlockWishMulti = "Limit Wish (1 Mem / 1 per Combat)",
        CBRCHM_BlockWishMulti_Desc = "Cap memorized Wish to 1 per mage, 1 per rest per Sorcerer, and 1 cast per combat per owner (shared with Project Image / Simulacrum clones).",
        CBRCHM_BlockTimeStopChain = "Limit Time Stop & No Chaining",
        CBRCHM_BlockTimeStopChain_Desc = "Cap memorized Time Stop to 1 per caster and enforce a 1-round party cooldown before another Time Stop can begin.",
        CBRCHM_TimeStopNoHostile = "2e RAW Time Stop (No Hostile Actions)",
        CBRCHM_TimeStopNoHostile_Desc = "Optional strict rule: prevent attacks and offensive spells targeting enemies during Time Stop.",
        CBRCHM_LockReformInCombat = "Block Reform Party in Combat",
        CBRCHM_LockReformInCombat_Desc = "Prevent removing or dismissing party members while in combat.",
        CBRCHM_SyncArenaLocks = "Combat Exit & Boss Arena Locks",
        CBRCHM_SyncArenaLocks_Desc = "Seal boss arenas during combat, lock core dungeon transitions for 1 round on contact, and hold open exits for 1 round after offensive actions or during incoming projectiles (drives Component 372 or BGSE fallback).",
        CBRCHM_DungeonPursuit = "Dungeon Door Pursuit (Optional)",
        CBRCHM_DungeonPursuit_Desc = "Optional immersion rule: allow enemies to pursue across curated interior dungeon transitions while keeping peaceful towns, hubs, and dragon lairs blocked. Does not affect run purity.",
        CBRCHM_BlockBalthazarBargain = "Force Balthazar Boss Fight",
        CBRCHM_BlockBalthazarBargain_Desc = "Disable Ascension's peaceful persuasion and suicide exits in Amkethran so Balthazar must be fought.",
        CBRCHM_NoCombatQuickLoot = "Block Quick Loot in Combat",
        CBRCHM_NoCombatQuickLoot_Desc = "Closes and blocks the Quick Loot ground bar during combat (requires Modpack 696). Disabling mid-run taints pure run status.",
        CBRCHM_OncePerSpellLearnXP = "Once-per-Spell Scribing XP",
        CBRCHM_OncePerSpellLearnXP_Desc = "Grants spell-learning XP at most once per character and spell, stopping erase/re-learn loops (requires Modpack 710). Disabling mid-run taints pure run status.",
        CBRCHM_ChapterXpCaps = "Chapter XP Caps & XP Bank",
        CBRCHM_ChapterXpCaps_Desc = "Enforces chapter XP limits and holds excess XP safely inside each character's Class-tab XP Bank until the next chapter (requires Modpack 650/652). Disabling mid-run pauses caps and taints pure run status.",
        CBRCHM_PhysicalResCap = "Party Physical DR Cap (80->90%)",
        CBRCHM_PhysicalResCap_Desc = "Halves party physical damage resistance above 80% up to a 90% cap while keeping short full-immunity windows intact (requires Rebalance 310; updates on next stat refresh). Disabling mid-run taints pure run status.",
        CBRCHM_StoreVigilance = "Store Vigilance & Fence Lock",
        CBRCHM_StoreVigilance_Desc = "Activates four-tier merchant security, escalating store vigilance, Fine/Refuse consequences, and blocked fence stealing (requires Modpack 701). Disabling mid-run taints pure run status.",
    }
    for k, v in pairs(strings) do
        if _G.uiStrings[k] == nil or _G.uiStrings[k] == k then
            _G.uiStrings[k] = v
        end
    end
    if type(_G.EEex_Options_Private_Tabs) == "table" and #_G.EEex_Options_Private_Tabs > 1
        and type(_G.EEex_Utility_AlphanumericSortTable) == "function"
        and type(_G.getUiString) == "function" then
        pcall(function()
            _G.EEex_Utility_AlphanumericSortTable(_G.EEex_Options_Private_Tabs, function(tab)
                return _G.getUiString(tab.label)
            end)
            if type(_G.EEex_Options_Private_SpecialSortTabs) == "function" then
                _G.EEex_Options_Private_SpecialSortTabs()
            end
        end)
    end
end

local function _populateUiStrings()
    return CBRCHM._populateUiStrings()
end

local function _makeBridgeStorage(key)
    if not _G.EEex_Options_Private_Storage then return nil end
    local storage = {}
    storage.__index = storage
    setmetatable(storage, _G.EEex_Options_Private_Storage)
    function storage:read(option)
        local ok, val = pcall(CBRCHM.GetOption, key)
        if ok then return val end
        return option:_getDefault()
    end
    function storage:write(option, value)
        local clean = _asFlag(value, CBRCHM.OPTION_DEFAULTS[key])
        if CBRCHM.GetOption(key) == clean then return end
        pcall(CBRCHM.SetOption, key, clean)
    end
    storage.new = function(o)
        o = o or {}
        setmetatable(o, storage)
        return o
    end
    return storage
end

CBRCHM._OPTION_IDS = {
    "CBRCHM_Enabled",
    "CBRCHM_ChapterXpCaps",
    "CBRCHM_OncePerSpellLearnXP",
    "CBRCHM_StoreVigilance",
    "CBRCHM_NoCombatQuickLoot",
    "CBRCHM_LockReformInCombat",
    "CBRCHM_BlockBalthazarBargain",
    "CBRCHM_BlockWands",
    "CBRCHM_BlockTraps",
    "CBRCHM_BlockWishMulti",
    "CBRCHM_BlockTimeStopChain",
    "CBRCHM_TimeStopNoHostile",
    "CBRCHM_PhysicalResCap",
    "CBRCHM_SyncArenaLocks",
    "CBRCHM_DungeonPursuit",
}

function CBRCHM.SeedOptions()
    if type(_G.EEex_Options_Get) ~= "function" then return end
    for _, id in ipairs(CBRCHM._OPTION_IDS) do
        local opt = _G.EEex_Options_Get(id)
        if opt and opt._read and opt._set then
            local val = opt:_read()
            if val ~= nil then opt:_set(val, true) end
        end
    end
end

-- Must be called during M_* top-level load BEFORE GameState_Initialized fires.
function CBRCHM.RegisterOptions()
    if CBRCHM._state.optionsRegistered then return end
    CBRCHM._loadConfig()
    if not (_G.EEex_Options_AddTab and _G.EEex_Options_Register and _G.EEex_Options_Option
        and _G.EEex_Options_DisplayEntry and _G.EEex_Options_ToggleType
        and _G.EEex_Options_ToggleWidget and _G.EEex_Options_ClampedAccessor
        and _G.EEex_Options_Private_Storage) then
        return
    end
    _populateUiStrings()

    local keys = {
        { id = "CBRCHM_Enabled",               key = "Enabled",               def = 1 },
        { id = "CBRCHM_ChapterXpCaps",         key = "ChapterXpCaps",         def = 1 },
        { id = "CBRCHM_OncePerSpellLearnXP",   key = "OncePerSpellLearnXP",   def = 1 },
        { id = "CBRCHM_StoreVigilance",        key = "StoreVigilance",        def = 1 },
        { id = "CBRCHM_NoCombatQuickLoot",     key = "NoCombatQuickLoot",     def = 1 },
        { id = "CBRCHM_LockReformInCombat",    key = "LockReformInCombat",    def = 1 },
        { id = "CBRCHM_BlockBalthazarBargain", key = "BlockBalthazarBargain", def = 1 },
        { id = "CBRCHM_BlockWands",            key = "BlockWands",            def = 0 },
        { id = "CBRCHM_BlockTraps",            key = "BlockTraps",            def = 1 },
        { id = "CBRCHM_BlockWishMulti",        key = "BlockWishMulti",        def = 1 },
        { id = "CBRCHM_BlockTimeStopChain",    key = "BlockTimeStopChain",    def = 1 },
        { id = "CBRCHM_TimeStopNoHostile",     key = "TimeStopNoHostile",     def = 0 },
        { id = "CBRCHM_PhysicalResCap",        key = "PhysicalResCap",        def = 1 },
        { id = "CBRCHM_SyncArenaLocks",        key = "SyncArenaLocks",        def = 1 },
        { id = "CBRCHM_DungeonPursuit",        key = "DungeonPursuit",        def = 1 },
    }
    for _, item in ipairs(keys) do
        local Bridge = _makeBridgeStorage(item.key)
        _G.EEex_Options_Register(item.id, _G.EEex_Options_Option.new({
            ["default"]  = item.def,
            ["type"]     = _G.EEex_Options_ToggleType.new(),
            ["accessor"] = _G.EEex_Options_ClampedAccessor.new({ ["min"] = 0, ["max"] = 1 }),
            ["storage"]  = Bridge.new(),
        }))
    end

    local function _entry(id, key)
        local widgetOpts = nil
        if CBRCHM.IsCorePurityKey(key) then
            widgetOpts = {
                ["toggleWarning"] = CBRCHM.MakePurityToggleWarning(key, function()
                    local opt = type(_G.EEex_Options_Get) == "function" and _G.EEex_Options_Get(id) or nil
                    if opt and opt._getWorkingValue then
                        return opt:_getWorkingValue()
                    end
                    return CBRCHM.GetOption(key)
                end),
            }
        end
        return _G.EEex_Options_DisplayEntry.new({
            ["optionID"]    = id,
            ["label"]       = id,
            ["description"] = id .. "_Desc",
            ["widget"]      = _G.EEex_Options_ToggleWidget.new(widgetOpts),
        })
    end

    _G.EEex_Options_AddTab("CBRCHM_Tab", function()
        return {
            {
                _entry("CBRCHM_Enabled", "Enabled"),
                _entry("CBRCHM_ChapterXpCaps", "ChapterXpCaps"),
                _entry("CBRCHM_OncePerSpellLearnXP", "OncePerSpellLearnXP"),
                _entry("CBRCHM_StoreVigilance", "StoreVigilance"),
                _entry("CBRCHM_NoCombatQuickLoot", "NoCombatQuickLoot"),
                _entry("CBRCHM_LockReformInCombat", "LockReformInCombat"),
                _entry("CBRCHM_BlockBalthazarBargain", "BlockBalthazarBargain"),
                _entry("CBRCHM_BlockWands", "BlockWands"),
            },
            {
                _entry("CBRCHM_BlockTraps", "BlockTraps"),
                _entry("CBRCHM_BlockWishMulti", "BlockWishMulti"),
                _entry("CBRCHM_BlockTimeStopChain", "BlockTimeStopChain"),
                _entry("CBRCHM_TimeStopNoHostile", "TimeStopNoHostile"),
                _entry("CBRCHM_PhysicalResCap", "PhysicalResCap"),
                _entry("CBRCHM_SyncArenaLocks", "SyncArenaLocks"),
                _entry("CBRCHM_DungeonPursuit", "DungeonPursuit"),
            },
        }
    end)

    CBRCHM.SeedOptions()
    if not CBRCHM._translationHooked and type(_G.EEex_Menu_AddTranslationLoadedListener) == "function" then
        CBRCHM._translationHooked = true
        _G.EEex_Menu_AddTranslationLoadedListener(function()
            CBRCHM._populateUiStrings()
        end)
    end
    CBRCHM._state.optionsRegistered = true
end

function CBRCHM.OnGameDestroyed()
    -- Reset session-local m_id / combat trackers on save load or quit to menu.
    local cfg = CBRCHM._state.config
    local optReg = CBRCHM._state.optionsRegistered
    local hooked = CBRCHM._state.hooksInstalled
    CBRCHM._state = _makeState()
    CBRCHM._state.config = cfg
    CBRCHM._state.optionsRegistered = optReg
    CBRCHM._state.hooksInstalled = hooked
    CBRCHM._HookReformButton()
end

function CBRCHM.Start()
    CBRCHM._loadConfig()
    CBRCHM._populateUiStrings()
    CBRCHM.SeedOptions()
    CBRCHM._HookReformButton()
    CBRCHM._syncArena()
    CBRCHM._syncCompanionModules()
    CBRCHM._syncSaveGlobals(true)

    if CBRCHM._state.hooksInstalled then return end
    if type(_G.EEex_Action_AddSpriteStartedActionListener) == "function" then
        _G.EEex_Action_AddSpriteStartedActionListener(function(sprite, action)
            pcall(CBRCHM.OnActionStarted, sprite, action)
        end)
    end
    local addTick = _G.EEex_Opcode_AddDeferredListsResolvedListener or _G.EEex_Opcode_AddListsResolvedListener
    if type(addTick) == "function" then
        addTick(function()
            pcall(CBRCHM.OnTick)
        end)
    end
    if type(_G.EEex_Menu_AddAfterMainFileLoadedListener) == "function" then
        _G.EEex_Menu_AddAfterMainFileLoadedListener(function()
            CBRCHM._populateUiStrings()
            CBRCHM._state.uiHooked = false
            CBRCHM._state.confirmMenuLoaded = false
            CBRCHM._HookReformButton()
        end)
    end
    if type(_G.EEex_Menu_AddAfterMainFileReloadedListener) == "function" then
        _G.EEex_Menu_AddAfterMainFileReloadedListener(function()
            CBRCHM._populateUiStrings()
            CBRCHM._state.uiHooked = false
            CBRCHM._state.confirmMenuLoaded = false
            CBRCHM._HookReformButton()
        end)
    end
    if not CBRCHM._translationHooked and type(_G.EEex_Menu_AddTranslationLoadedListener) == "function" then
        CBRCHM._translationHooked = true
        _G.EEex_Menu_AddTranslationLoadedListener(function()
            CBRCHM._populateUiStrings()
        end)
    end
    CBRCHM._state.hooksInstalled = true
end

return CBRCHM
