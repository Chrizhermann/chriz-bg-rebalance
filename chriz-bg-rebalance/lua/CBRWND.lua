-- Chriz Easy BG: Store Anti-Recharge Guard for Rebalanced Wands & Blast Items (Components 225 / 229).
-- Allows selling wands and finite blast items for gold, and prevents buying them back recharged
-- from a store where the party previously sold that item type.

CBRWND = CBRWND or {}
CBRWND.core = true

CBRWND.COMBAT_WANDS = {
    WAND02 = true, WAND03 = true, WAND04 = true, CBRWN04L = true,
    WAND05 = true, WAND06 = true, WAND07 = true, WAND08 = true,
    WAND09 = true, WAND10 = true, CBRWNM1 = true, CBRWNM2 = true, CBRWNM4 = true,
    WAND11 = true, WAND12 = true, WAND12_ = true, WAND13 = true,
    WAND14 = true, WAND15 = true, WAND18 = true, WAND19 = true,
    BDWAND01 = true, OHDWAND1 = true, OHNWAND1 = true,
    ["RR#WND01"] = true, TTWAND = true, MISC7N = true,
    IRENBRCH = true, IRENPRCE = true,
    RING20 = true, AMUL01 = true, BDAMUL21 = true,
}

local function _norm(s)
    if type(s) ~= "string" then return "" end
    return (s:gsub("%z.*", ""):match("^%s*(.-)%s*$")):upper()
end

-- Short deterministic FNV-1a hex hash (<= 6 hex chars) so save GLOBAL names stay < 32 chars.
local function _hashStoreKey(name)
    local h = 2166136261
    for i = 1, #name do
        h = (h * 16777619 + name:byte(i)) % 4294967296
    end
    return string.format("%06X", h % 0x1000000)
end

CBRWND._sold = CBRWND._sold or {}
CBRWND._hooksInstalled = CBRWND._hooksInstalled or false

function CBRWND.IsCombatWand(res)
    res = _norm(res)
    return CBRWND.COMBAT_WANDS[res] == true
end

function CBRWND._getStoreKey()
    if not _G.storeScreen then return nil end
    local okC, isCont = pcall(function() return _G.storeScreen:IsContainer() end)
    if okC and isCont then return nil end
    local okN, rawName = pcall(function() return _G.storeScreen:GetStoreName() end)
    if not okN or rawName == nil then return nil end
    if type(rawName) == "number" and type(_G.Infinity_FetchString) == "function" then
        local okS, text = pcall(_G.Infinity_FetchString, rawName)
        if okS and type(text) == "string" and text ~= "" then
            return _norm(text)
        end
    end
    return _norm(tostring(rawName))
end

function CBRWND._globalKey(storeKey, res)
    return "CBW_" .. _hashStoreKey(_norm(storeKey)) .. "_" .. _norm(res)
end

function CBRWND.MarkSold(storeKey, res)
    storeKey = _norm(storeKey)
    res = _norm(res)
    if storeKey == "" or not CBRWND.IsCombatWand(res) then return end
    CBRWND._sold[storeKey] = CBRWND._sold[storeKey] or {}
    CBRWND._sold[storeKey][res] = true
    local setFn = _G.EEex_GameState_SetGlobalInt or _G.EEex_GameState_SetGlobal
    if type(setFn) == "function" then
        pcall(setFn, CBRWND._globalKey(storeKey, res), 1)
    end
end

function CBRWND.WasSold(storeKey, res)
    storeKey = _norm(storeKey)
    res = _norm(res)
    if storeKey == "" or not CBRWND.IsCombatWand(res) then return false end
    if CBRWND._sold[storeKey] and CBRWND._sold[storeKey][res] then return true end
    local getFn = _G.EEex_GameState_GetGlobalInt or _G.EEex_GameState_GetGlobal
    if type(getFn) == "function" then
        local ok, v = pcall(getFn, CBRWND._globalKey(storeKey, res))
        if ok and tonumber(v) == 1 then
            CBRWND._sold[storeKey] = CBRWND._sold[storeKey] or {}
            CBRWND._sold[storeKey][res] = true
            return true
        end
    end
    return false
end

local function _selectedItems(list)
    local out = {}
    if type(list) ~= "table" then return out end
    for _, row in pairs(list) do
        if type(row) == "table" and tonumber(row.highlight) == 1 and type(row.item) == "table" then
            local r = _norm(row.item.res)
            if r ~= "" then out[#out + 1] = r end
        end
    end
    return out
end

function CBRWND.HasBlockedRebuySelected()
    local storeKey = CBRWND._getStoreKey()
    if not storeKey then return false end
    local st = _G.store
    if type(st) ~= "table" then return false end
    for _, res in ipairs(_selectedItems(st.storeItems)) do
        if CBRWND.WasSold(storeKey, res) then
            return true, res
        end
    end
    return false
end

function CBRWND.RecordSelectedSell()
    local storeKey = CBRWND._getStoreKey()
    if not storeKey then return end
    local st = _G.store
    if type(st) ~= "table" then return end
    for _, res in ipairs(_selectedItems(st.groupItems)) do
        if CBRWND.IsCombatWand(res) then
            CBRWND.MarkSold(storeKey, res)
        end
    end
end

function CBRWND.WrapStoreUI()
    pcall(function()
        local ss = _G.storeScreen
        if type(ss) ~= "table" or ss._cbrwndWrapped then return end
        local origBuyClick = ss.OnBuyItemButtonClick
        local origBuyClickable = ss.IsBuyItemButtonClickable
        local origSellClick = ss.OnSellItemButtonClick

        if origBuyClickable ~= nil then
            ss.IsBuyItemButtonClickable = function(self, ...)
                if CBRWND.HasBlockedRebuySelected() then
                    return false
                end
                return origBuyClickable(self, ...)
            end
        end
        if origBuyClick ~= nil then
            ss.OnBuyItemButtonClick = function(self, ...)
                if CBRWND.HasBlockedRebuySelected() then
                    if type(_G.Infinity_DisplayString) == "function" then
                        pcall(_G.Infinity_DisplayString, "[Wand Rebalance] Merchants cannot recharge sold wands or finite blast items.")
                    end
                    return
                end
                return origBuyClick(self, ...)
            end
        end
        if origSellClick ~= nil then
            ss.OnSellItemButtonClick = function(self, ...)
                CBRWND.RecordSelectedSell()
                return origSellClick(self, ...)
            end
        end
        ss._cbrwndWrapped = true
    end)
end

function CBRWND.OnGameDestroyed()
    CBRWND._sold = {}
end

function CBRWND.Start()
    CBRWND.WrapStoreUI()
    if CBRWND._hooksInstalled then return end
    if type(_G.EEex_Menu_AddAfterMainFileLoadedListener) == "function" then
        _G.EEex_Menu_AddAfterMainFileLoadedListener(CBRWND.WrapStoreUI)
    end
    if type(_G.EEex_Menu_AddAfterMainFileReloadedListener) == "function" then
        _G.EEex_Menu_AddAfterMainFileReloadedListener(CBRWND.WrapStoreUI)
    end
    CBRWND._hooksInstalled = true
end

return CBRWND
