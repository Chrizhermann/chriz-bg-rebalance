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
    -- 11 Baseline rules (ON in Gold & Silver)
    BlockTraps = 1,
    BlockWishMulti = 1,
    BlockTimeStopChain = 1,
    LockReformInCombat = 1,
    SyncArenaLocks = 1,
    BlockBalthazarBargain = 1,
    NoCombatQuickLoot = 1,
    OncePerSpellLearnXP = 1,
    PhysicalResCap = 1,
    StoreVigilance = 1,
    EmotionNoStack = 1,
    -- 6 Brutal rules (ON in Gold, OFF in Silver)
    LethalDragonMelee = 1,
    ChapterXpCaps = 1,
    BridgeSequencers = 1,
    StrictPotions = 1,
    BackTravelClosed = 1,
    BaelothSpellbook = 1,
    -- 4 Optional rules (never lower run tier)
    BlockWands = 0,
    TimeStopNoHostile = 0,
    DungeonPursuit = 1,
    BugEmergencyConsole = 0,
}

CBRCHM.BASELINE_KEYS = {
    "BlockTraps",
    "BlockWishMulti",
    "BlockTimeStopChain",
    "LockReformInCombat",
    "SyncArenaLocks",
    "BlockBalthazarBargain",
    "NoCombatQuickLoot",
    "OncePerSpellLearnXP",
    "PhysicalResCap",
    "StoreVigilance",
    "EmotionNoStack",
}

CBRCHM.BRUTAL_KEYS = {
    "LethalDragonMelee",
    "ChapterXpCaps",
    "BridgeSequencers",
    "StrictPotions",
    "BackTravelClosed",
    "BaelothSpellbook",
}

CBRCHM.OPTIONAL_KEYS = {
    "BlockWands",
    "TimeStopNoHostile",
    "DungeonPursuit",
    "BugEmergencyConsole",
}

CBRCHM.OFFICIAL_RULE_KEYS = {}
for _, _k in ipairs(CBRCHM.BASELINE_KEYS) do
    CBRCHM.OFFICIAL_RULE_KEYS[#CBRCHM.OFFICIAL_RULE_KEYS + 1] = _k
end
for _, _k in ipairs(CBRCHM.BRUTAL_KEYS) do
    CBRCHM.OFFICIAL_RULE_KEYS[#CBRCHM.OFFICIAL_RULE_KEYS + 1] = _k
end

CBRCHM.CORE_PURITY_KEYS = { "Enabled" }
for _, _k in ipairs(CBRCHM.OFFICIAL_RULE_KEYS) do
    CBRCHM.CORE_PURITY_KEYS[#CBRCHM.CORE_PURITY_KEYS + 1] = _k
end

CBRCHM._BASELINE_SET = {}
for _, _k in ipairs(CBRCHM.BASELINE_KEYS) do CBRCHM._BASELINE_SET[_k] = true end
CBRCHM._BRUTAL_SET = {}
for _, _k in ipairs(CBRCHM.BRUTAL_KEYS) do CBRCHM._BRUTAL_SET[_k] = true end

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
        profile = nil,
        marshalledProfile = nil,
        marshalCandidates = {},
        lastDiffCheckTick = nil,
        lastBackTravelOpen = nil,
        lastIronmanCombatTick = nil,
        lastIronmanCombatVal = false,
        pendingOptionBatch = {},
        optionBatchScheduled = false,
        startMenuHooked = false,
        ctrlLeftDown = false,
        ctrlRightDown = false,
        optionGuardInstalled = false,
        keyGuardInstalled = false,
        consoleHookInstalled = false,
        marshalRegistered = false,
        bypassOptionGuard = false,
        runIdSeq = 0,
        sawCharactersApi = false,
        knownPlayer1Id = nil,
        knownPlayer1Sprite = nil,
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

local _spriteId

local function _isValidObjId(v)
    return type(v) == "number" and v > 0 and v < math.huge and math.floor(v) == v
end

local function _rawSlot0Id()
    local ok, id = pcall(function()
        local objGame = EngineGlobals and EngineGlobals.g_pBaldurChitin and EngineGlobals.g_pBaldurChitin.m_pObjectGame
        if objGame and objGame.m_characters then
            return objGame.m_characters:get(0)
        end
        return nil
    end)
    if ok and _isValidObjId(id) then return id end
    return nil
end

local function _candId(cand)
    if type(cand) ~= "table" then return nil end
    local sid = _spriteId(cand.sprite)
    if sid ~= nil and cand.id == nil then
        cand.id = sid
    end
    return cand.id
end

-- Resolves real Player1 via m_characters:get(0) (independent of portrait order).
-- Never falls back to portrait 0 once m_characters has been observed or when a known Player1 ID mismatches.
function CBRCHM._getPlayer1()
    local st = CBRCHM._state
    local hasChars = false
    local okChar, p1 = pcall(function()
        local objGame = EngineGlobals and EngineGlobals.g_pBaldurChitin and EngineGlobals.g_pBaldurChitin.m_pObjectGame
        if objGame and objGame.m_characters and type(_G.EEex_GameObject_Get) == "function" then
            hasChars = true
            if st then st.sawCharactersApi = true end
            local id = objGame.m_characters:get(0)
            if _isValidObjId(id) then
                local cand = _G.EEex_GameObject_Get(id)
                if cand and _spriteId(cand) == id then
                    return cand
                end
            end
            return nil
        end
        return nil
    end)
    if not okChar then return nil end
    if p1 then
        local pid = _spriteId(p1)
        if pid ~= nil and st then
            st.knownPlayer1Id = pid
            st.knownPlayer1Sprite = p1
            if type(st.profile) == "table" then st.profile._player1SpriteId = pid end
        end
        return p1
    end
    if hasChars or (st and st.sawCharactersApi == true) then return nil end
    if st and type(st.marshalCandidates) == "table" and #st.marshalCandidates > 0 then return nil end
    if type(_G.EEex_Sprite_GetInPortrait) == "function" then
        local okP0, p0 = pcall(_G.EEex_Sprite_GetInPortrait, 0)
        if okP0 and p0 then
            local expectedId = st and (st.knownPlayer1Id or (type(st.profile) == "table" and st.profile._player1SpriteId)) or nil
            local p0Id = _spriteId(p0)
            if p0Id == nil then return nil end
            if expectedId ~= nil and p0Id ~= expectedId then return nil end
            if expectedId == nil and st then
                st.knownPlayer1Id = p0Id
                st.knownPlayer1Sprite = p0
                if type(st.profile) == "table" then st.profile._player1SpriteId = p0Id end
            end
            return p0
        end
    end
    return nil
end

function CBRCHM.GetOption(key)
    local p = CBRCHM._state.profile
    if p and type(p.rules) == "table" and p.rules[key] ~= nil then
        return _asFlag(p.rules[key], CBRCHM.OPTION_DEFAULTS[key] or 0)
    end
    local cfg = CBRCHM._loadConfig()
    return cfg[key] ~= nil and cfg[key] or (CBRCHM.OPTION_DEFAULTS[key] or 0)
end

function CBRCHM.IsActive()
    return CBRCHM.GetOption("Enabled") == 1
end

function CBRCHM.IsRuleActive(key)
    if key == "StrictPotions" then
        local cap = _G.CBRCAP
        if type(cap) == "table" and cap.hasStaticStrictPotions330 == true and cap.hasStrictPotionsHook ~= true then
            return true
        end
    end
    if not CBRCHM.IsActive() then return false end
    if key == "Enabled" then return true end
    return CBRCHM.GetOption(key) == 1
end

function CBRCHM.IsCorePurityKey(key)
    return CBRCHM._CORE_PURITY_SET[key] == true
end

function CBRCHM.IsPurityEligible()
    for _, key in ipairs(CBRCHM.CORE_PURITY_KEYS) do
        if CBRCHM.IsRuleApplicable(key) and CBRCHM.GetOption(key) ~= 1 then return false end
    end
    return true
end

function CBRCHM.IsRuleApplicable(key)
    local cap = _G.CBRCAP
    if type(cap) ~= "table" then return true end
    if key == "BackTravelClosed" then
        return cap.isEet == true
    end
    if key == "EmotionNoStack" or key == "LethalDragonMelee" or key == "StrictPotions" then
        if cap.hasBg2Content ~= nil then
            return cap.hasBg2Content == true or cap.isEet == true
        end
        return cap.isEet == true or cap.hasToBBalthazar == true
    end
    if key == "BridgeSequencers" then
        return cap.isEet == true or cap.isSod == true or cap.hasSodBridge == true
    end
    if key == "BaelothSpellbook" then
        return cap.isEet == true or cap.hasBaeloth == true
    end
    if key == "BlockBalthazarBargain" then
        return cap.isEet == true or cap.hasBg2Content == true or cap.hasToBBalthazar == true
    end
    return true
end

function CBRCHM.IsRuleProviderAvailable(key)
    local cap = _G.CBRCAP
    if key == "BlockTraps" or key == "BlockWishMulti" or key == "BlockTimeStopChain"
        or key == "LockReformInCombat" or key == "BlockWands" or key == "TimeStopNoHostile"
        or key == "BugEmergencyConsole" or key == "Enabled" then
        return true
    end
    if key == "SyncArenaLocks" or key == "DungeonPursuit" then
        return (type(_G.CBRARN) == "table" and type(_G.CBRARN.SetConfig) == "function")
            or (_G._bgseArenaApi ~= nil)
    end
    if key == "NoCombatQuickLoot" then
        return type(_G.CZCombatQuickLoot) == "table" and type(_G.CZCombatQuickLoot.SetEnabled) == "function"
    end
    if key == "OncePerSpellLearnXP" then
        return type(_G.CZSpellLearnXP) == "table" and type(_G.CZSpellLearnXP.SetEnabled) == "function"
    end
    if key == "PhysicalResCap" then
        return type(_G.CBRPhysRes) == "table" and type(_G.CBRPhysRes.SetEnabled) == "function"
    end
    if key == "StoreVigilance" then
        return type(_G.CZSTL) == "table" and type(_G.CZSTL.SetEnabled) == "function"
    end
    if key == "EmotionNoStack" then
        if type(_G.CBREMO) == "table" and _G.CBREMO.HOOK_ACTIVE == false then
            return false
        end
        return type(_G.CBREMOEX) == "function" or type(_G.CBREMO) == "table"
    end
    if key == "LethalDragonMelee" then
        return type(_G.CBRDVGO) == "function"
    end
    if key == "ChapterXpCaps" then
        return type(cap) == "table" and cap.hasXpCapsPolicy == true
            and type(_G.CBMBank_OnCapToggleChanged) == "function"
    end
    if key == "BridgeSequencers" then
        return type(cap) == "table" and cap.hasSodBridge == true
    end
    if key == "StrictPotions" then
        if type(_G.CBRPGU) == "table" and _G.CBRPGU.HOOK_ACTIVE == false then
            return type(cap) == "table" and cap.hasStaticStrictPotions330 == true
        end
        return type(_G.CBRPGUNQ) == "function" or type(_G.CBRPGU) == "table"
            or (type(cap) == "table" and cap.hasStaticStrictPotions330 == true)
    end
    if key == "BackTravelClosed" then
        return type(_G.CBMEWP) == "table" and type(_G.CBMEWP.SyncBackTravel) == "function"
    end
    if key == "BaelothSpellbook" then
        return type(_G.CBMBAE) == "table"
    end
    if key == "BlockBalthazarBargain" then
        return type(cap) == "table" and cap.hasToBBalthazar == true
            and (cap.hasBalthazarGate == nil or cap.hasBalthazarGate == true)
    end
    return false
end

function CBRCHM.ReconcileProfileTier(p)
    if type(p) ~= "table" then return 3 end
    local tier = tonumber(p.tier) or 3
    if tier ~= 1 and tier ~= 2 then
        p.tier = 3
        return 3
    end
    if p.marshalIdentityLost == true or p.unresolvedPlayer1 == true then
        p.tier = 3
        return 3
    end
    local rules = type(p.rules) == "table" and p.rules or {}
    if (tonumber(rules.Enabled) or 0) ~= 1 then
        p.tier = 3
        return 3
    end
    for _, key in ipairs(CBRCHM.BASELINE_KEYS) do
        if CBRCHM.IsRuleApplicable(key) then
            if (tonumber(rules[key]) or 0) ~= 1 or not CBRCHM.IsRuleProviderAvailable(key) then
                p.tier = 3
                return 3
            end
        end
    end
    if tier == 1 then
        for _, key in ipairs(CBRCHM.BRUTAL_KEYS) do
            if CBRCHM.IsRuleApplicable(key) then
                if (tonumber(rules[key]) or 0) ~= 1 or not CBRCHM.IsRuleProviderAvailable(key) then
                    p.tier = 3
                    return 3
                end
            end
        end
    end
    if tier == 2 then
        local cap = _G.CBRCAP
        if type(cap) == "table" and cap.hasStaticStrictPotions330 == true and cap.hasStrictPotionsHook ~= true then
            p.tier = 3
            return 3
        end
    end
    return tier
end

function CBRCHM.EvaluateTierFromRules(rules, difficulty, maxHpOn, storyModeOn)
    if (tonumber(storyModeOn) or 0) == 1 or (tonumber(maxHpOn) or 0) == 1 then
        return 3
    end
    if (tonumber(rules and rules.Enabled) or 0) ~= 1 then
        return 3
    end
    for _, key in ipairs(CBRCHM.BASELINE_KEYS) do
        if CBRCHM.IsRuleApplicable(key) and (tonumber(rules[key]) or 0) ~= 1 then return 3 end
    end
    local allBrutal = true
    for _, key in ipairs(CBRCHM.BRUTAL_KEYS) do
        if CBRCHM.IsRuleApplicable(key) and (tonumber(rules[key]) or 0) ~= 1 then
            allBrutal = false
            break
        end
    end
    local diff = tonumber(difficulty) or 3
    local cap = _G.CBRCAP
    local static330 = (type(cap) == "table" and cap.hasStaticStrictPotions330 == true and cap.hasStrictPotionsHook ~= true)
    if allBrutal and diff >= 5 then return 1 end
    if diff >= 3 and not static330 then return 2 end
    return 3
end

local function _vmHexSalt()
    local mod = 899999999999
    local acc = 0
    local function mixStr(s)
        for ch in tostring(s or ""):gmatch("[0-9a-fA-F]") do
            local d = tonumber(ch, 16) or 0
            acc = (acc * 16 + d) % mod
        end
    end
    mixStr(tostring({}))
    mixStr(tostring({ 1 }))
    mixStr(tostring(function() end))
    if type(os) == "table" and type(os.clock) == "function" then
        acc = (acc * 31 + math.floor((tonumber(os.clock()) or 0) * 1000000)) % mod
    end
    local okFfi, ffi = pcall(require, "ffi")
    if okFfi and ffi and ffi.os == "Windows" then
        pcall(function()
            pcall(ffi.cdef, "typedef int (__stdcall *CBRCHM_QPC_t)(int64_t*);")
            pcall(ffi.cdef, "typedef uint32_t (__stdcall *CBRCHM_PID_t)(void);")
            pcall(ffi.cdef, "int QueryPerformanceCounter(int64_t* lpPerformanceCount);")
            pcall(ffi.cdef, "uint32_t GetCurrentProcessId(void);")
            pcall(ffi.cdef, "uint32_t GetCurrentThreadId(void);")
            local k32 = ffi.load("kernel32")
            local pid = tonumber(k32.GetCurrentProcessId()) or 0
            local tid = tonumber(k32.GetCurrentThreadId()) or 0
            local qpc = ffi.new("int64_t[1]")
            k32.QueryPerformanceCounter(qpc)
            local qv = tonumber(qpc[0]) or 0
            if qv < 0 then qv = -qv end
            acc = (acc + (pid % 1000000) * 100003 + (tid % 1000000) * 10007 + (qv % mod)) % mod
        end)
        pcall(function()
            pcall(ffi.cdef, "unsigned char SystemFunction036(void* RandomBuffer, unsigned long RandomBufferLength);")
            local adv = ffi.load("advapi32")
            local rbuf = ffi.new("uint32_t[2]")
            if adv.SystemFunction036(rbuf, 8) ~= 0 then
                local r0 = tonumber(rbuf[0]) or 0
                local r1 = tonumber(rbuf[1]) or 0
                acc = (acc * 17 + (r0 % mod) + (r1 % 1000000007) * 97) % mod
            end
        end)
    end
    return 100000000000 + acc
end

function CBRCHM._generateRunId()
    local t = (type(os) == "table" and type(os.time) == "function") and (tonumber(os.time()) or 0) or 0
    local iniN = 0
    if type(_G.Infinity_GetINIValue) == "function" and type(_G.Infinity_SetINIValue) == "function" then
        iniN = (tonumber(_G.Infinity_GetINIValue("Challenge Mode", "LastRunNonce", 0)) or 0) + 1
        pcall(_G.Infinity_SetINIValue, "Challenge Mode", "LastRunNonce", iniN)
    end
    local irn = _G.CBRIRN
    local salt = _vmHexSalt()
    local function _isOccupied(cand)
        if type(irn) ~= "table" then return false end
        if type(irn.HasAnyRunArtifacts) == "function" then
            return irn.HasAnyRunArtifacts(cand) == true
        end
        if type(irn.GetJournalPath) == "function" then
            local jp = irn.GetJournalPath(cand)
            if jp then
                if type(irn.ReadFile) == "function" and irn.ReadFile(jp) ~= nil then
                    return true
                elseif type(irn._fileExists) == "function" and irn._fileExists(jp) then
                    return true
                end
            end
        end
        if type(irn.GetRunBackupRoot) == "function" and type(irn._dirExists) == "function" then
            local broot = irn.GetRunBackupRoot(cand)
            if broot and irn._dirExists(broot) then
                return true
            end
        end
        return false
    end
    for _ = 1, 128 do
        CBRCHM._state.runIdSeq = (CBRCHM._state.runIdSeq or 0) + 1
        local seq = ((CBRCHM._state.runIdSeq or 0) + iniN * 7) % 10000
        local cand = string.format("run-%.0f-%.0f%04d", t, salt, seq)
        if not _isOccupied(cand) then
            return cand
        end
    end
    for extra = 1, 32 do
        CBRCHM._state.runIdSeq = (CBRCHM._state.runIdSeq or 0) + 1
        local salt2 = _vmHexSalt()
        local cand = string.format("run-%.0f-%.0f-%.0f-%04d", t, salt, salt2, ((CBRCHM._state.runIdSeq or 0) + extra) % 10000)
        if not _isOccupied(cand) then
            return cand
        end
    end
    CBRCHM._state.runIdSeq = (CBRCHM._state.runIdSeq or 0) + 1
    return string.format("run-%.0f-%.0f-%.0f-%04d", t, salt, _vmHexSalt(), (CBRCHM._state.runIdSeq or 0) % 10000)
end

local function _matchesSprite(a, b)
    if not a or not b then return false end
    if a == b then return true end
    local idA = _spriteId(a)
    local idB = _spriteId(b)
    return idA ~= nil and idB ~= nil and idA == idB
end

-- Strict Player1 resolver for marshal/unmarshal: returns nil when m_characters was ever
-- present and slot 0 is not populated or wrapper m_id does not match slot 0 (never falling back to portrait 0 mid-session).
function CBRCHM._getStrictPlayer1()
    local st = CBRCHM._state
    local hasChars = false
    local okChar, p1 = pcall(function()
        local objGame = EngineGlobals and EngineGlobals.g_pBaldurChitin and EngineGlobals.g_pBaldurChitin.m_pObjectGame
        if objGame and objGame.m_characters and type(_G.EEex_GameObject_Get) == "function" then
            hasChars = true
            if st then st.sawCharactersApi = true end
            local id = objGame.m_characters:get(0)
            if _isValidObjId(id) then
                local cand = _G.EEex_GameObject_Get(id)
                if cand and _spriteId(cand) == id then
                    return cand
                end
            end
            return nil
        end
        return nil
    end)
    if not okChar then return nil end
    if p1 then
        local pid = _spriteId(p1)
        if pid ~= nil and st then
            st.knownPlayer1Id = pid
            st.knownPlayer1Sprite = p1
            if type(st.profile) == "table" then st.profile._player1SpriteId = pid end
        end
        return p1
    end
    if hasChars or (st and st.sawCharactersApi == true) then return nil end
    if st and type(st.marshalCandidates) == "table" and #st.marshalCandidates > 0 then return nil end
    if type(_G.EEex_Sprite_GetInPortrait) == "function" then
        local okP0, p0 = pcall(_G.EEex_Sprite_GetInPortrait, 0)
        if okP0 and p0 then
            local expectedId = st and (st.knownPlayer1Id or (type(st.profile) == "table" and st.profile._player1SpriteId)) or nil
            local p0Id = _spriteId(p0)
            if p0Id == nil then return nil end
            if expectedId ~= nil and p0Id ~= expectedId then return nil end
            if expectedId == nil and st then
                st.knownPlayer1Id = p0Id
                st.knownPlayer1Sprite = p0
                if type(st.profile) == "table" then st.profile._player1SpriteId = p0Id end
            end
            return p0
        end
    end
    return nil
end

function CBRCHM._isPlayer1Resolved()
    return CBRCHM._getStrictPlayer1() ~= nil
end

local function _getCharsOnlyPlayer1()
    local st = CBRCHM._state
    local okChar, p1 = pcall(function()
        local objGame = EngineGlobals and EngineGlobals.g_pBaldurChitin and EngineGlobals.g_pBaldurChitin.m_pObjectGame
        if objGame and objGame.m_characters and type(_G.EEex_GameObject_Get) == "function" then
            if st then st.sawCharactersApi = true end
            local id = objGame.m_characters:get(0)
            if _isValidObjId(id) then
                local cand = _G.EEex_GameObject_Get(id)
                if cand and _spriteId(cand) == id then
                    return cand
                end
            end
        end
        return nil
    end)
    if not okChar or not p1 then return nil end
    local pid = _spriteId(p1)
    if pid ~= nil and st then
        st.knownPlayer1Id = pid
        st.knownPlayer1Sprite = p1
        if type(st.profile) == "table" then st.profile._player1SpriteId = pid end
    end
    return p1
end

function CBRCHM._resolveMarshalledCandidates()
    local st = CBRCHM._state
    local cands = st.marshalCandidates
    if type(cands) ~= "table" or #cands == 0 then return false end
    local p1 = _getCharsOnlyPlayer1()
    if p1 then
        local p1Id = _spriteId(p1)
        local matched = nil
        local retained = {}
        for _, cand in ipairs(cands) do
            local cid = _candId(cand)
            if cand.sprite == p1 or (cid ~= nil and p1Id ~= nil and cid == p1Id) then
                if matched == nil then matched = cand.profile end
            elseif cid == nil then
                retained[#retained + 1] = cand
            end
        end
        if matched then
            st.marshalCandidates = {}
            st.marshalledProfile = matched
            st.profile = matched
            if type(CBRCHM._verifyProfileCirNow) == "function" then
                pcall(CBRCHM._verifyProfileCirNow, matched)
            end
            CBRCHM.SeedOptions()
            return true
        end
        st.marshalCandidates = retained
        return false
    end
    -- Fresh-process portrait-0 fallback ONLY when m_characters was never seen AND exactly 1 candidate is queued.
    if st.sawCharactersApi ~= true and #cands == 1 and type(_G.EEex_Sprite_GetInPortrait) == "function" then
        local okP0, p0 = pcall(_G.EEex_Sprite_GetInPortrait, 0)
        if okP0 and p0 then
            local p0Id = _spriteId(p0)
            if p0Id ~= nil then
                for _, cand in ipairs(cands) do
                    local cid = _candId(cand)
                    if cand.sprite == p0 or (cid ~= nil and cid == p0Id) then
                        st.marshalCandidates = {}
                        st.knownPlayer1Id = p0Id
                        st.knownPlayer1Sprite = p0
                        st.marshalledProfile = cand.profile
                        st.profile = cand.profile
                        if type(CBRCHM._verifyProfileCirNow) == "function" then
                            pcall(CBRCHM._verifyProfileCirNow, cand.profile)
                        end
                        CBRCHM.SeedOptions()
                        return true
                    end
                end
            end
        end
    end
    return false
end

function CBRCHM.GetRunProfile()
    CBRCHM._resolveMarshalledCandidates()
    if CBRCHM._state.profile then return CBRCHM._state.profile end
    if type(CBRCHM._state.marshalCandidates) == "table" and #CBRCHM._state.marshalCandidates > 0 then
        return {
            v = 2,
            runId = "unresolved",
            tier = 3,
            world = 2,
            ironman = 0,
            ddEligible = 0,
            deaths = 0,
            emergencyReloads = 0,
            consoleInterventions = 0,
            activeSnapshotSeq = 0,
            unresolvedPlayer1 = true,
            rules = {},
        }
    end
    local runMod = _G.CBRRUN
    if type(runMod) == "table" and type(runMod.PeekPendingSelection) == "function" then
        local pending = runMod.PeekPendingSelection()
        if type(pending) == "table" then
            -- Return an ephemeral preview without mutating _state.profile so premature callers
            -- cannot prevent _syncSaveGlobals() from consuming the pending New Game selection.
            return {
                v = 2,
                runId = "pending",
                tier = tonumber(pending.tier) or 3,
                world = tonumber(pending.world) or 2,
                ironman = (tonumber(pending.ironman) or 0) ~= 0 and 1 or 0,
                ddEligible = (tonumber(pending.ddEligible) or 0) ~= 0 and 1 or 0,
                deaths = 0,
                emergencyReloads = 0,
                consoleInterventions = 0,
                activeSnapshotSeq = 0,
                rules = type(pending.rules) == "table" and pending.rules or {},
            }
        end
    end
    if not CBRCHM._isPlayer1Resolved() then
        return {
            v = 2,
            runId = "unresolved",
            tier = 3,
            world = 2,
            ironman = 0,
            ddEligible = 0,
            deaths = 0,
            emergencyReloads = 0,
            consoleInterventions = 0,
            activeSnapshotSeq = 0,
            unresolvedPlayer1 = true,
            rules = {},
        }
    end
    if CBRCHM._isSaveActive() then
        CBRCHM._syncSaveGlobals(false)
        if CBRCHM._state.profile then return CBRCHM._state.profile end
    end
    local cfg = CBRCHM._loadConfig()
    local rules = {}
    for k, v in pairs(cfg) do rules[k] = _asFlag(v, CBRCHM.OPTION_DEFAULTS[k] or 0) end
    local p = {
        v = 1,
        runId = CBRCHM._generateRunId(),
        tier = 1,
        world = 2,
        ironman = 0,
        ddEligible = 0,
        deaths = 0,
        emergencyReloads = 0,
        consoleInterventions = 0,
        activeSnapshotSeq = 0,
        rules = rules,
    }
    CBRCHM._state.profile = p
    return p
end

local function _encodeCsvMap(tbl)
    if type(tbl) ~= "table" then return "" end
    local keys = {}
    for k, v in pairs(tbl) do
        if v then keys[#keys + 1] = tostring(k):upper() end
    end
    table.sort(keys)
    return table.concat(keys, ",")
end

local function _decodeCsvMap(raw)
    local out = {}
    if type(raw) ~= "string" or raw == "" then return out end
    for token in raw:gmatch("[^,]+") do
        local t = token:match("^%s*(.-)%s*$"):upper()
        if t ~= "" then out[t] = true end
    end
    return out
end

local function _encodeBatchList(p)
    local map = {}
    if type(p._irnBatches) == "table" then
        for bId, b in pairs(p._irnBatches) do
            if type(bId) == "string" and bId ~= "" and type(b) == "table" then
                local d = tonumber(b.deaths) or 0
                local r = tonumber(b.emergencyReloads) or 0
                local c = tonumber(b.consoleInterventions) or 0
                if d > 0 or r > 0 or c > 0 then
                    map[bId] = { d = d, r = r, c = c }
                end
            end
        end
    end
    local u = type(p._irnUncommitted) == "table" and p._irnUncommitted or nil
    if next(map) == nil and u and type(u.id) == "string" and u.id ~= "" then
        local d = tonumber(u.deaths) or 0
        local r = tonumber(u.emergencyReloads) or 0
        local c = tonumber(u.consoleInterventions) or 0
        if d > 0 or r > 0 or c > 0 then
            map[u.id] = { d = d, r = r, c = c }
        end
    end
    local ids = {}
    for bId, _ in pairs(map) do ids[#ids + 1] = bId end
    table.sort(ids)
    local parts = {}
    local totD, totR, totC = 0, 0, 0
    for _, bId in ipairs(ids) do
        local e = map[bId]
        totD = totD + e.d
        totR = totR + e.r
        totC = totC + e.c
        parts[#parts + 1] = string.format("%s,%.0f,%.0f,%.0f", bId, e.d, e.r, e.c)
    end
    if #ids == 0 and u then
        totD = tonumber(u.deaths) or 0
        totR = tonumber(u.emergencyReloads) or 0
        totC = tonumber(u.consoleInterventions) or 0
    end
    local uId = (#ids == 1) and ids[1] or ""
    return table.concat(parts, ";"), uId, totD, totR, totC
end

local function _decodeBatchList(raw, fallbackId, fallbackD, fallbackR, fallbackC)
    local batches = {}
    local totD, totR, totC = 0, 0, 0
    local n = 0
    if type(raw) == "string" and raw ~= "" then
        for entry in raw:gmatch("[^;]+") do
            local bId, ds, rs, cs = entry:match("^([^,]+),(%d+),(%d+),(%d+)$")
            if bId and bId ~= "" and bId:find("%c") == nil then
                local d, r, c = tonumber(ds) or 0, tonumber(rs) or 0, tonumber(cs) or 0
                if d > 0 or r > 0 or c > 0 then
                    batches[bId] = { id = bId, deaths = d, emergencyReloads = r, consoleInterventions = c }
                    totD = totD + d
                    totR = totR + r
                    totC = totC + c
                    n = n + 1
                end
            end
        end
    end
    if n == 0 and (fallbackD > 0 or fallbackR > 0 or fallbackC > 0) then
        local uId = (type(fallbackId) == "string" and fallbackId ~= "" and fallbackId:find("%c") == nil) and fallbackId or nil
        if uId then
            batches[uId] = { id = uId, deaths = fallbackD, emergencyReloads = fallbackR, consoleInterventions = fallbackC }
        end
        return (next(batches) ~= nil and batches or nil), { id = uId, deaths = fallbackD, emergencyReloads = fallbackR, consoleInterventions = fallbackC }, fallbackD, fallbackR, fallbackC
    end
    if n == 0 then
        return nil, nil, 0, 0, 0
    end
    local onlyId = nil
    if n == 1 then for k, _ in pairs(batches) do onlyId = k end end
    return batches, { id = onlyId, deaths = totD, emergencyReloads = totR, consoleInterventions = totC }, totD, totR, totC
end

local function _encodeProfileForMarshal(p)
    if type(CBRCHM._state) == "table" and p == CBRCHM._state.profile then
        pcall(CBRCHM.CheckExternalDifficultyDrift)
    end
    local uBatches, uId, uD, uR, uC = _encodeBatchList(p)
    local out = {
        v = tonumber(p.v) or 2,
        runId = tostring(p.runId or ""),
        tier = tonumber(p.tier) or 3,
        world = tonumber(p.world) or 2,
        ironman = (tonumber(p.ironman) or 0) ~= 0 and 1 or 0,
        ddEligible = (tonumber(p.ddEligible) or 0) ~= 0 and 1 or 0,
        deaths = tonumber(p.deaths) or 0,
        emergencyReloads = tonumber(p.emergencyReloads) or 0,
        consoleInterventions = tonumber(p.consoleInterventions) or 0,
        u_batches = uBatches,
        u_id = uId,
        u_deaths = uD,
        u_reloads = uR,
        u_console = uC,
        activeSnapshotSeq = tonumber(p.activeSnapshotSeq) or 0,
        committedCheckpointToken = tostring(p.committedCheckpointToken or ""),
        manualSaveFallbackUsed = (tonumber(p.manualSaveFallbackUsed) or 0) ~= 0 and 1 or 0,
        journalContinuityLost = p.journalContinuityLost == true and 1 or 0,
        marshalIdentityLost = p.marshalIdentityLost == true and 1 or 0,
        stagedSnapshotSeq = tonumber(p.stagedSnapshotSeq) or 0,
        stagedCheckpointToken = tostring(p.stagedCheckpointToken or ""),
        requestedWorld = tonumber(p.requestedWorld) or ((tonumber(p.world) == 1) and 1 or 0),
        cirVerified = (p._sessionCirVerified == true) and 1 or 0,
        capturedRevision = tostring(p.capturedRevision or ""),
        capturedTemplateId = tostring(p.capturedTemplateId or ""),
        skippedCampaigns = _encodeCsvMap(p.skippedCampaigns),
        earnedCampaigns = _encodeCsvMap(p.earnedCampaigns),
        emittedCampaigns = _encodeCsvMap(p.emittedCampaigns),
        sawSodArea = p.sawSodArea == true and 1 or 0,
    }
    for key, def in pairs(CBRCHM.OPTION_DEFAULTS) do
        out["r_" .. key] = (p.rules and p.rules[key] ~= nil) and _asFlag(p.rules[key], def) or def
    end
    return out
end

local function _decodeProfileFromMarshal(tbl)
    if type(tbl) ~= "table" then return nil end
    local rules = {}
    for key, def in pairs(CBRCHM.OPTION_DEFAULTS) do
        local rv = tbl["r_" .. key]
        rules[key] = (rv ~= nil) and _asFlag(rv, def) or def
    end
    local world = tonumber(tbl.world) or 2
    local reqW = (tonumber(tbl.requestedWorld) or 0) > 0 and tonumber(tbl.requestedWorld) or ((world == 1) and 1 or nil)
    local batches, uncomm, totD, totR, totC = _decodeBatchList(
        tbl.u_batches, tbl.u_id,
        tonumber(tbl.u_deaths) or 0,
        tonumber(tbl.u_reloads) or 0,
        tonumber(tbl.u_console) or 0
    )
    local rawDeaths = tonumber(tbl.deaths) or 0
    local rawReloads = tonumber(tbl.emergencyReloads) or 0
    local rawConsole = tonumber(tbl.consoleInterventions) or 0
        local rawSeq = tonumber(tbl.activeSnapshotSeq) or 0
        local decTok = (type(tbl.committedCheckpointToken) == "string" and tbl.committedCheckpointToken ~= "")
            and tbl.committedCheckpointToken or nil
        local decProf = {
        v = tonumber(tbl.v) or 1,
        runId = (type(tbl.runId) == "string" and tbl.runId ~= "") and tbl.runId or CBRCHM._generateRunId(),
        tier = tonumber(tbl.tier) or 3,
        world = world,
        ironman = (tonumber(tbl.ironman) or 0) ~= 0 and 1 or 0,
        ddEligible = (tonumber(tbl.ddEligible) or 0) ~= 0 and 1 or 0,
        deaths = rawDeaths,
        emergencyReloads = rawReloads,
        consoleInterventions = rawConsole,
        _irnBatches = batches,
        _irnUncommitted = uncomm,
        _committedBase = {
            deaths = math.max(0, rawDeaths - totD),
            emergencyReloads = math.max(0, rawReloads - totR),
            consoleInterventions = math.max(0, rawConsole - totC),
        },
        activeSnapshotSeq = rawSeq,
        _importedFromSave = true,
        _loadedWorldSeq = rawSeq,
        committedCheckpointToken = decTok,
        _loadedWorldToken = decTok,
        manualSaveFallbackUsed = (tonumber(tbl.manualSaveFallbackUsed) or 0) ~= 0 and 1 or 0,
        journalContinuityLost = (tonumber(tbl.journalContinuityLost) or 0) ~= 0,
        marshalIdentityLost = (tonumber(tbl.marshalIdentityLost) or 0) ~= 0,
        stagedSnapshotSeq = tonumber(tbl.stagedSnapshotSeq) or 0,
        stagedCheckpointToken = (type(tbl.stagedCheckpointToken) == "string" and tbl.stagedCheckpointToken ~= "") and tbl.stagedCheckpointToken or nil,
        requestedWorld = reqW,
        -- Session-local CIR verification (R12): never trust marshalled cirVerified across restarts.
        cirVerified = false,
        _sessionCirVerified = (world ~= 1 and reqW ~= 1),
        capturedRevision = (type(tbl.capturedRevision) == "string" and tbl.capturedRevision ~= "") and tbl.capturedRevision or nil,
        capturedTemplateId = (type(tbl.capturedTemplateId) == "string" and tbl.capturedTemplateId ~= "") and tbl.capturedTemplateId or nil,
        skippedCampaigns = (type(tbl.skippedCampaigns) == "string") and _decodeCsvMap(tbl.skippedCampaigns) or nil,
        earnedCampaigns = (type(tbl.earnedCampaigns) == "string") and _decodeCsvMap(tbl.earnedCampaigns) or {},
        emittedCampaigns = (type(tbl.emittedCampaigns) == "string") and _decodeCsvMap(tbl.emittedCampaigns) or {},
        sawSodArea = (tonumber(tbl.sawSodArea) or 0) ~= 0,
        rules = rules,
    }
    CBRCHM.ReconcileProfileTier(decProf)
    return decProf
end

function CBRCHM._RegisterMarshalHandler()
    if CBRCHM._state.marshalRegistered then return end
    if type(_G.EEex_Sprite_AddMarshalHandlers) ~= "function" then return end
    _G.EEex_Sprite_AddMarshalHandlers(
        "CEBG_RunProfile",
        function(sprite)
            if type(_G.EEex) == "table" and type(_G.EEex.IsMarshallingCopy) == "function"
                and _G.EEex.IsMarshallingCopy() then
                return {}
            end
            CBRCHM._resolveMarshalledCandidates()
            local p1 = _getCharsOnlyPlayer1()
            if not p1 then
                local st = CBRCHM._state
                local sId = _spriteId(sprite)
                local cands = st.marshalCandidates
                if type(cands) == "table" then
                    for _, cand in ipairs(cands) do
                        local cid = _candId(cand)
                        if (cand.sprite == sprite or (cid ~= nil and sId ~= nil and cid == sId))
                            and type(cand.profile) == "table" then
                            return _encodeProfileForMarshal(cand.profile)
                        end
                    end
                end
                local expectedId = st and (st.knownPlayer1Id or (type(st.profile) == "table" and st.profile._player1SpriteId)) or nil
                local expectedSprite = st and st.knownPlayer1Sprite or nil
                local rawSlotId = _rawSlot0Id()
                if type(st.profile) == "table" and (
                    (expectedSprite ~= nil and sprite == expectedSprite)
                    or (expectedId ~= nil and sId ~= nil and sId == expectedId)
                    or (expectedId == nil and rawSlotId ~= nil and sId ~= nil and sId == rawSlotId)
                ) then
                    return _encodeProfileForMarshal(st.profile)
                end
                return {}
            end
            if not _matchesSprite(sprite, p1) then
                return {}
            end
            local p = CBRCHM._state.profile
            if not p then
                local cands = CBRCHM._state.marshalCandidates
                local p1Id = _spriteId(p1)
                if type(cands) == "table" then
                    for _, cand in ipairs(cands) do
                        local cid = _candId(cand)
                        if type(cand.profile) == "table" and (
                            cand.sprite == sprite
                            or (cid ~= nil and p1Id ~= nil and cid == p1Id)
                            or cid == nil
                        ) then
                            return _encodeProfileForMarshal(cand.profile)
                        end
                    end
                end
                return {}
            end
            return _encodeProfileForMarshal(p)
        end,
        function(sprite, data)
            if type(data) ~= "table" or next(data) == nil then return end
            local decoded = _decodeProfileFromMarshal(data)
            if not decoded then return end
            -- Only accept profile owned by real Player1 (ignore companions/clones).
            -- Use m_characters-only lookup during Unmarshal so portrait 0 can never discard a queued Hero profile.
            local p1 = _getCharsOnlyPlayer1()
            if p1 then
                if _matchesSprite(sprite, p1) then
                    CBRCHM._state.marshalledProfile = decoded
                    CBRCHM._state.profile = decoded
                    CBRCHM.SeedOptions()
                    return
                end
                local p1Id = _spriteId(p1)
                local sId = _spriteId(sprite)
                if p1Id ~= nil and sId ~= nil and sId ~= p1Id then
                    return
                end
            end
            -- During CGameSprite::Unmarshal, m_characters:get(0) (or its m_id) may not be populated yet.
            local st = CBRCHM._state
            st.marshalCandidates = st.marshalCandidates or {}
            st.marshalCandidates[#st.marshalCandidates + 1] = { sprite = sprite, id = _spriteId(sprite), profile = decoded }
        end
    )
    CBRCHM._state.marshalRegistered = true
end

function CBRCHM.IsIronmanSubsystemAvailable()
    if CBRCHM.ironmanRefused ~= nil then
        return false
    end
    local irn = _G.CBRIRN
    return type(irn) == "table" and irn.core ~= false
        and type(irn.SaveJournal) == "function"
        and type(irn.RequestCheckpoint) == "function"
        and type(irn.SyncOnLoad) == "function"
        and (type(irn.IsStorageAvailable) ~= "function" or irn.IsStorageAvailable() == true)
end

function CBRCHM.ApplyPendingRunSelection(sel)
    if type(sel) ~= "table" then return nil end
    local rules = {}
    local cfg = CBRCHM._loadConfig()
    for key, def in pairs(CBRCHM.OPTION_DEFAULTS) do
        if type(sel.rules) == "table" and sel.rules[key] ~= nil then
            rules[key] = _asFlag(sel.rules[key], def)
        else
            rules[key] = cfg[key] ~= nil and cfg[key] or def
        end
    end
    local wantIronman = (tonumber(sel.ironman) or 0) ~= 0
    local ironmanOk = (not wantIronman) or CBRCHM.IsIronmanSubsystemAvailable()
    local ironmanRefusedMsg = nil
    if wantIronman and not ironmanOk then
        ironmanRefusedMsg = CBRCHM.ironmanRefused or "CBRIRN backup subsystem unavailable"
        CBRCHM.ironmanRefused = ironmanRefusedMsg
        pcall(print, "[CBR Challenge Mode] Ironman refused: " .. tostring(ironmanRefusedMsg))
    end
    local p = {
        v = 2,
        runId = CBRCHM._generateRunId(),
        tier = tonumber(sel.tier) or 3,
        world = tonumber(sel.world) or 2,
        ironman = (wantIronman and ironmanOk) and 1 or 0,
        ironmanRefused = ironmanRefusedMsg,
        ddEligible = (tonumber(sel.ddEligible) or 0) ~= 0 and 1 or 0,
        deaths = 0,
        emergencyReloads = 0,
        consoleInterventions = 0,
        activeSnapshotSeq = 0,
        _loadedWorldSeq = 0,
        _freshNewRun = true,
        committedCheckpointToken = nil,
        _loadedWorldToken = nil,
        manualSaveFallbackUsed = 0,
        journalContinuityLost = false,
        marshalIdentityLost = false,
        stagedSnapshotSeq = nil,
        stagedCheckpointToken = nil,
        requestedWorld = tonumber(sel.requestedWorld) or tonumber(sel.world) or 2,
        cirVerified = (tonumber(sel.requestedWorld or sel.world) ~= 1),
        _sessionCirVerified = (tonumber(sel.requestedWorld or sel.world) ~= 1),
        capturedRevision = sel.capturedRevision,
        capturedTemplateId = sel.capturedTemplateId,
        skippedCampaigns = nil,
        earnedCampaigns = {},
        emittedCampaigns = {},
        sawSodArea = false,
        rules = rules,
    }
    CBRCHM.ReconcileProfileTier(p)
    CBRCHM._state.profile = p
    CBRCHM._state.marshalledProfile = p
    CBRCHM._state.lastSyncedSaveKey = nil
    CBRCHM._state.lastBackTravelOpen = nil
    CBRCHM._state.lastCzstlEnabled = nil
    CBRCHM._state.lastCzqlEnabled = nil
    CBRCHM._state.lastCzsxpEnabled = nil
    CBRCHM._state.lastXpCapEnabled = nil
    CBRCHM._state.lastPhysCapEnabled = nil
    if type(_G.CBRCRT) == "table" and type(_G.CBRCRT.InitCampaignEligibility) == "function" then
        pcall(_G.CBRCRT.InitCampaignEligibility, p)
    end
    CBRCHM.SeedOptions()
    if type(_G.CBRIRN) == "table" and type(_G.CBRIRN.SaveJournal) == "function" then
        pcall(_G.CBRIRN.SyncOnLoad, p)
    end
    CBRCHM._syncSaveGlobals(true)
    CBRCHM._syncArena()
    CBRCHM._syncCompanionModules()
    return p
end

function CBRCHM.ApplyEnginePreset(diffLevel, noDmgInc, maxHpOn, storyModeOn)
    if type(_G.Infinity_ChangeOption) ~= "function" then return end
    local prev = CBRCHM._state.bypassOptionGuard
    CBRCHM._state.bypassOptionGuard = true
    pcall(_G.Infinity_ChangeOption, 12, diffLevel, 8)
    pcall(_G.Infinity_ChangeOption, 64, noDmgInc, 8)
    pcall(_G.Infinity_ChangeOption, 55, maxHpOn, 8)
    pcall(_G.Infinity_ChangeOption, 65, storyModeOn, 8)
    CBRCHM._state.bypassOptionGuard = prev
end

local function _isGermanUI()
    if type(_G.Infinity_GetINIString) ~= "function" then return false end
    local ok, lang = pcall(_G.Infinity_GetINIString, "Language", "Text", "")
    return ok and type(lang) == "string" and lang:lower():find("de_de", 1, true) ~= nil
end

function CBRCHM.GetTaintConfirmBodyText()
    if _isGermanUI() then
        return "Zu Custom Run wechseln?\n\nDiese Änderung stuft deinen Durchlauf als Custom Run ein. Deine tatsächlichen Regeln werden sachlich auf deinem Zertifikat aufgeführt."
    end
    return "Switch to Custom Run?\n\nChanging this setting turns your run into a Custom Run. Your actual rules will be listed factually on your run certificate."
end

function CBRCHM.GetTaintConfirmYesText()
    return _isGermanUI() and "Zu Custom wechseln" or "Switch to Custom"
end

function CBRCHM.GetTaintConfirmNoText()
    return _isGermanUI() and "Aktuellen Modus behalten" or "Keep Current Mode"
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
    if not CBRCHM.IsRuleApplicable(key) then return false end
    if _asFlag(currentWorkingValue, 1) ~= 1 then return false end
    if not CBRCHM._isSaveActive() then return false end
    local p = CBRCHM._state.profile
    if p then
        if (tonumber(p.tier) or 3) == 3 then return false end
        if (tonumber(p.tier) or 3) == 2 and CBRCHM._BRUTAL_SET[key] then return false end
    elseif (tonumber(_G.EEex_GameState_GetGlobalInt and _G.EEex_GameState_GetGlobalInt("CEBG_CHALLENGE_TAINTED") or nil) or 0) ~= 0 then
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

    -- 6. Campaign back-travel toggle (Modpack 680 / CBMEWP)
    -- Always invoke SyncBackTravel so era transitions never stall behind a boolean cache.
    local backOpen = not CBRCHM.IsRuleActive("BackTravelClosed")
    local ewp = _G.CBMEWP
    if type(ewp) == "table" and type(ewp.SyncBackTravel) == "function" then
        local ok, applied = pcall(ewp.SyncBackTravel, backOpen)
        if ok and applied == true then
            st.lastBackTravelOpen = backOpen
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

function CBRCHM._verifyProfileCirNow(p)
    if type(p) ~= "table" then return end
    if (tonumber(p.requestedWorld) ~= 1 and tonumber(p.world) ~= 1) then
        p._sessionCirVerified = true
        p.cirVerified = true
        return
    end
    if p._sessionCirVerified == true then
        return
    end
    local runMod = _G.CBRRUN
    local nowTick = CBRCHM._getWorldTick()
    local isV2Plus = (tonumber(p.v) or 1) >= 2
    local flprState = _getGlobalInt("flpr_state") or 0
    if flprState == 2 then
        local okCir = false
        local isActiveRev = false
        local committedRev = (type(runMod) == "table" and type(runMod.GetCommittedCirRevision) == "function")
            and runMod.GetCommittedCirRevision() or nil
        if committedRev ~= nil and type(runMod) == "table" then
            if type(runMod.VerifyActiveRevision) == "function" then
                isActiveRev = runMod.VerifyActiveRevision(committedRev) == true
            end
            if type(runMod.VerifyOfficialRevision) == "function" then
                if isV2Plus then
                    if p.capturedRevision ~= nil and committedRev == tostring(p.capturedRevision):lower() then
                        okCir = runMod.VerifyOfficialRevision(committedRev) == true
                    end
                else
                    okCir = runMod.VerifyOfficialRevision(committedRev) == true
                end
            end
            if okCir then isActiveRev = true end
        end
        if not okCir then
            p.tier = 3
            -- Separate world identity from official eligibility: valid non-official CIR presets stay Uncharted (P2-12).
            p.world = isActiveRev and 1 or 2
        else
            p.world = 1
        end
        p.cirVerified = okCir
        p._sessionCirVerified = true
    elseif flprState ~= 0 then
        -- flpr_state == 1 (CAPTURE_INCOMPLETE) or invalid state immediately downgrades to Custom.
        p.tier = 3
        p.world = 2
        p.cirVerified = false
        p._sessionCirVerified = true
    elseif not isV2Plus then
        p.tier = 3
        p.world = 2
        p.cirVerified = false
        p._sessionCirVerified = true
    else
        p.cirVerifyStartTick = p.cirVerifyStartTick or nowTick
        local elapsedWorld = (type(nowTick) == "number" and type(p.cirVerifyStartTick) == "number")
            and (nowTick - p.cirVerifyStartTick) or 0
        if elapsedWorld >= 45 then
            p.tier = 3
            p.world = 2
            p.cirVerified = false
            p._sessionCirVerified = true
        end
    end
end

function CBRCHM._syncSaveGlobals(force)
    if not (_G.EEex_GameState_GetGlobalInt or _G.EEex_GameState_GetGlobal)
        or not (_G.EEex_GameState_SetGlobalInt or _G.EEex_GameState_SetGlobal)
        or type(_G.EEex_Sprite_GetInPortrait) ~= "function" then
        return
    end
    local okP0, p0 = pcall(_G.EEex_Sprite_GetInPortrait, 0)
    if not okP0 or p0 == nil then return end

    CBRCHM._resolveMarshalledCandidates()
    local st = CBRCHM._state
    -- Defer profile initialization and save-global writes while Player1 unmarshal candidates are pending
    -- or Player1 is not yet resolved in m_characters (never bind portrait-0 companion as Player1).
    if type(st.marshalCandidates) == "table" and #st.marshalCandidates > 0 then
        return
    end
    local strictP1 = CBRCHM._getStrictPlayer1()
    if not strictP1 then
        return
    end
    local okId, p0Id = pcall(function() return strictP1.m_id end)
    local active = CBRCHM.IsActive() and 1 or 0
    local noBalth = CBRCHM.IsRuleActive("BlockBalthazarBargain") and 1 or 0
    local capsPaused = CBRCHM.IsRuleActive("ChapterXpCaps") and 0 or 1
    local bridgeSeqOff = CBRCHM.IsRuleActive("BridgeSequencers") and 0 or 1
    local backTravelOpen = CBRCHM.IsRuleActive("BackTravelClosed") and 0 or 1

    -- Only consume pending New Game selection for a genuinely fresh start without
    -- an existing marshalled profile (never overwrite an unrelated loaded save).
    local runMod = _G.CBRRUN
    local pending = type(runMod) == "table" and type(runMod.PeekPendingSelection) == "function"
        and runMod.PeekPendingSelection() or nil
    local inFlight = type(runMod) == "table" and type(runMod.IsNewGameLaunchInFlight) == "function"
        and runMod.IsNewGameLaunchInFlight() or false
    if pending and not st.profile and not st.marshalledProfile then
        local hasExisting = ((_getGlobalInt("CEBG_RUN_PROFILE_V") or 0) > 0)
            or ((_getGlobalInt("CEBG_CHALLENGE_PURE") or 0) ~= 0)
            or ((_getGlobalInt("CEBG_CHALLENGE_TAINTED") or 0) ~= 0)
            or ((_getGlobalInt("CEBG_RUN_DEATHS") or 0) > 0)
            or ((_getGlobalInt("CEBG_RUN_RELOADS") or 0) > 0)
            or ((_getGlobalInt("CEBG_RUN_CONSOLE_CNT") or 0) > 0)
        local worldTicks = CBRCHM._getWorldTick() or 0
        local isFresh = (not hasExisting) and (inFlight or (_getGlobalInt("FLPR_FRESH") == 1) or worldTicks < 30)
        if isFresh then
            runMod.ConsumePendingSelection()
            CBRCHM.ApplyPendingRunSelection(pending)
            return
        else
            runMod.ClearPendingForLoad()
        end
    elseif pending and (st.profile or st.marshalledProfile) then
        if type(runMod.ClearPendingForLoad) == "function" then
            runMod.ClearPendingForLoad()
        end
    end

    -- Initialize or migrate active save profile once Player1 is available.
    if not st.profile then
        if st.marshalledProfile then
            st.profile = st.marshalledProfile
        elseif (_getGlobalInt("CEBG_RUN_PROFILE_V") or 0) >= 1 then
            -- Existing run save whose marshal payload is missing (R09): recover saved globals,
            -- preserve gameplay settings, and withhold official Gold/Silver certification.
            local cfg = CBRCHM._loadConfig()
            local rules = {}
            for k, v in pairs(cfg) do rules[k] = _asFlag(v, CBRCHM.OPTION_DEFAULTS[k] or 0) end
            rules.Enabled = ((_getGlobalInt("CEBG_CHALLENGE_ACTIVE") or 0) ~= 0) and 1 or 0
            rules.BlockBalthazarBargain = ((_getGlobalInt("CBR_CHM_NO_BALTH_ALLY") or 0) ~= 0) and 1 or 0
            rules.ChapterXpCaps = ((_getGlobalInt("CBR_CHM_CAPS_PAUSED") or 0) == 0) and 1 or 0
            rules.BridgeSequencers = ((_getGlobalInt("CBR_CHM_BRIDGE_SEQ_OFF") or 0) == 0) and 1 or 0
            rules.BackTravelClosed = ((_getGlobalInt("CBR_CHM_BACKTRAVEL_OPEN") or 0) == 0) and 1 or 0
            local recWorld = (_getGlobalInt("CEBG_RUN_WORLD") == 1) and 1 or 2
            local recSeq = _getGlobalInt("CEBG_RUN_SNAP_SEQ") or 0
            st.profile = {
                v = 1,
                runId = CBRCHM._generateRunId(),
                tier = 3,
                world = recWorld,
                requestedWorld = recWorld,
                cirVerified = false,
                _sessionCirVerified = (recWorld ~= 1),
                ironman = ((_getGlobalInt("CEBG_RUN_IRONMAN") or 0) ~= 0) and 1 or 0,
                ddEligible = ((_getGlobalInt("CEBG_RUN_DD_ELIG") or 0) ~= 0) and 1 or 0,
                deaths = _getGlobalInt("CEBG_RUN_DEATHS") or 0,
                emergencyReloads = _getGlobalInt("CEBG_RUN_RELOADS") or 0,
                consoleInterventions = _getGlobalInt("CEBG_RUN_CONSOLE_CNT") or 0,
                activeSnapshotSeq = recSeq,
                _loadedWorldSeq = recSeq,
                marshalIdentityLost = true,
                journalContinuityLost = true,
                rules = rules,
            }
        else
            -- Legacy save migration: inherit saved tier from CEBG_CHALLENGE_TAINTED or INI.
            local cfg = CBRCHM._loadConfig()
            local rules = {}
            for k, v in pairs(cfg) do rules[k] = _asFlag(v, CBRCHM.OPTION_DEFAULTS[k] or 0) end
            local legacyTainted = (_getGlobalInt("CEBG_CHALLENGE_TAINTED") or 0) ~= 0
            local tier = legacyTainted and 3 or (CBRCHM.IsPurityEligible() and 1 or 3)
            local world = ((_getGlobalInt("flpr_state") or 0) ~= 0) and 1 or 2
            local recSeq = _getGlobalInt("CEBG_RUN_SNAP_SEQ") or 0
            st.profile = {
                v = 1,
                runId = CBRCHM._generateRunId(),
                tier = tier,
                world = world,
                requestedWorld = world,
                cirVerified = false,
                _sessionCirVerified = (world ~= 1),
                ironman = 0,
                ddEligible = 0,
                deaths = _getGlobalInt("CEBG_RUN_DEATHS") or 0,
                emergencyReloads = _getGlobalInt("CEBG_RUN_RELOADS") or 0,
                consoleInterventions = _getGlobalInt("CEBG_RUN_CONSOLE_CNT") or 0,
                activeSnapshotSeq = recSeq,
                _loadedWorldSeq = recSeq,
                rules = rules,
            }
            CBRCHM.ReconcileProfileTier(st.profile)
        end
    end

    local p = st.profile
    CBRCHM._verifyProfileCirNow(p)
    CBRCHM.ReconcileProfileTier(p)
    -- Recompute rule globals from the resolved profile (never stale pre-recovery INI values; P2-07).
    active = CBRCHM.IsActive() and 1 or 0
    noBalth = CBRCHM.IsRuleActive("BlockBalthazarBargain") and 1 or 0
    capsPaused = CBRCHM.IsRuleActive("ChapterXpCaps") and 0 or 1
    bridgeSeqOff = CBRCHM.IsRuleActive("BridgeSequencers") and 0 or 1
    backTravelOpen = CBRCHM.IsRuleActive("BackTravelClosed") and 0 or 1
    local tier = tonumber(p and p.tier) or 3
    local pureElig = (tier == 1) and 1 or 0
    local saveKey = string.format("%s:%d:%d:%d:%d:%d:%d:%d:%d:%d:%d",
        tostring(okId and p0Id or 0), active, noBalth, capsPaused, bridgeSeqOff, backTravelOpen,
        tier, tonumber(p.deaths) or 0, tonumber(p.emergencyReloads) or 0, tonumber(p.consoleInterventions) or 0,
        tonumber(p.activeSnapshotSeq) or 0)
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
        _setGlobalInt("CBR_CHM_CAPS_PAUSED", capsPaused)
        _setGlobalInt("CBR_CHM_BRIDGE_SEQ_OFF", bridgeSeqOff)
        _setGlobalInt("CBR_CHM_BACKTRAVEL_OPEN", backTravelOpen)
        _setGlobalInt("CEBG_RUN_PROFILE_V", 1)
        _setGlobalInt("CEBG_RUN_TIER", tier)
        _setGlobalInt("CEBG_RUN_WORLD", tonumber(p.world) or 2)
        _setGlobalInt("CEBG_RUN_IRONMAN", tonumber(p.ironman) or 0)
        _setGlobalInt("CEBG_RUN_DD_ELIG", tonumber(p.ddEligible) or 0)
        _setGlobalInt("CEBG_RUN_DEATHS", tonumber(p.deaths) or 0)
        _setGlobalInt("CEBG_RUN_RELOADS", tonumber(p.emergencyReloads) or 0)
        _setGlobalInt("CEBG_RUN_CONSOLE_CNT", tonumber(p.consoleInterventions) or 0)
        _setGlobalInt("CEBG_RUN_SNAP_SEQ", tonumber(p.activeSnapshotSeq) or 0)

        if tier == 1 then
            _setGlobalInt("CEBG_CHALLENGE_PURE", 1)
            _setGlobalInt("CEBG_CHALLENGE_TAINTED", 0)
        elseif tier == 2 then
            _setGlobalInt("CEBG_CHALLENGE_PURE", 0)
            _setGlobalInt("CEBG_CHALLENGE_TAINTED", 0)
        else
            _setGlobalInt("CEBG_CHALLENGE_PURE", 0)
            _setGlobalInt("CEBG_CHALLENGE_TAINTED", 1)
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
    if st.profile then
        st.profile.rules = st.profile.rules or {}
        st.profile.rules[key] = clean
        -- Relaxing an applicable official rule transitions Gold/Silver to Custom.
        -- Disabling the master Enabled switch downgrades BOTH Gold and Silver.
        if clean == 0 and CBRCHM.IsCorePurityKey(key) and CBRCHM.IsRuleApplicable(key) then
            if key == "Enabled" or st.profile.tier == 1 or (st.profile.tier == 2 and CBRCHM._BASELINE_SET[key]) then
                st.profile.tier = 3
            end
        end
    end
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
    st.lastBackTravelOpen = nil
    st.lastSyncedSaveKey = nil
    if type(_G.Infinity_SetINIValue) == "function" then
        pcall(_G.Infinity_SetINIValue, "Challenge Mode", key, clean)
    end
    CBRCHM._syncSaveGlobals(true)
    CBRCHM._syncArena()
    CBRCHM._syncCompanionModules()
end

_spriteId = function(sprite)
    if not sprite then return nil end
    local ok, id = pcall(function() return sprite.m_id end)
    if ok and type(id) == "number" and id > 0 and id < math.huge and math.floor(id) == id then
        return id
    end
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
                local okCnt, cnt = pcall(function()
                    if parsedEnemy and p.countAllOfTypeInRange ~= nil then
                        return p:countAllOfTypeInRange(parsedEnemy, 400)
                    end
                    return p:countAllOfTypeStringInRange("[ENEMY]", 400)
                end)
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
    if not sprite or type(_G.EEex_Utility_IterateCPtrList) ~= "function" then
        return
    end
    local okLists, lists = pcall(function() return sprite.m_memorizedSpellsMage end)
    if not okLists or not lists then return end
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
    local irn = _G.CBRIRN
    local nowEpoch = (type(irn) == "table" and type(irn._clockOverride) == "function")
        and (tonumber(irn._clockOverride()) or 0)
        or ((type(os) == "table" and type(os.time) == "function") and (tonumber(os.time()) or 0) or 0)
    local isPausedIronmanDue = (st.profile ~= nil and (tonumber(st.profile.ironman) or 0) == 1
        and (st.lastEpochChecked == nil or (nowEpoch - st.lastEpochChecked) >= 5))
    if st.lastTickChecked == now and not isPausedIronmanDue then return end
    st.lastTickChecked = now
    st.lastEpochChecked = nowEpoch

    if type(_G.CBRCRT) == "table" and type(_G.CBRCRT.FlushPendingModal) == "function"
        and type(_G.Infinity_IsMenuOnStack) == "function" then
        local okS, onStart = pcall(_G.Infinity_IsMenuOnStack, "START")
        if okS and (onStart ~= nil and onStart ~= false and onStart ~= 0) then
            pcall(_G.CBRCRT.FlushPendingModal)
        end
    end

    -- Flush any batched OPTIONS_GAMEPLAY downgrade confirmation once the panel closes.
    if st.optionBatchScheduled and (#st.pendingOptionBatch > 0) then
        local onOpts = false
        if type(_G.Infinity_IsMenuOnStack) == "function" then
            local okO, v = pcall(_G.Infinity_IsMenuOnStack, "OPTIONS_GAMEPLAY")
            onOpts = okO and (v ~= nil and v ~= false and v ~= 0)
        end
        if not onOpts then
            CBRCHM.FlushPendingOptionBatch()
        end
    end

    if not CBRCHM.IsIronmanSubsystemAvailable() then
        CBRCHM.ironmanRefused = CBRCHM.ironmanRefused or "CBRIRN backup subsystem unavailable"
        if not CBRCHM._ironmanRefusalLogged then
            CBRCHM._ironmanRefusalLogged = true
            pcall(print, "[CBR Challenge Mode] Ironman refused: " .. tostring(CBRCHM.ironmanRefused))
        end
    end
    if type(_G.CBRIRN) == "table" and type(_G.CBRIRN.InstallMenuGuards) == "function" then
        local allInstalled = false
        if type(_G.CBRIRN.AreAllMenuGuardsInstalled) == "function" then
            allInstalled = (_G.CBRIRN.AreAllMenuGuardsInstalled() == true)
        elseif _G.CBRIRN._state and _G.CBRIRN._state.saveGuardWrapped then
            allInstalled = true
        end
        if not allInstalled then
            if st.lastGuardRetryTick == nil or (now - st.lastGuardRetryTick) >= 30 then
                st.lastGuardRetryTick = now
                pcall(_G.CBRIRN.InstallMenuGuards)
            end
        end
    end

    CBRCHM._syncSaveGlobals(false)
    CBRCHM._syncArena()
    CBRCHM._syncCompanionModules()
    if st.profile and CBRCHM._isSaveActive() then
        -- 30-tick defense-in-depth for external baldur.lua edits.
        if st.lastDiffCheckTick == nil or (now - st.lastDiffCheckTick) >= 30 then
            st.lastDiffCheckTick = now
            CBRCHM.CheckExternalDifficultyDrift()
        end
        local strictP1 = CBRCHM._getStrictPlayer1()
        if strictP1 ~= nil then
            if type(_G.CBRIRN) == "table" and type(_G.CBRIRN.OnTick) == "function" then
                local p1Dead = not _isSpriteAlive(strictP1)
                local chapter = _getGlobalInt("CHAPTER") or 0
                local areaRes = ""
                local okA, ar = pcall(function()
                    return strictP1.m_pArea and strictP1.m_pArea.m_resref and strictP1.m_pArea.m_resref:get()
                end)
                if okA and type(ar) == "string" then areaRes = _norm(ar) end
                -- Avoid per-tick LOS scans while idle: cache last confirmed Ironman sample between polls.
                local okCtr, ctr = pcall(function()
                    return EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nCombatCounter
                end)
                local inCombat = (okCtr and type(ctr) == "number" and ctr > 0)
                if not inCombat then
                    local okArea, areaCtr = pcall(function()
                        return strictP1.m_pArea and strictP1.m_pArea.m_combatCounter
                    end)
                    inCombat = (okArea and type(areaCtr) == "number" and areaCtr > 0)
                end
                if not inCombat and (tonumber(st.profile.ironman) or 0) == 1 then
                    if st.lastIronmanCombatTick == nil or (now - st.lastIronmanCombatTick) >= 15 then
                        st.lastIronmanCombatTick = now
                        st.lastIronmanCombatVal = CBRCHM._isInCombat(now)
                    end
                    inCombat = st.lastIronmanCombatVal == true
                end
                pcall(_G.CBRIRN.OnTick, st.profile, inCombat, p1Dead, chapter, areaRes)
            end
            if type(_G.CBRCRT) == "table" and type(_G.CBRCRT.CheckMilestones) == "function"
                and not (type(st.marshalCandidates) == "table" and #st.marshalCandidates > 0) then
                pcall(_G.CBRCRT.CheckMilestones, st.profile)
            end
        end
    end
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
        if p0 and type(_G.EEex_UDToPtr) == "function" then
            local okArea, area = pcall(function() return p0.m_pArea end)
            if okArea and area then
                local okPtr, areaPtr = pcall(_G.EEex_UDToPtr, area)
                if okPtr and areaPtr then
                    if st.lastAreaPtr and st.lastAreaPtr ~= areaPtr then
                        st.skullTraps = {}
                    end
                    st.lastAreaPtr = areaPtr
                end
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

CBRCHM._wrappedReformFuncs = CBRCHM._wrappedReformFuncs or setmetatable({}, { __mode = "k" })

function CBRCHM._HookReformButton()
    if CBRCHM._state.uiHooked then return end
    local ok = pcall(function()
        local cs = _G.characterScreen
        local t = type(cs)
        if t ~= "table" and t ~= "userdata" then return end
        local target = cs
        if t == "userdata" then
            local mt = getmetatable(cs)
            if type(mt) ~= "table" then return end
            local idx = rawget(mt, "__index")
            target = (type(idx) == "table") and idx or mt
        end
        if type(target) ~= "table" then return end
        local curClickable = target.IsReformPartyButtonClickable or cs.IsReformPartyButtonClickable
        if type(curClickable) == "function" and not CBRCHM._wrappedReformFuncs[curClickable] then
            local origClickable = curClickable
            local origClick = target.OnReformPartyButtonClick or cs.OnReformPartyButtonClick
            local wrappedClickable = function(self, ...)
                if CBRCHM.IsRuleActive("LockReformInCombat") and CBRCHM._isInCombat() then
                    return false
                end
                return origClickable(self, ...)
            end
            target.IsReformPartyButtonClickable = wrappedClickable
            CBRCHM._wrappedReformFuncs[wrappedClickable] = true
            if type(origClick) == "function" and not CBRCHM._wrappedReformFuncs[origClick] then
                local wrappedClick = function(self, ...)
                    if CBRCHM.IsRuleActive("LockReformInCombat") and CBRCHM._isInCombat() then
                        CBRCHM._notify("reform", "Cannot remove party members while in combat.")
                        return
                    end
                    return origClick(self, ...)
                end
                target.OnReformPartyButtonClick = wrappedClick
                CBRCHM._wrappedReformFuncs[wrappedClick] = true
            end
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
        CBRCHM_StoreVigilance_Desc = "Activates four-tier merchant security, escalating store vigilance, Fine/Refuse consequences, and blocked fence stealing (requires Modpack 701). Disabling mid-run switches to Custom Run.",
        CBRCHM_EmotionNoStack = "Emotion: Courage / Hope Exclusivity",
        CBRCHM_EmotionNoStack_Desc = "Makes Emotion, Courage and Emotion, Hope mutually exclusive (requires Rebalance 301). ON in Gold and Silver.",
        CBRCHM_LethalDragonMelee = "Lethal Dragon Melee",
        CBRCHM_LethalDragonMelee_Desc = "Brutal rule: dragons gain lethal vorpal strikes on melee hits (requires Rebalance 110). ON in Gold, OFF in Silver.",
        CBRCHM_BridgeSequencers = "Insane Bridge Mage Sequencers",
        CBRCHM_BridgeSequencers_Desc = "Brutal rule: Boareskyr bridge Insane mages fire two-spell sequencers (requires SoD Remix 256/257). ON in Gold, OFF in Silver.",
        CBRCHM_StrictPotions = "Strict Potion Uniqueness (Genius)",
        CBRCHM_StrictPotions_Desc = "Brutal rule: prevents stacking multiple Potions of Genius (requires Rebalance 331). ON in Gold, OFF in Silver.",
        CBRCHM_BackTravelClosed = "Close Campaign Back-Travel",
        CBRCHM_BackTravelClosed_Desc = "Brutal rule: locks worldmap travel back to earlier campaigns (requires Modpack 680). ON in Gold, OFF in Silver.",
        CBRCHM_BaelothSpellbook = "Normalize Baeloth Spellbook",
        CBRCHM_BaelothSpellbook_Desc = "Brutal rule: trims Baeloth's bonus spells to standard sorcerer limits on spawn/join (requires Modpack 235). ON in Gold, OFF in Silver.",
        CBRCHM_BugEmergencyConsole = "Bug Emergency / Console (Optional)",
        CBRCHM_BugEmergencyConsole_Desc = "Unlock Ctrl+Space and Ctrl+J to recover from stuck quests or bugs. Keeps Gold/Silver intact and increments Console Interventions on your certificate.",
        CBRCHM_ExportCertificate = "Export Run Certificate Now",
        CBRCHM_ExportCertificate_Desc = "Writes a snapshot HTML + JSON run certificate into Documents/<engine_name>/Certificates/ immediately.",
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
    "CBRCHM_EmotionNoStack",
    "CBRCHM_LethalDragonMelee",
    "CBRCHM_BridgeSequencers",
    "CBRCHM_StrictPotions",
    "CBRCHM_BackTravelClosed",
    "CBRCHM_BaelothSpellbook",
    "CBRCHM_BlockWands",
    "CBRCHM_BlockTraps",
    "CBRCHM_BlockWishMulti",
    "CBRCHM_BlockTimeStopChain",
    "CBRCHM_TimeStopNoHostile",
    "CBRCHM_PhysicalResCap",
    "CBRCHM_SyncArenaLocks",
    "CBRCHM_DungeonPursuit",
    "CBRCHM_BugEmergencyConsole",
}

function CBRCHM.SeedOptions()
    if type(_G.EEex_Options_Get) ~= "function" then return end
    for _, id in ipairs(CBRCHM._OPTION_IDS) do
        local opt = _G.EEex_Options_Get(id)
        if opt then
            local val = opt._read and opt:_read() or nil
            if val ~= nil then
                if opt._set then opt:_set(val, true) end
                if opt._setWorkingValue then opt:_setWorkingValue(val) end
            end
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
        { id = "CBRCHM_EmotionNoStack",        key = "EmotionNoStack",        def = 1 },
        { id = "CBRCHM_LethalDragonMelee",     key = "LethalDragonMelee",     def = 1 },
        { id = "CBRCHM_BridgeSequencers",      key = "BridgeSequencers",      def = 1 },
        { id = "CBRCHM_StrictPotions",         key = "StrictPotions",         def = 1 },
        { id = "CBRCHM_BackTravelClosed",      key = "BackTravelClosed",      def = 1 },
        { id = "CBRCHM_BaelothSpellbook",      key = "BaelothSpellbook",      def = 1 },
        { id = "CBRCHM_BlockWands",            key = "BlockWands",            def = 0 },
        { id = "CBRCHM_BlockTraps",            key = "BlockTraps",            def = 1 },
        { id = "CBRCHM_BlockWishMulti",        key = "BlockWishMulti",        def = 1 },
        { id = "CBRCHM_BlockTimeStopChain",    key = "BlockTimeStopChain",    def = 1 },
        { id = "CBRCHM_TimeStopNoHostile",     key = "TimeStopNoHostile",     def = 0 },
        { id = "CBRCHM_PhysicalResCap",        key = "PhysicalResCap",        def = 1 },
        { id = "CBRCHM_SyncArenaLocks",        key = "SyncArenaLocks",        def = 1 },
        { id = "CBRCHM_DungeonPursuit",        key = "DungeonPursuit",        def = 1 },
        { id = "CBRCHM_BugEmergencyConsole",   key = "BugEmergencyConsole",   def = 0 },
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

    -- Manual certificate snapshot trigger (write resets back to 0 cleanly).
    if _G.EEex_Options_Private_Storage then
        local CertStorage = {}
        CertStorage.__index = CertStorage
        setmetatable(CertStorage, _G.EEex_Options_Private_Storage)
        function CertStorage:read() return 0 end
        function CertStorage:write(_, val)
            if _asFlag(val, 0) == 1 then
                -- Reset both stored and working value immediately so closing Options never re-exports.
                local opt = type(_G.EEex_Options_Get) == "function" and _G.EEex_Options_Get("CBRCHM_ExportCertificate") or nil
                if opt then
                    if opt._set then opt:_set(0, true) end
                    if opt._setWorkingValue then opt:_setWorkingValue(0) end
                end
                if CBRCHM._isSaveActive() and type(_G.CBRCRT) == "table" and type(_G.CBRCRT.EmitCurrent) == "function" then
                    pcall(_G.CBRCRT.EmitCurrent)
                end
            end
        end
        CertStorage.new = function(o) o = o or {} setmetatable(o, CertStorage) return o end
        _G.EEex_Options_Register("CBRCHM_ExportCertificate", _G.EEex_Options_Option.new({
            ["default"]  = 0,
            ["type"]     = _G.EEex_Options_ToggleType.new(),
            ["accessor"] = _G.EEex_Options_ClampedAccessor.new({ ["min"] = 0, ["max"] = 1 }),
            ["storage"]  = CertStorage.new(),
        }))
    end

    _G.EEex_Options_AddTab("CBRCHM_Tab", function()
        return {
            {
                _entry("CBRCHM_Enabled", "Enabled"),
                _entry("CBRCHM_BlockTraps", "BlockTraps"),
                _entry("CBRCHM_BlockWishMulti", "BlockWishMulti"),
                _entry("CBRCHM_BlockTimeStopChain", "BlockTimeStopChain"),
                _entry("CBRCHM_LockReformInCombat", "LockReformInCombat"),
                _entry("CBRCHM_SyncArenaLocks", "SyncArenaLocks"),
                _entry("CBRCHM_DungeonPursuit", "DungeonPursuit"),
                _entry("CBRCHM_BlockBalthazarBargain", "BlockBalthazarBargain"),
                _entry("CBRCHM_NoCombatQuickLoot", "NoCombatQuickLoot"),
                _entry("CBRCHM_OncePerSpellLearnXP", "OncePerSpellLearnXP"),
                _entry("CBRCHM_PhysicalResCap", "PhysicalResCap"),
                _entry("CBRCHM_StoreVigilance", "StoreVigilance"),
            },
            {
                _entry("CBRCHM_EmotionNoStack", "EmotionNoStack"),
                _entry("CBRCHM_LethalDragonMelee", "LethalDragonMelee"),
                _entry("CBRCHM_ChapterXpCaps", "ChapterXpCaps"),
                _entry("CBRCHM_BridgeSequencers", "BridgeSequencers"),
                _entry("CBRCHM_StrictPotions", "StrictPotions"),
                _entry("CBRCHM_BackTravelClosed", "BackTravelClosed"),
                _entry("CBRCHM_BaelothSpellbook", "BaelothSpellbook"),
                _entry("CBRCHM_BlockWands", "BlockWands"),
                _entry("CBRCHM_TimeStopNoHostile", "TimeStopNoHostile"),
                _entry("CBRCHM_BugEmergencyConsole", "BugEmergencyConsole"),
                _G.EEex_Options_DisplayEntry.new({
                    ["optionID"]    = "CBRCHM_ExportCertificate",
                    ["label"]       = "CBRCHM_ExportCertificate",
                    ["description"] = "CBRCHM_ExportCertificate_Desc",
                    ["widget"]      = _G.EEex_Options_ToggleWidget.new(),
                }),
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

function CBRCHM.CheckExternalDifficultyDrift()
    local p = CBRCHM._state.profile
    if not p or not CBRCHM._isSaveActive() then return end
    if type(_G.Infinity_GetOption) ~= "function" then return end
    local okD, dIdx = pcall(_G.Infinity_GetOption, 12, 8)
    local diffLevel = (okD and tonumber(dIdx) ~= nil) and (tonumber(dIdx) + 1) or nil
    local okHP, maxHp = pcall(_G.Infinity_GetOption, 55, 8)
    local okSM, story = pcall(_G.Infinity_GetOption, 65, 8)
    local okND, noDmg = pcall(_G.Infinity_GetOption, 64, 8)
    if diffLevel ~= nil then
        if (tonumber(p.ddEligible) or 0) == 1 and (diffLevel < 5 or (okND and tonumber(noDmg) ~= 0) or (okSM and tonumber(story) == 1)) then
            p.ddEligible = 0
            CBRCHM._syncSaveGlobals(true)
        end
        if p.tier == 1 and diffLevel < 5 then
            p.tier = 3
            CBRCHM._syncSaveGlobals(true)
        elseif p.tier == 2 and diffLevel < 3 then
            p.tier = 3
            CBRCHM._syncSaveGlobals(true)
        end
    end
    if p.tier ~= 3 and ((okHP and tonumber(maxHp) == 1) or (okSM and tonumber(story) == 1)) then
        p.tier = 3
        CBRCHM._syncSaveGlobals(true)
    end
end

function CBRCHM.RecordConsoleIntervention()
    local p = CBRCHM._state.profile
    if not p or not CBRCHM._isSaveActive() then return end
    if type(_G.CBRIRN) == "table" and type(_G.CBRIRN.UpdateCounters) == "function" then
        pcall(_G.CBRIRN.UpdateCounters, p, { consoleInterventions = 1 })
    else
        p.consoleInterventions = (tonumber(p.consoleInterventions) or 0) + 1
    end
    CBRCHM._syncSaveGlobals(true)
end

function CBRCHM.FlushPendingOptionBatch()
    local st = CBRCHM._state
    st.optionBatchScheduled = false
    local batch = st.pendingOptionBatch
    if type(batch) ~= "table" or #batch == 0 then return false end
    st.pendingOptionBatch = {}
    local p = st.profile
    if not p or p.tier == 3 then return false end
    return CBRCHM.PromptTaintConfirm(function()
        p.tier = 3
        for _, req in ipairs(batch) do
            if req.oid == 12 and req.val < 5 then p.ddEligible = 0 end
        end
        CBRCHM._syncSaveGlobals(true)
        local prev = CBRCHM._state.bypassOptionGuard
        CBRCHM._state.bypassOptionGuard = true
        for _, req in ipairs(batch) do
            pcall(_G._cbrchmOrigChangeOption, req.optId, req.val, req.panelId, (unpack or table.unpack)(req.extra))
        end
        CBRCHM._state.bypassOptionGuard = prev
    end)
end

function CBRCHM._InstallOptionGuard()
    if CBRCHM._state.optionGuardInstalled then return end
    if type(_G.Infinity_ChangeOption) ~= "function" then return end
    if not _G._cbrchmOrigChangeOption then
        _G._cbrchmOrigChangeOption = _G.Infinity_ChangeOption
    end
    _G.Infinity_ChangeOption = function(optId, val, panelId, ...)
        if not CBRCHM._state.bypassOptionGuard and tonumber(panelId) == 8 and CBRCHM._isSaveActive() then
            local p = CBRCHM._state.profile
            local oid = tonumber(optId)
            local v = tonumber(val)
            if p and (tonumber(p.ddEligible) or 0) == 1 and v ~= nil then
                if (oid == 64 and v ~= 0) or (oid == 12 and v < 5) or (oid == 65 and v == 1) then
                    p.ddEligible = 0
                    CBRCHM._syncSaveGlobals(true)
                end
            end
            if p and p.tier ~= 3 and v ~= nil then
                local downgrades = (oid == 12 and ((p.tier == 1 and v < 5) or (p.tier == 2 and v < 3)))
                    or (oid == 65 and v == 1)
                    or (oid == 55 and v == 1)
                if downgrades then
                    -- Collect all downgrades from the OPTIONS_GAMEPLAY Done batch so stock
                    -- Done finishes popping before presenting one consolidated modal.
                    local st = CBRCHM._state
                    st.pendingOptionBatch = st.pendingOptionBatch or {}
                    st.pendingOptionBatch[#st.pendingOptionBatch + 1] = {
                        optId = optId,
                        oid = oid,
                        val = v,
                        panelId = panelId,
                        extra = { ... },
                    }
                    st.optionBatchScheduled = true
                    return
                end
            end
        end
        return _G._cbrchmOrigChangeOption(optId, val, panelId, ...)
    end
    CBRCHM._state.optionGuardInstalled = true
end

local COMBAT_CHEAT_KEYS = {
    [121] = true, -- y
    [114] = true, -- r
    [116] = true, -- t
    [113] = true, -- q
    [107] = true, -- k
    [49] = true, [50] = true, [51] = true, [52] = true,
    [53] = true, [54] = true, [55] = true, -- 1..7
}

function CBRCHM.HandleKeyPressed(key)
    if key == 0x400000E0 then CBRCHM._state.ctrlLeftDown = true return false end
    if key == 0x400000E4 then CBRCHM._state.ctrlRightDown = true return false end
    if not (CBRCHM._state.ctrlLeftDown or CBRCHM._state.ctrlRightDown) then return false end
    if not CBRCHM._isSaveActive() then return false end
    local p = CBRCHM._state.profile
    if p and p.tier == 3 then return false end

    local consoleUnlocked = CBRCHM.GetOption("BugEmergencyConsole") == 1
    if COMBAT_CHEAT_KEYS[key] then
        CBRCHM._notify("cheat_muted", "Combat cheat hotkey muted in official run.")
        return true
    end
    if key == 32 then -- Ctrl+Space (cheatConsole)
        if not consoleUnlocked then
            CBRCHM._notify("console_locked", "Enable Bug Emergency / Console in Options -> Challenge Mode.")
            return true
        end
        return false
    end
    if key == 106 then -- Ctrl+J (teleport)
        if not consoleUnlocked then
            CBRCHM._notify("ctrlj_locked", "Enable Bug Emergency / Console in Options -> Challenge Mode to use Ctrl+J.")
            return true
        end
        CBRCHM.RecordConsoleIntervention()
        return false
    end
    return false
end

function CBRCHM.HandleKeyReleased(key)
    if key == 0x400000E0 then CBRCHM._state.ctrlLeftDown = false end
    if key == 0x400000E4 then CBRCHM._state.ctrlRightDown = false end
end

function CBRCHM._InstallKeyGuard()
    if CBRCHM._state.keyGuardInstalled then return end
    if type(_G.EEex_Key_AddPressedListener) == "function" then
        _G.EEex_Key_AddPressedListener(function(key)
            local ok, consume = pcall(CBRCHM.HandleKeyPressed, key)
            return ok and consume == true
        end, true)
    end
    if type(_G.EEex_Key_AddReleasedListener) == "function" then
        _G.EEex_Key_AddReleasedListener(function(key)
            pcall(CBRCHM.HandleKeyReleased, key)
        end)
    end
    CBRCHM._state.keyGuardInstalled = true
end

function CBRCHM._InstallConsoleHook()
    if CBRCHM._state.consoleHookInstalled then return end
    if type(_G.Infinity_LuaConsoleInput) ~= "function" then return end
    if not _G._cbrchmOrigConsoleInput then
        _G._cbrchmOrigConsoleInput = _G.Infinity_LuaConsoleInput
    end
    _G.Infinity_LuaConsoleInput = function(...)
        if CBRCHM._isSaveActive() then
            local p = CBRCHM._state.profile
            if p and p.tier ~= 3 and CBRCHM.GetOption("BugEmergencyConsole") == 1 then
                CBRCHM.RecordConsoleIntervention()
            end
        end
        return _G._cbrchmOrigConsoleInput(...)
    end
    CBRCHM._state.consoleHookInstalled = true
end

function CBRCHM._HookStartMenu()
    if CBRCHM._state.startMenuHooked then return end
    if type(_G.EEex_Menu_Find) ~= "function" or type(_G.EEex_Menu_GetItemFunction) ~= "function"
        or type(_G.EEex_Menu_SetItemFunction) ~= "function" then
        return
    end
    local startMenu = _G.EEex_Menu_Find("START")
    if startMenu and startMenu.reference_onOpen then
        local origOpen = _G.EEex_Menu_GetItemFunction(startMenu.reference_onOpen)
        _G.EEex_Menu_SetItemFunction(startMenu.reference_onOpen, function(...)
            local res
            if type(origOpen) == "function" then res = origOpen(...) end
            if type(_G.CBRCRT) == "table" and type(_G.CBRCRT.FlushPendingModal) == "function" then
                pcall(_G.CBRCRT.FlushPendingModal)
            end
            return res
        end)
        CBRCHM._state.startMenuHooked = true
    end
end

function CBRCHM.OnGameDestroyed()
    -- Reset session-local m_id / combat trackers on save load or quit to menu.
    local cfg = CBRCHM._state.config
    local optReg = CBRCHM._state.optionsRegistered
    local hooked = CBRCHM._state.hooksInstalled
    local optGuard = CBRCHM._state.optionGuardInstalled
    local keyGuard = CBRCHM._state.keyGuardInstalled
    local conHook = CBRCHM._state.consoleHookInstalled
    local marReg = CBRCHM._state.marshalRegistered
    local startHooked = CBRCHM._state.startMenuHooked
    local sawChars = CBRCHM._state.sawCharactersApi
    local prevProfile = CBRCHM._state and CBRCHM._state.profile or nil
    if type(_G.CBRIRN) == "table" and type(_G.CBRIRN.ResetSession) == "function" then
        pcall(_G.CBRIRN.ResetSession, prevProfile)
    end
    CBRCHM._state = _makeState()
    CBRCHM._state.config = cfg
    CBRCHM._state.optionsRegistered = optReg
    CBRCHM._state.hooksInstalled = hooked
    CBRCHM._state.optionGuardInstalled = optGuard
    CBRCHM._state.keyGuardInstalled = keyGuard
    CBRCHM._state.consoleHookInstalled = conHook
    CBRCHM._state.marshalRegistered = marReg
    CBRCHM._state.startMenuHooked = startHooked
    CBRCHM._state.sawCharactersApi = sawChars
    if type(_G.CBRRUN) == "table" and type(_G.CBRRUN.OnGameDestroyed) == "function" then
        pcall(_G.CBRRUN.OnGameDestroyed)
    end
    if type(_G.CBMEWP) == "table" and type(_G.CBMEWP.ResetCache) == "function" then
        pcall(_G.CBMEWP.ResetCache)
    end
    CBRCHM.SeedOptions()
    CBRCHM._HookReformButton()
end

function CBRCHM.Start()
    CBRCHM._loadConfig()
    CBRCHM._populateUiStrings()
    CBRCHM.SeedOptions()
    CBRCHM._HookReformButton()
    CBRCHM._HookStartMenu()
    CBRCHM._RegisterMarshalHandler()
    CBRCHM._InstallOptionGuard()
    CBRCHM._InstallKeyGuard()
    CBRCHM._InstallConsoleHook()
    if not CBRCHM.IsIronmanSubsystemAvailable() then
        CBRCHM.ironmanRefused = CBRCHM.ironmanRefused or "CBRIRN backup subsystem unavailable"
        if not CBRCHM._ironmanRefusalLogged then
            CBRCHM._ironmanRefusalLogged = true
            pcall(print, "[CBR Challenge Mode] Ironman refused: " .. tostring(CBRCHM.ironmanRefused))
        end
    end
    if type(_G.CBRIRN) == "table" and type(_G.CBRIRN.InstallMenuGuards) == "function" then
        pcall(_G.CBRIRN.InstallMenuGuards)
    end
    if type(_G.CBRRUN) == "table" and type(_G.CBRRUN.InstallMenuHooks) == "function" then
        pcall(_G.CBRRUN.InstallMenuHooks)
    end
    CBRCHM._syncSaveGlobals(true)
    CBRCHM._syncArena()
    CBRCHM._syncCompanionModules()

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
    local function onMenuLoad()
        CBRCHM._populateUiStrings()
        CBRCHM._state.uiHooked = false
        CBRCHM._state.confirmMenuLoaded = false
        CBRCHM._state.startMenuHooked = false
        CBRCHM._HookReformButton()
        CBRCHM._HookStartMenu()
        if not CBRCHM.IsIronmanSubsystemAvailable() then
        CBRCHM.ironmanRefused = CBRCHM.ironmanRefused or "CBRIRN backup subsystem unavailable"
        if not CBRCHM._ironmanRefusalLogged then
            CBRCHM._ironmanRefusalLogged = true
            pcall(print, "[CBR Challenge Mode] Ironman refused: " .. tostring(CBRCHM.ironmanRefused))
        end
    end
    if type(_G.CBRIRN) == "table" and type(_G.CBRIRN.InstallMenuGuards) == "function" then
            pcall(_G.CBRIRN.InstallMenuGuards)
        end
        if type(_G.CBRRUN) == "table" and type(_G.CBRRUN.ResetHooks) == "function" then
            pcall(_G.CBRRUN.ResetHooks)
            pcall(_G.CBRRUN.InstallMenuHooks)
        end
        if type(_G.CBRCRT) == "table" and type(_G.CBRCRT._state) == "table" then
            _G.CBRCRT._state.menuLoaded = false
        end
    end
    if type(_G.EEex_Menu_AddAfterMainFileLoadedListener) == "function" then
        _G.EEex_Menu_AddAfterMainFileLoadedListener(onMenuLoad)
    end
    if type(_G.EEex_Menu_AddAfterMainFileReloadedListener) == "function" then
        _G.EEex_Menu_AddAfterMainFileReloadedListener(onMenuLoad)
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
