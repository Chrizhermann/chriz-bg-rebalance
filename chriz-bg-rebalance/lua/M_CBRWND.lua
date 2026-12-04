-- Chriz Easy BG: Wand & Blast Item Anti-Recharge EEex bootstrap (Components 225 / 229).
CBRWND = CBRWND or {}
if CBRWND.queued then return end
CBRWND.queued = true

local ok, why = pcall(function()
    assert(EEex_Active, "EEex is not active; start the game through InfinityLoader")
    assert(type(Infinity_DoFile) == "function", "missing Infinity_DoFile")
    Infinity_DoFile("CBRWND")
    assert(CBRWND.core and type(CBRWND.Start) == "function", "CBRWND.lua did not load")
    if type(EEex_GameState_AddInitializedListener) == "function" then
        EEex_GameState_AddInitializedListener(CBRWND.Start)
    end
    if type(EEex_GameState_AddDestroyedListener) == "function" then
        EEex_GameState_AddDestroyedListener(CBRWND.OnGameDestroyed)
    end
end)

if not ok then
    local okStr, text = pcall(tostring, why)
    if not okStr or type(text) ~= "string" then text = "unprintable error" end
    CBRWND.refused = text:gsub("[\r\n]+", " ")
    pcall(print, "[CBR Wand Rebalance] store anti-recharge inactive: " .. CBRWND.refused)
end
