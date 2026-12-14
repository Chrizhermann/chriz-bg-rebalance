-- Chriz Easy BG: Challenge Mode Rule #24 Combat Exit Locks bootstrap (Component 372).
CBRARN = CBRARN or {}
if CBRARN.queued then return end
CBRARN.queued = true

local ok, why = pcall(function()
    assert(EEex_Active, "EEex is not active; start the game through InfinityLoader")
    assert(type(Infinity_DoFile) == "function", "missing Infinity_DoFile")
    Infinity_DoFile("CBRARD")
    Infinity_DoFile("CBRARN")
    assert(CBRARN.core and type(CBRARN.Start) == "function", "CBRARN.lua did not load")
    if type(CBRARN.RegisterStandaloneOptions) == "function" then
        CBRARN.RegisterStandaloneOptions()
    end
    if type(EEex_GameState_AddInitializedListener) == "function" then
        EEex_GameState_AddInitializedListener(CBRARN.Start)
    end
    if type(EEex_GameState_AddDestroyedListener) == "function" then
        EEex_GameState_AddDestroyedListener(CBRARN.OnGameDestroyed)
    end
end)

if not ok then
    local okStr, text = pcall(tostring, why)
    if not okStr or type(text) ~= "string" then text = "unprintable error" end
    CBRARN.refused = text:gsub("[\r\n]+", " ")
    pcall(print, "[CBR Combat Locks] inactive, error: " .. CBRARN.refused)
end
