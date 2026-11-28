-- Chriz Easy BG: 3-Stage Protection from Undead Runtime (Component 227).
-- Enforces HD-tiered protection regardless of creature SPECIFIC value (covering
-- non-zero SPECIFIC undead such as SCS Sarevok Skeletal Warriors or Mummies):
--   * <= 6 HD: complete immunity / untargetability (blocks effects + cancels actions)
--   * 7-10 HD: +4 saves, 40% damage reduction, Level Drain (op216) immunity (+6 AC via SPL)
--   * 11+ HD:  +2 saves, 15% damage reduction (+2 AC via SPL), no concealment/drain immunity

CBRPU = CBRPU or {}
CBRPU.core = true

CBRPU.GENERAL_UNDEAD = 4
CBRPU.STAGE1_MAX_HD = 6
CBRPU.STAGE2_MAX_HD = 10

CBRPU.STAGE2_SAVE_BONUS = 4
CBRPU.STAGE2_DMG_MULT = 0.60 -- 40% reduction
CBRPU.STAGE3_SAVE_BONUS = 2
CBRPU.STAGE3_DMG_MULT = 0.85 -- 15% reduction

local TARGETING_ACTIONS = {
    [3] = true,   -- AttackOneRound
    [23] = true,  -- MoveToObject
    [31] = true,  -- Spell
    [34] = true,  -- UseItem
    [94] = true,  -- GroupAttack
    [95] = true,  -- SpellPoint / ForceSpell?
    [97] = true,  -- UseItemPoint / Slot
    [98] = true,  -- Attack
    [105] = true, -- AttackOnce
    [113] = true, -- ForceSpell
    [114] = true, -- ForceSpellPoint
    [134] = true, -- AttackReevaluate
    [160] = true, -- ApplyDamage / SpellNoDec
    [181] = true, -- ReallyForceSpell
    [191] = true, -- SpellNoDec
    [192] = true, -- SpellPointNoDec
    [318] = true, -- ForceSpellRES
    [319] = true, -- ForceSpellPointRES
    [337] = true, -- ReallyForceSpellPointRES
    [476] = true, -- EEex_SpellObjectOffset
    [477] = true, -- EEex_SpellObjectOffsetRES
    [478] = true, -- EEex_ForceSpellObjectOffset
    [479] = true, -- EEex_ForceSpellObjectOffsetRES
}

local function _isCallable(fn)
    local t = type(fn)
    return t == "function" or t == "userdata" or t == "table"
end

local function _getObject(id)
    if type(id) ~= "number" or id <= 0 then return nil end
    if not _isCallable(_G.EEex_GameObject_Get) then return nil end
    local ok, obj = pcall(_G.EEex_GameObject_Get, id)
    if ok then return obj end
    return nil
end

local function _hasSpellState(sprite, st)
    if not sprite or type(st) ~= "number" or st < 0 or st > 255 then
        return false
    end
    local okM, map = pcall(function() return sprite._spellStates end)
    if okM and map and map[st] ~= nil then
        return map[st] == true
    end
    if _isCallable(_G.EEex_Sprite_GetSpellState) then
        local ok, active = pcall(_G.EEex_Sprite_GetSpellState, sprite, st)
        if ok then return active == true end
    end
    local okD, hit = pcall(function()
        local ds = sprite.m_derivedStats
        if not ds or not ds.m_spellStates then return false end
        local word = math.floor(st / 32)
        local mask = _isCallable(_G.EEex_LShift)
            and _G.EEex_LShift(1, st % 32)
            or (2 ^ (st % 32))
        local raw = ds.m_spellStates:get(word) or 0
        if _isCallable(_G.EEex_BAnd) then
            return _G.EEex_BAnd(raw, mask) ~= 0
        end
        return math.floor(raw / mask) % 2 == 1
    end)
    return okD and hit == true
end

function CBRPU.HasProtection(sprite)
    if not sprite then return false end
    local protState = tonumber(CBRPU.PROT_STATE)
    if protState and protState >= 0 and _hasSpellState(sprite, protState) then
        return true
    end
    local scrollState = tonumber(CBRPU.SCROLL_STATE)
    if scrollState and scrollState >= 0 and _hasSpellState(sprite, scrollState) then
        return true
    end
    return false
end

function CBRPU.IsUndead(sprite)
    if not sprite then return false end
    local ok, gen = pcall(function()
        return sprite.m_typeAI and sprite.m_typeAI.m_General
    end)
    return ok and tonumber(gen) == CBRPU.GENERAL_UNDEAD
end

local MULTI_2_CLASSES = {
    [7] = true, [8] = true, [9] = true, [10] = true,
    [13] = true, [14] = true, [15] = true, [16] = true, [17] = true, [18] = true,
}
local MULTI_3_CLASSES = { [10] = true, [17] = true }

function CBRPU.GetHitDice(sprite)
    if not sprite then return 0 end
    local l1, l2, l3 = 0, 0, 0
    local okD, ds = pcall(function() return sprite.m_derivedStats end)
    if okD and ds then
        l1 = tonumber(ds.m_nLevel1) or 0
        l2 = tonumber(ds.m_nLevel2) or 0
        l3 = tonumber(ds.m_nLevel3) or 0
    end
    local okB, bs = pcall(function() return sprite.m_baseStats end)
    if l1 == 0 and l2 == 0 and l3 == 0 and okB and bs then
        l1 = tonumber(bs.m_level1) or 0
        l2 = tonumber(bs.m_level2) or 0
        l3 = tonumber(bs.m_level3) or 0
    end
    local okC, rawCls = pcall(function() return sprite.m_typeAI and sprite.m_typeAI.m_Class end)
    local cls = okC and tonumber(rawCls) or nil
    if cls == nil then
        return math.max(l1, l2, l3, 0)
    end
    local baseFlags = 0
    if okB and bs then
        local okF, rawFlags = pcall(function() return bs.m_flags end)
        baseFlags = (okF and tonumber(rawFlags)) or 0
    end
    local isDual = _isCallable(_G.EEex_BAnd)
        and (_G.EEex_BAnd(baseFlags, 0x01F8) ~= 0)
        or (math.floor(baseFlags / 8) % 64 ~= 0)
    local hd = (l1 > 0) and l1 or ((l2 > 0 or l3 > 0) and 1 or 0)
    if MULTI_2_CLASSES[cls] or isDual then
        hd = math.max(hd, l2)
    end
    if MULTI_3_CLASSES[cls] then
        hd = math.max(hd, l3)
    end
    return hd
end

function CBRPU.ClassifyUndead(sprite)
    if not CBRPU.IsUndead(sprite) then return nil end
    local hd = CBRPU.GetHitDice(sprite)
    if hd <= CBRPU.STAGE1_MAX_HD then return 1, hd end
    if hd <= CBRPU.STAGE2_MAX_HD then return 2, hd end
    return 3, hd
end

local function _scaleDamageEffect(effect, mult)
    local flags = tonumber(effect.m_dWFlags) or 0
    local mode = flags % 65536
    if mode ~= 0 then return end
    local amt = tonumber(effect.m_effectAmount) or 0
    if amt > 0 then
        effect.m_effectAmount = math.max(0, math.floor(amt * mult + 0.5))
    end
    local numDice = tonumber(effect.m_numDice) or 0
    local diceSize = tonumber(effect.m_diceSize) or 0
    if numDice > 0 and diceSize > 0 then
        effect.m_diceSize = math.max(1, math.floor(diceSize * mult + 0.5))
    end
end

local function _screenEffect(effect, sprite)
    if not effect or not sprite then return false end
    local srcId = tonumber(effect.m_sourceId)
    if not srcId or srcId <= 0 then return false end
    local tgtId = tonumber(sprite.m_id)
    if tgtId and srcId == tgtId then return false end

    local src = _getObject(srcId)
    if not src then return false end
    local stage = CBRPU.ClassifyUndead(src)
    if not stage then return false end

    if stage == 1 then
        return true
    end

    local op = tonumber(effect.m_effectId)
    if stage == 2 then
        if op == 216 then
            return true
        end
        if (tonumber(effect.m_savingThrow) or 0) ~= 0 then
            effect.m_saveMod = (tonumber(effect.m_saveMod) or 0) + CBRPU.STAGE2_SAVE_BONUS
        end
        if op == 12 then
            _scaleDamageEffect(effect, CBRPU.STAGE2_DMG_MULT)
        end
        return false
    end

    -- stage == 3 (11+ HD): small protection only; no Level Drain immunity
    if (tonumber(effect.m_savingThrow) or 0) ~= 0 then
        effect.m_saveMod = (tonumber(effect.m_saveMod) or 0) + CBRPU.STAGE3_SAVE_BONUS
    end
    if op == 12 then
        _scaleDamageEffect(effect, CBRPU.STAGE3_DMG_MULT)
    end
    return false
end

CBRPU._errors = CBRPU._errors or 0

-- Global callback invoked by EEex opcode 403 (ScreenEffects).
function CBRPU403(op403, effect, sprite)
    local ok, block = pcall(_screenEffect, effect, sprite)
    if ok then return block == true end
    CBRPU._errors = CBRPU._errors + 1
    if CBRPU._errors <= 5 then
        pcall(print, "[CBR Protection from Undead] op403 error: " .. tostring(block))
    end
    return false
end

function CBRPU.OnActionStarted(sprite, action)
    if not sprite or not action then return false end
    local actionId = tonumber(action.m_actionID)
    if not TARGETING_ACTIONS[actionId] then return false end
    local stage = CBRPU.ClassifyUndead(sprite)
    if stage ~= 1 then return false end

    local targetObj = nil
    local tid = tonumber(action.m_targetID)
    if tid and tid > 0 then
        targetObj = _getObject(tid)
    end
    if not targetObj then
        local okT, t = pcall(function() return action.m_targetObject end)
        if okT then targetObj = t end
    end
    if not targetObj then return false end

    local selfId = tonumber(sprite.m_id)
    local targetId = tonumber(targetObj.m_id)
    if selfId and targetId and selfId == targetId then return false end
    if not CBRPU.HasProtection(targetObj) then return false end

    if _isCallable(_G.EEex_Action_QueueResponseStringOnAIBase) then
        pcall(_G.EEex_Action_QueueResponseStringOnAIBase, "ClearActions(Myself)", sprite)
    end
    return true
end

CBRPU._hooksInstalled = CBRPU._hooksInstalled or false

function CBRPU.Start()
    if CBRPU._hooksInstalled then return end
    if _isCallable(_G.EEex_Action_AddSpriteStartedActionListener) then
        _G.EEex_Action_AddSpriteStartedActionListener(function(sprite, action)
            pcall(CBRPU.OnActionStarted, sprite, action)
        end)
    end
    CBRPU._hooksInstalled = true
end

return CBRPU
