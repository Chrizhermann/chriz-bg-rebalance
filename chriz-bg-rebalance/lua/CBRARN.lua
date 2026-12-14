-- Chriz Easy BG: Challenge Mode Rule #24 runtime (Component 372).
-- Standalone EEex module (no BGSE required); coordinates live with Component 370
-- (CBRCHM) when installed, and takes sole ownership over BGSE's arena.lua via
-- _G._cebgArenaLockOwner to avoid duplicate 0x100/0x200 writes.
-- Pure Lua 5.2 + LuaJIT compatible core so offline lupa tests share the exact file.

CBRARN = CBRARN or {}
CBRARN.core = true

CBRARN.DEACTIVATED_BIT = 0x100       -- Bit 8: region deactivated
CBRARN.NPC_IMPASSABLE_BIT = 0x200    -- Bit 9: NPCs cannot pass
CBRARN.DEAD_STATE_MASK = 0xFC0       -- STATE_DEAD..STATE_STONE_DEATH mask
CBRARN.TRIGGER_INFO = 1
CBRARN.TRIGGER_TRAVEL = 2
CBRARN.HOSTILE_MIN_EA = 200
CBRARN.CHARMED_PC_EA = 254

CBRARN.ROUND_TICKS = 90              -- 1 round = 6.0 s = 90 game ticks
CBRARN.ANNOUNCE_COOLDOWN_TICKS = 225 -- 15.0 s anti-spam cooldown for lock messages
CBRARN.BLOCK_MSG_COOLDOWN_TICKS = 45 -- 3.0 s cooldown for blocked open-exit clicks
CBRARN.PROJ_MAX_TICKS = 36           -- 2.4 s ceiling for travelling hostile projectiles
CBRARN.PROJ_AREA_MAX_TICKS = 24      -- 1.6 s ceiling for newly launched AoE/cloud projectiles

local ACTION_ATTACK = { [3] = true, [94] = true, [98] = true, [105] = true, [134] = true }
local ACTION_SPELL = { [31] = true, [95] = true, [113] = true, [114] = true, [160] = true, [181] = true, [191] = true, [192] = true, [318] = true, [319] = true, [337] = true, [476] = true, [477] = true, [478] = true, [479] = true }
local ACTION_USE_ITEM = { [34] = true, [97] = true }
local ACTION_LEAVE_AREA = { [91] = true, [93] = true } -- 91 LeaveArea (worldmap edge), 93 LeaveAreaName (travel trigger)
local PLAYER_EAS = { [2] = true, [3] = true, [5] = true } -- PC, FAMILIAR, CONTROLLED

local function _norm(s)
    if type(s) ~= "string" then return "" end
    return (s:gsub("%z.*", ""):match("^%s*(.-)%s*$")):upper()
end

local function _readText(field)
    if field == nil then return "" end
    if type(field) == "string" then return _norm(field) end
    local ok, raw = pcall(function() return field:get() end)
    if not ok or type(raw) ~= "string" then
        ok, raw = pcall(function() return field.m_pchData:get() end)
    end
    return (ok and type(raw) == "string") and _norm(raw) or ""
end

local function _hasBit(flags, bit)
    if type(flags) ~= "number" then return false end
    return math.floor(flags / bit) % 2 == 1
end

local function _setBit(flags, bit)
    return _hasBit(flags, bit) and flags or (flags + bit)
end

local function _clearBit(flags, bit)
    return _hasBit(flags, bit) and (flags - bit) or flags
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
        hooksInstalled = false,
        optionsRegistered = false,
        tables = nil,
        locksEnabled = true,
        pursuitEnabled = true,
        hasExternalConfig = false,
        lastTickChecked = nil,
        lastAreaPtr = nil,
        lastAreaKey = nil,
        lastAreaMode = "open",
        cachedTriggersAreaPtr = nil,
        cachedTriggersBackCnt = nil,
        cachedTriggersSortCnt = nil,
        cachedTriggers = nil,
        dungeonLockUntil = nil,
        openBindUntil = nil,
        trackedProjectiles = {}, -- list of { id = num, areaKey = str, expiresAt = num }
        origNpcBlock = {},       -- [areaPtr][tag] = bool (original bit 0x200 before we changed it)
        lastMsgTick = {},        -- [key] = worldTick
        lastError = nil,
        counts = { locked = 0, unlocked = 0, openBlocked = 0, projSeen = 0, pursuitPatched = 0, pursuitRestored = 0 },
    }
end

CBRARN._state = CBRARN._state or _makeState()

function CBRARN._getTables()
    if CBRARN._state.tables then return CBRARN._state.tables end
    if type(_G.CBRARD) ~= "table" and type(_G.Infinity_DoFile) == "function" then
        pcall(_G.Infinity_DoFile, "CBRARD")
    end
    if type(_G.CBRARD) == "table" and type(_G.CBRARD.BuildTables) == "function" then
        local bgeeOnly = (_G.CBRARD.BGEE_ONLY == true)
        CBRARN._state.tables = _G.CBRARD.BuildTables(bgeeOnly)
    else
        CBRARN._state.tables = { boss = {}, dungeons = {}, pursuit = {}, hubs = {}, neverTouch = {} }
    end
    return CBRARN._state.tables
end

function CBRARN._getWorldTick()
    if type(CBRARN._tickOverride) == "number" then
        return CBRARN._tickOverride
    end
    local ok, ticks = pcall(function()
        return EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_worldTime.m_gameTime
    end)
    if ok and type(ticks) == "number" then return ticks end
    return 0
end

function CBRARN._notify(key, text, cooldownTicks)
    local now = CBRARN._getWorldTick()
    local cd = cooldownTicks or CBRARN.ANNOUNCE_COOLDOWN_TICKS
    local prev = CBRARN._state.lastMsgTick[key]
    if prev and (now - prev) >= 0 and (now - prev) < cd then
        return false
    end
    CBRARN._state.lastMsgTick[key] = now
    if type(_G.Infinity_DisplayString) == "function" then
        pcall(_G.Infinity_DisplayString, "[Challenge Mode] " .. text)
    end
    return true
end

function CBRARN._readStandaloneFlag(key, default)
    local raw = default
    if type(_G.Infinity_GetINIValue) == "function" then
        local ok, v = pcall(_G.Infinity_GetINIValue, "Challenge Mode", key, default)
        if ok and v ~= nil and v ~= "" then raw = v end
    end
    return _asFlag(raw, default) == 1
end

function CBRARN._resolveConfig()
    local st = CBRARN._state
    if st.hasExternalConfig then
        return st.locksEnabled, st.pursuitEnabled
    end
    local chm = _G.CBRCHM
    if type(chm) == "table" and type(chm.IsRuleActive) == "function" then
        local locks = chm.IsRuleActive("SyncArenaLocks")
        local pursuit = chm.IsRuleActive("DungeonPursuit")
        st.locksEnabled = (locks == true)
        st.pursuitEnabled = (pursuit == true)
        return st.locksEnabled, st.pursuitEnabled
    end
    local masterOn = CBRARN._readStandaloneFlag("Enabled", 1)
    if not masterOn then
        st.locksEnabled = false
        st.pursuitEnabled = false
        return false, false
    end
    st.locksEnabled = CBRARN._readStandaloneFlag("SyncArenaLocks", 1)
    st.pursuitEnabled = CBRARN._readStandaloneFlag("DungeonPursuit", 1)
    return st.locksEnabled, st.pursuitEnabled
end

function CBRARN._syncOwnership(locksEnabled)
    if locksEnabled then
        _G._cebgArenaLockOwner = "CBRARN"
        local bgse = _G._bgseArenaApi
        if type(bgse) == "table" and type(bgse.setEnabled) == "function" then
            pcall(function() bgse:setEnabled(false) end)
        end
    else
        if _G._cebgArenaLockOwner == "CBRARN" then
            _G._cebgArenaLockOwner = nil
        end
    end
end

function CBRARN.SetConfig(locksEnabled, pursuitEnabled)
    local st = CBRARN._state
    st.hasExternalConfig = true
    st.locksEnabled = (locksEnabled == true)
    if pursuitEnabled ~= nil then
        st.pursuitEnabled = (pursuitEnabled == true)
    end
    CBRARN._syncOwnership(st.locksEnabled)
    CBRARN.Step(true)
end

local function _ptr(ud)
    if ud == nil then return nil end
    if type(_G.EEex_UDToPtr) == "function" then
        local ok, p = pcall(_G.EEex_UDToPtr, ud)
        if ok and type(p) == "number" and p ~= 0 then return p end
    end
    return nil
end

local function _flagsAddr(trig)
    if not trig then return nil end
    local entry = trig.m_newEntryPoint
    if not entry then return nil end
    local base = _ptr(entry)
    if base then return base + 0x20 end
    return nil
end

local function _readDestArea(trig)
    if not trig then return "" end
    -- Direct field fallback for tests / bindings
    if trig._destArea ~= nil then return _readText(trig._destArea) end
    if trig.m_destinationArea ~= nil then
        local txt = _readText(trig.m_destinationArea)
        if txt ~= "" then return txt end
    end
    -- Native ARE region layout: dest_area CResRef (8 bytes) sits at m_newEntryPoint - 0x08
    local entry = trig.m_newEntryPoint
    local base = entry and _ptr(entry)
    if base and type(_G.EEex_ReadLString) == "function" then
        local ok, raw = pcall(_G.EEex_ReadLString, base - 0x08, 8)
        if ok and type(raw) == "string" then
            return _norm(raw)
        end
    end
    return ""
end

local function _readU32(addr)
    if type(addr) ~= "number" then return nil end
    local fn = _G.EEex_ReadU32 or _G.EEex_Read32
    if type(fn) ~= "function" then return nil end
    local ok, val = pcall(fn, addr)
    if ok and type(val) == "number" then
        if val < 0 then val = val + 4294967296 end
        return val
    end
    return nil
end

local function _writeU32(addr, val)
    if type(addr) ~= "number" then return false end
    local fn = _G.EEex_Write32 or _G.EEex_WriteU32
    if type(fn) ~= "function" then return false end
    local ok = pcall(fn, addr, val)
    return ok == true
end

local function _getAreaVar(area, name)
    if type(_G.EEex_Area_GetVariableInt) ~= "function" then return 0 end
    local ok, val = pcall(_G.EEex_Area_GetVariableInt, area, name)
    return (ok and type(val) == "number") and val or 0
end

local function _setAreaVar(area, name, val)
    if type(_G.EEex_Area_SetVariableInt) ~= "function" then return false end
    local ok = pcall(_G.EEex_Area_SetVariableInt, area, name, val)
    return ok == true
end

local function _iterateList(list, fn)
    if not list then return end
    if type(_G.EEex_Utility_IterateCPtrList) == "function" then
        pcall(_G.EEex_Utility_IterateCPtrList, list, fn)
        return
    end
    if type(list) == "table" then
        for _, v in ipairs(list) do fn(v) end
    end
end

local function _listCount(list)
    if not list then return -1 end
    local ok, n = pcall(function() return list.m_nCount end)
    if ok and type(n) == "number" then return n end
    if type(list) == "table" then return #list end
    return -1
end

local function _triggerTag(name, trig, ordinal)
    local clean = _norm(name):gsub("[^%w]", "")
    if #clean > 10 then clean = clean:sub(1, 10) end
    local box = trig.m_rBounding
    local lx = box and math.floor(box.left or 0) or 0
    local ty = box and math.floor(box.top or 0) or 0
    return string.format("CBR_LK_%s_%d_%d_%d", clean, lx, ty, ordinal or 0)
end

local function _spriteId(sprite)
    if not sprite then return nil end
    local ok, id = pcall(function() return sprite.m_id end)
    return ok and id or nil
end

local function _spriteEA(sprite)
    if not sprite then return nil end
    if type(_G.EEex_Sprite_GetEA) == "function" then
        local ok, ea = pcall(_G.EEex_Sprite_GetEA, sprite)
        if ok and type(ea) == "number" then return ea end
    end
    local okLive, ea = pcall(function() return sprite.m_liveTypeAI.m_EnemyAlly end)
    if okLive and type(ea) == "number" then return ea end
    local okBase, bea = pcall(function() return sprite.m_typeAI.m_EnemyAlly end)
    if okBase and type(bea) == "number" then return bea end
    return nil
end

local function _isSpriteAlive(sprite)
    if not sprite then return false end
    local okAct, act = pcall(function() return sprite.m_active end)
    if okAct and act == 0 then return false end
    local state = nil
    if type(_G.EEex_Sprite_GetState) == "function" then
        local okS, s = pcall(_G.EEex_Sprite_GetState, sprite)
        if okS and type(s) == "number" then state = s end
    end
    local okBS, bs = pcall(function() return sprite.m_baseStats end)
    if not okBS or not bs then return false end
    if type(state) ~= "number" then
        local okG, gs = pcall(function() return bs.m_generalState end)
        if okG and type(gs) == "number" then state = gs end
    end
    if type(state) ~= "number" then return false end
    if type(_G.EEex_BAnd) == "function" then
        if _G.EEex_BAnd(state, CBRARN.DEAD_STATE_MASK) ~= 0 then return false end
    elseif math.floor(state / 64) % 64 ~= 0 then
        return false
    end
    local okHP, hp = pcall(function() return bs.m_hitPoints end)
    if not okHP or type(hp) ~= "number" or hp <= 0 then return false end
    return true
end

local function _isHostileSprite(sprite)
    if not _isSpriteAlive(sprite) then return false end
    local ea = _spriteEA(sprite)
    return type(ea) == "number" and ea >= CBRARN.HOSTILE_MIN_EA and ea ~= CBRARN.CHARMED_PC_EA
end

local function _isPartyControlled(sprite)
    local id = _spriteId(sprite)
    if not id then return false end
    if type(_G.EEex_Sprite_GetInPortrait) == "function" then
        for i = 0, 5 do
            local ok, p = pcall(_G.EEex_Sprite_GetInPortrait, i)
            if ok and p and _spriteId(p) == id then return true end
        end
    end
    local ea = _spriteEA(sprite)
    return ea ~= nil and PLAYER_EAS[ea] == true
end

local function _visibleArea()
    local area = nil
    if type(_G.EEex_Area_GetVisible) == "function" then
        local ok, a = pcall(_G.EEex_Area_GetVisible)
        if ok and a then area = a end
    end
    if not area and type(_G.EEex_Sprite_GetInPortrait) == "function" then
        local ok, p0 = pcall(_G.EEex_Sprite_GetInPortrait, 0)
        if ok and p0 then
            local okA, a = pcall(function() return p0.m_pArea end)
            if okA and a then area = a end
        end
    end
    if not area then return nil, "" end
    local key = _readText(area.m_resref)
    return area, key
end

local function _partyInArea(area, areaKey)
    local out = {}
    if type(_G.EEex_Sprite_GetInPortrait) ~= "function" then return out end
    local areaPtr = _ptr(area)
    for i = 0, 5 do
        local ok, p = pcall(_G.EEex_Sprite_GetInPortrait, i)
        if ok and p and _isSpriteAlive(p) then
            local okA, pArea = pcall(function() return p.m_pArea end)
            if okA and pArea then
                local same = false
                if areaPtr and _ptr(pArea) == areaPtr then
                    same = true
                elseif areaKey ~= "" and _readText(pArea.m_resref) == areaKey then
                    same = true
                end
                if same then out[#out + 1] = p end
            end
        end
    end
    return out
end

local function _evalTrigger(sprite, expr)
    if type(_G.EEex_Trigger_EvalConditionalStringAsAIBase) ~= "function" then return false end
    local ok, res = pcall(_G.EEex_Trigger_EvalConditionalStringAsAIBase, expr, sprite)
    return ok and res == true
end

local function _areaInCombat(area, party)
    -- Fast engine check: CGameArea.m_combatCounter or CInfGame.m_nCombatCounter
    local okAC, ac = pcall(function() return area.m_combatCounter end)
    if okAC and type(ac) == "number" and ac > 0 then return true end
    local okGC, gc = pcall(function()
        return EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nCombatCounter
    end)
    if okGC and type(gc) == "number" and gc > 0 then return true end
    if #party == 0 then return false end
    if _evalTrigger(party[1], "CombatCounterGT(0)") then return true end
    return false
end

local function _partySeesHostile(party)
    for i = 1, #party do
        if _evalTrigger(party[i], "See([EVILCUTOFF])") then
            return true
        end
    end
    return false
end

local function _countLivingHostiles(area)
    local getObj = _G.EEex_GameObject_Get
    if type(getObj) ~= "function" then return 0 end
    local isSprite = _G.EEex_GameObject_IsSprite
    local castObj = _G.EEex_GameObject_CastUserType
    local types = _G.CGameObjectType
    local spriteType = type(types) == "table" and types.SPRITE or 0x31
    local seen = {}
    local count = 0
    local lists = { area.m_lVertSort, area.m_lVertSortBack, area.m_lVertSortUnder }
    for _, list in ipairs(lists) do
        _iterateList(list, function(id)
            if type(id) == "number" and not seen[id] then
                seen[id] = true
                local okG, obj = pcall(getObj, id)
                if okG and obj then
                    local okSp = false
                    if type(isSprite) == "function" then
                        local ok, r = pcall(isSprite, obj, false)
                        okSp = (ok and r == true)
                    else
                        okSp = (obj.m_objectType == spriteType)
                    end
                    if okSp then
                        local sp = type(castObj) == "function" and castObj(obj) or obj
                        if _isHostileSprite(sp) then count = count + 1 end
                    end
                end
            end
        end)
    end
    return count
end

local function _collectAreaTriggers(area)
    local st = CBRARN._state
    local areaPtr = _ptr(area) or area
    local backCnt = _listCount(area.m_lVertSortBack)
    local sortCnt = _listCount(area.m_lVertSort)
    if st.cachedTriggersAreaPtr == areaPtr
        and st.cachedTriggersBackCnt == backCnt
        and st.cachedTriggersSortCnt == sortCnt
        and st.cachedTriggers ~= nil then
        return st.cachedTriggers
    end

    local out = {}
    local seen = {}
    local getObj = _G.EEex_GameObject_Get
    local castObj = _G.EEex_GameObject_CastUserType
    local types = _G.CGameObjectType
    local trigType = type(types) == "table" and types.TRIGGER or 0x41
    local lists = { area.m_lVertSortBack, area.m_lVertSort }
    for _, list in ipairs(lists) do
        _iterateList(list, function(id)
            if type(id) == "number" and not seen[id] and type(getObj) == "function" then
                seen[id] = true
                local okG, obj = pcall(getObj, id)
                if okG and obj and obj.m_objectType == trigType then
                    local trig = type(castObj) == "function" and castObj(obj) or obj
                    if trig then
                        local ttype = trig.m_triggerType
                        if ttype == CBRARN.TRIGGER_TRAVEL or ttype == CBRARN.TRIGGER_INFO then
                            local name = _readText(trig.m_scriptName)
                            if name ~= "" then
                                out[#out + 1] = {
                                    name = name,
                                    ttype = ttype,
                                    trig = trig,
                                    dest = (ttype == CBRARN.TRIGGER_TRAVEL) and _readDestArea(trig) or "",
                                }
                            end
                        end
                    end
                end
            end
        end)
    end

    local ordinals = {}
    for _, item in ipairs(out) do
        ordinals[item.name] = (ordinals[item.name] or 0) + 1
        item.tag = _triggerTag(item.name, item.trig, ordinals[item.name])
    end

    st.cachedTriggersAreaPtr = areaPtr
    st.cachedTriggersBackCnt = backCnt
    st.cachedTriggersSortCnt = sortCnt
    st.cachedTriggers = out
    return out
end

local function _selectLockTargets(areaKey, allTriggers, tables)
    if tables.neverTouch[areaKey] then return "excluded", {} end

    local bossSpec = tables.boss[areaKey]
    if bossSpec then
        local out = {}
        for _, item in ipairs(allTriggers) do
            if (item.ttype == CBRARN.TRIGGER_TRAVEL and bossSpec.type2[item.name])
                or (item.ttype == CBRARN.TRIGGER_INFO and bossSpec.type1[item.name]) then
                out[#out + 1] = item
            end
        end
        return "boss", out
    end

    local dgnSpec = tables.dungeons[areaKey]
    if dgnSpec then
        local out = {}
        for _, item in ipairs(allTriggers) do
            if (item.ttype == CBRARN.TRIGGER_TRAVEL and dgnSpec.allType2)
                or (item.ttype == CBRARN.TRIGGER_INFO and dgnSpec.type1[item.name]) then
                out[#out + 1] = item
            end
        end
        return "dungeon", out
    end

    return "open", {}
end

local function _lockTrigger(area, item)
    local addr = _flagsAddr(item.trig)
    local flags = _readU32(addr)
    if flags == nil then return false end
    local state = _getAreaVar(area, item.tag)
    if state == 2 then return false end
    if state == 0 then
        if _hasBit(flags, CBRARN.DEACTIVATED_BIT) then
            _setAreaVar(area, item.tag, 2)
            return false
        end
        _setAreaVar(area, item.tag, 1)
    end
    local changed = not _hasBit(flags, CBRARN.DEACTIVATED_BIT)
    if changed then
        if not _writeU32(addr, _setBit(flags, CBRARN.DEACTIVATED_BIT)) then return false end
    end
    pcall(function() item.trig:SetDrawPoly(0) end)
    return changed
end

local function _unlockTrigger(area, item)
    local state = _getAreaVar(area, item.tag)
    if state ~= 1 then return false end
    local addr = _flagsAddr(item.trig)
    local flags = _readU32(addr)
    if flags == nil then return false end
    local changed = _hasBit(flags, CBRARN.DEACTIVATED_BIT)
    if changed then
        if not _writeU32(addr, _clearBit(flags, CBRARN.DEACTIVATED_BIT)) then return false end
    end
    _setAreaVar(area, item.tag, 0)
    pcall(function() item.trig:SetDrawPoly(1) end)
    return changed
end

local function _syncPursuitFlags(area, areaKey, areaMode, allTriggers, tables, locksEnabled, pursuitEnabled)
    if tables.neverTouch[areaKey] then return end
    local st = CBRARN._state
    local areaPtr = _ptr(area) or area
    st.origNpcBlock[areaPtr] = st.origNpcBlock[areaPtr] or {}
    local saved = st.origNpcBlock[areaPtr]
    local pursuitMap = tables.pursuit[areaKey]

    for _, item in ipairs(allTriggers) do
        if item.ttype == CBRARN.TRIGGER_TRAVEL then
            local addr = _flagsAddr(item.trig)
            local flags = _readU32(addr)
            if flags ~= nil then
                local wantBlocked = nil
                if locksEnabled then
                    if areaMode == "boss" or (item.dest ~= "" and tables.hubs[item.dest]) then
                        -- Boss exits and exits into peaceful city/camp hubs must stay NPC-impassable.
                        wantBlocked = true
                    elseif pursuitEnabled and pursuitMap and pursuitMap[item.name] then
                        -- Curated safe dungeon-to-dungeon transition: allow native NPC pursuit.
                        wantBlocked = false
                    end
                end

                if wantBlocked ~= nil then
                    if saved[item.tag] == nil then
                        saved[item.tag] = _hasBit(flags, CBRARN.NPC_IMPASSABLE_BIT)
                    end
                    local currentlyBlocked = _hasBit(flags, CBRARN.NPC_IMPASSABLE_BIT)
                    if wantBlocked and not currentlyBlocked then
                        if _writeU32(addr, _setBit(flags, CBRARN.NPC_IMPASSABLE_BIT)) then
                            st.counts.pursuitPatched = st.counts.pursuitPatched + 1
                        end
                    elseif (not wantBlocked) and currentlyBlocked then
                        if _writeU32(addr, _clearBit(flags, CBRARN.NPC_IMPASSABLE_BIT)) then
                            st.counts.pursuitPatched = st.counts.pursuitPatched + 1
                        end
                    end
                elseif saved[item.tag] ~= nil then
                    -- Restore exact original 0x200 bit when disabled or pursuit toggled off.
                    local origBlocked = saved[item.tag]
                    local currentlyBlocked = _hasBit(flags, CBRARN.NPC_IMPASSABLE_BIT)
                    if origBlocked ~= currentlyBlocked then
                        local nextFlags = origBlocked
                            and _setBit(flags, CBRARN.NPC_IMPASSABLE_BIT)
                            or _clearBit(flags, CBRARN.NPC_IMPASSABLE_BIT)
                        if _writeU32(addr, nextFlags) then
                            st.counts.pursuitRestored = st.counts.pursuitRestored + 1
                        end
                    end
                    saved[item.tag] = nil
                end
            end
        end
    end
end

local function _collectLiveAreaPtrs(area)
    local getObj = _G.EEex_GameObject_Get
    if not area or type(getObj) ~= "function" then return nil end
    local live = {}
    local foundList = false
    for _, field in ipairs({ "m_lVertSortFlight", "m_lVertSort", "m_lVertSortBack", "m_lVertSortUnder" }) do
        local okL, list = pcall(function() return area[field] end)
        if okL and list ~= nil then
            foundList = true
            _iterateList(list, function(id)
                if type(id) == "number" then
                    local okG, obj = pcall(getObj, id)
                    if okG and obj then
                        local p = _ptr(obj)
                        if p then live[p] = true end
                    end
                end
            end)
        end
    end
    return foundList and live or nil
end

local function _pruneProjectiles(area, areaKey, now)
    local st = CBRARN._state
    if #st.trackedProjectiles == 0 then return 0 end
    local getObj = _G.EEex_GameObject_Get
    local needPtrs = false
    for _, entry in ipairs(st.trackedProjectiles) do
        if not (entry.id and entry.id > 0) and entry.ptr then needPtrs = true break end
    end
    local livePtrs = needPtrs and _collectLiveAreaPtrs(area) or nil
    local kept = {}
    for _, entry in ipairs(st.trackedProjectiles) do
        local alive = (entry.areaKey == areaKey) and (now < entry.expiresAt)
        if alive and entry.id and entry.id > 0 and type(getObj) == "function" then
            local ok, obj = pcall(getObj, entry.id)
            if ok and obj == nil then
                alive = false
            end
        elseif alive and entry.ptr and livePtrs then
            if livePtrs[entry.ptr] then
                entry.seenInArea = true
            elseif entry.seenInArea then
                -- Projectile was flying in area and is now gone -> impacted cleanly!
                alive = false
            elseif now >= (entry.bornAt or now) + 3 then
                -- Never became an airborne area object (instant hit / fizzled) -> drop quickly.
                alive = false
            end
        end
        if alive then
            kept[#kept + 1] = entry
        end
    end
    st.trackedProjectiles = kept
    return #kept
end

local function _isOffensivePlayerAction(sprite, action, inCombat)
    if not action then return false end
    local aid = tonumber(action.m_actionID)
    if not aid then return false end
    if ACTION_ATTACK[aid] then return true end
    if not (ACTION_SPELL[aid] or ACTION_USE_ITEM[aid]) then return false end

    -- Check explicit target object EA if targeted (real EEex CAIAction uses m_acteeID.m_Instance)
    local targetObj = nil
    local okT, t = pcall(function()
        local tid = nil
        if action.m_acteeID ~= nil and type(action.m_acteeID.m_Instance) == "number" and action.m_acteeID.m_Instance > 0 then
            tid = action.m_acteeID.m_Instance
        elseif type(action.m_targetID) == "number" and action.m_targetID > 0 then
            tid = action.m_targetID
        end
        if tid and type(_G.EEex_GameObject_Get) == "function" then
            local raw = _G.EEex_GameObject_Get(tid)
            if raw and type(_G.EEex_GameObject_CastUserType) == "function" then
                return _G.EEex_GameObject_CastUserType(raw)
            end
            return raw
        end
        return action.m_targetObject
    end)
    if okT then targetObj = t end
    if targetObj then
        local selfId = _spriteId(sprite)
        local tId = _spriteId(targetObj)
        if selfId and tId and selfId == tId then
            return false -- self-buff / healing potion / invisibility does not bind open exits
        end
        local tea = _spriteEA(targetObj)
        if type(tea) == "number" then
            return tea >= CBRARN.HOSTILE_MIN_EA and tea ~= CBRARN.CHARMED_PC_EA
        end
    end

    -- Point-targeted spell/item (e.g. Fireball / Web / Wand of Fire): treat as offensive during combat
    if inCombat and (aid == 95 or aid == 114 or aid == 181 or aid == 192 or aid == 319 or aid == 97) then
        return true
    end
    return false
end

local function _cancelSpriteAction(sprite, action)
    if action ~= nil then
        pcall(function() action.m_actionID = 0 end)
    elseif sprite ~= nil then
        pcall(function()
            if sprite.m_curAction ~= nil then sprite.m_curAction.m_actionID = 0 end
        end)
    end
    local ok, did = pcall(function()
        if sprite.virtual_ClearActions ~= nil then
            sprite:virtual_ClearActions(false)
            return true
        end
        return false
    end)
    if not (ok and did) and type(_G.EEex_Action_QueueResponseStringOnAIBase) == "function" then
        pcall(_G.EEex_Action_QueueResponseStringOnAIBase, "ClearActions(Myself)", sprite)
    end
end

local function _openExitBlockedReason(area, areaKey, now)
    local st = CBRARN._state
    if st.openBindUntil and now < st.openBindUntil then
        return "bind", "Cannot flee for 1 round after attacking or casting offensively."
    end
    if _pruneProjectiles(area, areaKey, now) > 0 then
        return "proj", "Enemy projectile incoming — exit clears after impact."
    end
    return nil, nil
end

function CBRARN.OnProjectileDecoded(context)
    if type(context) ~= "table" then return end
    local locksEnabled = CBRARN._resolveConfig()
    if not locksEnabled then return end

    local src = context.originatingSprite
    if not src or not _isHostileSprite(src) then return end

    -- Only track actual combat launches, never passive visual/glow/hit effects.
    local ds = context.decodeSource
    local DS = _G.EEex_Projectile_DecodeSource
    if type(DS) == "table" and ds ~= nil then
        local allowed = (ds == DS.CGameSprite_Spell)
            or (ds == DS.CGameSprite_SpellPoint)
            or (ds == DS.CGameSprite_Swing)
            or (ds == DS.CGameSprite_UseItem)
            or (ds == DS.CGameSprite_UseItemPoint)
            or (ds == DS.CGameAIBase_ForceSpell)
            or (ds == DS.CGameAIBase_ForceSpellPoint)
            or (ds == DS.CGameAIBase_FireSpell)
            or (ds == DS.CGameAIBase_FireSpellPoint)
            or (ds == DS.CGameAIBase_FireItem)
            or (ds == DS.CGameAIBase_FireItemPoint)
            or (ds == DS.CGameEffect_FireSpell)
        if not allowed then return end
    end

    local proj = context.projectile
    if not proj then return end

    local ttl = CBRARN.PROJ_MAX_TICKS
    local PT = _G.EEex_Projectile_Type
    if type(PT) == "table" then
        if type(_G.EEex_Projectile_IsOfType) == "function" and PT.CProjectileBAM then
            local okB, isTrav = pcall(_G.EEex_Projectile_IsOfType, proj, PT.CProjectileBAM)
            if okB and not isTrav then return end
        end
        if type(_G.EEex_Projectile_GetType) == "function" then
            local okT, ptype = pcall(_G.EEex_Projectile_GetType, proj)
            if okT and type(ptype) == "number" then
                if ptype == PT.CProjectile
                    or ptype == PT.CProjectileInstant
                    or ptype == PT.CProjectileAmbiant
                    or ptype == PT.CProjectileSpellHit
                    or ptype == PT.CProjectileTravelDoor then
                    return
                end
                if ptype == PT.CProjectileArea then
                    ttl = CBRARN.PROJ_AREA_MAX_TICKS
                end
            end
        end
    end

    local area, areaKey = _visibleArea()
    if not area or areaKey == "" then return end
    local okSA, srcArea = pcall(function() return src.m_pArea end)
    if okSA and srcArea and _readText(srcArea.m_resref) ~= areaKey then return end

    local now = CBRARN._getWorldTick()
    local okId, pid = pcall(function() return proj.m_id end)
    local st = CBRARN._state
    st.counts.projSeen = st.counts.projSeen + 1
    st.trackedProjectiles[#st.trackedProjectiles + 1] = {
        id = (okId and type(pid) == "number") and pid or 0,
        ptr = _ptr(proj),
        bornAt = now,
        seenInArea = false,
        areaKey = areaKey,
        expiresAt = now + ttl,
    }
end

function CBRARN.OnActionStarted(sprite, action)
    if type(_G.Infinity_GetInCutsceneMode) == "function" and _G.Infinity_GetInCutsceneMode() then
        return
    end
    local locksEnabled = CBRARN._resolveConfig()
    if not locksEnabled then return end
    if not _isPartyControlled(sprite) or not action then return end

    local area, areaKey = _visibleArea()
    if not area or areaKey == "" then return end
    local now = CBRARN._getWorldTick()
    local tables = CBRARN._getTables()
    if tables.neverTouch[areaKey] then return end

    local st = CBRARN._state
    local aid = tonumber(action.m_actionID)
    if not aid then return end

    local party = _partyInArea(area, areaKey)
    local inCombat = _areaInCombat(area, party) or _partySeesHostile(party)

    -- 1. Offensive party action binds open exits (and refreshes core-dungeon 1-round lock).
    if _isOffensivePlayerAction(sprite, action, inCombat) then
        if tables.dungeons[areaKey] then
            st.dungeonLockUntil = now + CBRARN.ROUND_TICKS
            CBRARN.Step(true)
        elseif not tables.boss[areaKey] then
            st.openBindUntil = now + CBRARN.ROUND_TICKS
        end
        return
    end

    -- 2. Open-area LeaveArea (91) / LeaveAreaName (93) guard during attack-bind or hostile fire.
    if ACTION_LEAVE_AREA[aid] and not tables.boss[areaKey] and not tables.dungeons[areaKey] then
        local reason, msg = _openExitBlockedReason(area, areaKey, now)
        if reason then
            _cancelSpriteAction(sprite, action)
            st.counts.openBlocked = st.counts.openBlocked + 1
            CBRARN._notify("open_" .. reason, msg, CBRARN.BLOCK_MSG_COOLDOWN_TICKS)
        end
    end
end

function CBRARN.Step(force)
    local ok, err = pcall(function()
        local st = CBRARN._state
        local now = CBRARN._getWorldTick()
        local area, areaKey = _visibleArea()
        if not area or areaKey == "" then return end
        local areaPtr = _ptr(area) or area
        local areaChanged = (st.lastAreaPtr ~= areaPtr)
        if not force and not areaChanged and st.lastTickChecked == now then return end
        st.lastTickChecked = now

        local locksEnabled, pursuitEnabled = CBRARN._resolveConfig()
        CBRARN._syncOwnership(locksEnabled)

        if areaChanged then
            st.lastAreaPtr = areaPtr
            st.lastAreaKey = areaKey
            st.dungeonLockUntil = nil
            st.openBindUntil = nil
            st.trackedProjectiles = {}
        end

        local tables = CBRARN._getTables()
        local allTriggers = _collectAreaTriggers(area)
        local mode, targets = _selectLockTargets(areaKey, allTriggers, tables)
        st.lastAreaMode = mode

        -- Always keep native 0x200 pursuit flags aligned with active toggle & hub rules.
        _syncPursuitFlags(area, areaKey, mode, allTriggers, tables, locksEnabled, pursuitEnabled)

        -- If disabled (or excluded area): immediately release any locks we set in this area.
        if not locksEnabled or mode == "excluded" then
            for _, item in ipairs(allTriggers) do
                if _unlockTrigger(area, item) then
                    st.counts.unlocked = st.counts.unlocked + 1
                end
            end
            st.dungeonLockUntil = nil
            st.openBindUntil = nil
            return
        end

        local party = _partyInArea(area, areaKey)

        -- M1: Boss Arenas — hard locked from combat start until 0 living hostiles remain.
        if mode == "boss" then
            local anyLocked = false
            for _, item in ipairs(targets) do
                if _getAreaVar(area, item.tag) == 1 then anyLocked = true break end
            end
            local hostiles = _countLivingHostiles(area)
            if hostiles == 0 then
                if anyLocked then
                    for _, item in ipairs(targets) do
                        if _unlockTrigger(area, item) then
                            st.counts.unlocked = st.counts.unlocked + 1
                        end
                    end
                end
                return
            end
            local combat = _areaInCombat(area, party) or _partySeesHostile(party)
            if anyLocked or combat then
                local newlyLocked = 0
                for _, item in ipairs(targets) do
                    if _lockTrigger(area, item) then
                        newlyLocked = newlyLocked + 1
                        st.counts.locked = st.counts.locked + 1
                    end
                end
                if newlyLocked > 0 then
                    CBRARN._notify("boss_lock_" .. areaKey, "Exits are sealed while the boss battle rages!", CBRARN.ANNOUNCE_COOLDOWN_TICKS)
                end
            end
            return
        end

        -- M2: Core Dungeons — 1-round (90 ticks) lock from combat or enemy sight, refreshes while active.
        if mode == "dungeon" then
            local contact = _areaInCombat(area, party) or _partySeesHostile(party)
            if contact then
                st.dungeonLockUntil = now + CBRARN.ROUND_TICKS
            end
            local shouldLock = contact or (st.dungeonLockUntil ~= nil and now < st.dungeonLockUntil)
            if shouldLock then
                local newlyLocked = 0
                for _, item in ipairs(targets) do
                    if _lockTrigger(area, item) then
                        newlyLocked = newlyLocked + 1
                        st.counts.locked = st.counts.locked + 1
                    end
                end
                if newlyLocked > 0 then
                    CBRARN._notify("dgn_lock_" .. areaKey, "Dungeon exits sealed during active combat (opens after 1 round clear).", CBRARN.ANNOUNCE_COOLDOWN_TICKS)
                end
            else
                st.dungeonLockUntil = nil
                for _, item in ipairs(targets) do
                    if _unlockTrigger(area, item) then
                        st.counts.unlocked = st.counts.unlocked + 1
                    end
                end
            end
            return
        end

        -- M3: Open Areas — enforce 1-round offensive action bind & incoming hostile projectile gate
        -- on any party member currently walking into LeaveArea (91) or LeaveAreaName (93).
        local reason, msg = _openExitBlockedReason(area, areaKey, now)
        if reason then
            for i = 1, #party do
                local sp = party[i]
                local okA, curId = pcall(function() return sp.m_curAction and sp.m_curAction.m_actionID end)
                if okA and ACTION_LEAVE_AREA[curId] then
                    _cancelSpriteAction(sp, sp.m_curAction)
                    st.counts.openBlocked = st.counts.openBlocked + 1
                    CBRARN._notify("open_" .. reason, msg, CBRARN.BLOCK_MSG_COOLDOWN_TICKS)
                end
            end
        end
    end)
    if not ok then
        CBRARN._state.lastError = tostring(err)
    end
end

function CBRARN.OnTick()
    CBRARN.Step(false)
end

function CBRARN.OnGameDestroyed()
    -- Restore any active area locks & 0x200 overrides before session teardown, then clear session state.
    pcall(function()
        local area, areaKey = _visibleArea()
        if area and areaKey ~= "" then
            local tables = CBRARN._getTables()
            local allTriggers = _collectAreaTriggers(area)
            for _, item in ipairs(allTriggers) do
                _unlockTrigger(area, item)
            end
            _syncPursuitFlags(area, areaKey, "open", allTriggers, tables, false, false)
        end
    end)
    local prevHooks = CBRARN._state.hooksInstalled
    local prevOpts = CBRARN._state.optionsRegistered
    local prevExt = CBRARN._state.hasExternalConfig
    local prevLocks = CBRARN._state.locksEnabled
    local prevPursuit = CBRARN._state.pursuitEnabled
    CBRARN._state = _makeState()
    CBRARN._state.hooksInstalled = prevHooks
    CBRARN._state.optionsRegistered = prevOpts
    CBRARN._state.hasExternalConfig = prevExt
    CBRARN._state.locksEnabled = prevLocks
    CBRARN._state.pursuitEnabled = prevPursuit
    if _G._cebgArenaLockOwner == "CBRARN" then
        _G._cebgArenaLockOwner = nil
    end
end

-- Standalone EEex Options registration ONLY when Component 370 (CBRCHM) is not installed.
function CBRARN.RegisterStandaloneOptions()
    if CBRARN._state.optionsRegistered then return end
    if not (type(_G.CBRCHM) == "table" and _G.CBRCHM.core) then
        -- M_CBRARN may load alphabetically before M_CBRCHM; probe CBRCHM.lua idempotently
        -- so we never create a duplicate Challenge Mode tab when Component 370 is installed.
        if type(_G.Infinity_DoFile) == "function" then
            pcall(_G.Infinity_DoFile, "CBRCHM")
        end
    end
    if type(_G.CBRCHM) == "table" and _G.CBRCHM.core then return end
    if not (_G.EEex_Options_AddTab and _G.EEex_Options_Register and _G.EEex_Options_Option
        and _G.EEex_Options_DisplayEntry and _G.EEex_Options_ToggleType
        and _G.EEex_Options_ToggleWidget and _G.EEex_Options_ClampedAccessor
        and _G.EEex_Options_Private_Storage) then
        return
    end
    _G.uiStrings = _G.uiStrings or {}
    local strings = {
        CBRARN_Tab = "Challenge Mode",
        CBRARN_SyncArenaLocks = "Combat Exit Locks (Boss Arenas & Dungeons)",
        CBRARN_SyncArenaLocks_Desc = "Seal boss arenas during combat, lock core dungeon transitions for 1 round on contact, and hold open exits for 1 round after offensive actions or during incoming hostile projectiles.",
        CBRARN_DungeonPursuit = "Dungeon Pursuit Through Doors (Native 0x200)",
        CBRARN_DungeonPursuit_Desc = "Allow enemies to pursue across curated interior dungeon transitions while keeping peaceful towns, hubs, and dragon lairs blocked.",
    }
    for k, v in pairs(strings) do
        if _G.uiStrings[k] == nil or _G.uiStrings[k] == k then _G.uiStrings[k] = v end
    end

    local function _makeStorage(key, def)
        local storage = {}
        storage.__index = storage
        setmetatable(storage, _G.EEex_Options_Private_Storage)
        function storage:read()
            return CBRARN._readStandaloneFlag(key, def) and 1 or 0
        end
        function storage:write(_, val)
            local clean = _asFlag(val, def)
            if type(_G.Infinity_SetINIValue) == "function" then
                pcall(_G.Infinity_SetINIValue, "Challenge Mode", key, clean)
            end
            CBRARN._state.hasExternalConfig = false
            CBRARN.Step(true)
        end
        storage.new = function(o) o = o or {}; setmetatable(o, storage); return o end
        return storage
    end

    for _, item in ipairs({
        { id = "CBRARN_SyncArenaLocks", key = "SyncArenaLocks", def = 1 },
        { id = "CBRARN_DungeonPursuit", key = "DungeonPursuit", def = 1 },
    }) do
        local Storage = _makeStorage(item.key, item.def)
        _G.EEex_Options_Register(item.id, _G.EEex_Options_Option.new({
            ["default"]  = item.def,
            ["type"]     = _G.EEex_Options_ToggleType.new(),
            ["accessor"] = _G.EEex_Options_ClampedAccessor.new({ ["min"] = 0, ["max"] = 1 }),
            ["storage"]  = Storage.new(),
        }))
    end

    local function _entry(id)
        return _G.EEex_Options_DisplayEntry.new({
            ["optionID"]    = id,
            ["label"]       = id,
            ["description"] = id .. "_Desc",
            ["widget"]      = _G.EEex_Options_ToggleWidget.new(),
        })
    end

    _G.EEex_Options_AddTab("CBRARN_Tab", function()
        return { { _entry("CBRARN_SyncArenaLocks"), _entry("CBRARN_DungeonPursuit") } }
    end)
    CBRARN._state.optionsRegistered = true
end

function CBRARN.Start()
    CBRARN._getTables()
    local locksEnabled = CBRARN._resolveConfig()
    CBRARN._syncOwnership(locksEnabled)

    if not CBRARN._state.hooksInstalled then
        if type(_G.EEex_Action_AddSpriteStartedActionListener) == "function" then
            _G.EEex_Action_AddSpriteStartedActionListener(function(sprite, action)
                pcall(CBRARN.OnActionStarted, sprite, action)
            end)
        end
        local addTick = _G.EEex_Opcode_AddDeferredListsResolvedListener or _G.EEex_Opcode_AddListsResolvedListener
        if type(addTick) == "function" then
            addTick(function()
                pcall(CBRARN.OnTick)
            end)
        end
        if type(_G.EEex_Projectile_RegisterGlobalMutator) == "function" then
            _G.CBRARN_ProjObserver = {
                projectileMutator = function(context)
                    pcall(CBRARN.OnProjectileDecoded, context)
                end,
            }
            pcall(_G.EEex_Projectile_RegisterGlobalMutator, "CBRARN_ProjObserver")
        end
        CBRARN._state.hooksInstalled = true
    end

    CBRARN.Step(true)
end

function CBRARN.Inspect()
    local st = CBRARN._state
    return {
        locksEnabled = st.locksEnabled,
        pursuitEnabled = st.pursuitEnabled,
        owner = _G._cebgArenaLockOwner or false,
        areaKey = st.lastAreaKey or false,
        areaMode = st.lastAreaMode or "open",
        dungeonLockUntil = st.dungeonLockUntil or false,
        openBindUntil = st.openBindUntil or false,
        incomingProjCount = #st.trackedProjectiles,
        counts = st.counts,
        lastError = st.lastError or false,
    }
end

return CBRARN
