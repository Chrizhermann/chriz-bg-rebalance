-- Chriz Easy BG: Challenge Mode EEex bootstrap (Component 370).
CBRCHM = CBRCHM or {}
if CBRCHM.queued then return end
CBRCHM.queued = true

local ok, why = pcall(function()
    assert(EEex_Active, "EEex is not active; start the game through InfinityLoader")
    assert(type(Infinity_DoFile) == "function", "missing Infinity_DoFile")
    Infinity_DoFile("CBRCHM")
    assert(CBRCHM.core and type(CBRCHM.Start) == "function", "CBRCHM.lua did not load")
    if type(CBRCHM.RegisterOptions) == "function" then
        CBRCHM.RegisterOptions()
    end
    if type(EEex_GameState_AddInitializedListener) == "function" then
        EEex_GameState_AddInitializedListener(CBRCHM.Start)
    end
    if type(EEex_GameState_AddDestroyedListener) == "function" then
        EEex_GameState_AddDestroyedListener(CBRCHM.OnGameDestroyed)
    end
end)

if not ok then
    local okStr, text = pcall(tostring, why)
    if not okStr or type(text) ~= "string" then text = "unprintable error" end
    CBRCHM.refused = text:gsub("[\r\n]+", " ")
    pcall(print, "[CBR Challenge Mode] inactive, error: " .. CBRCHM.refused)
end
