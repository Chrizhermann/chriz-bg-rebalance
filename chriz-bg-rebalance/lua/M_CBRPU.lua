-- Chriz Easy BG: 3-Stage Protection from Undead EEex bootstrap (Component 227).
CBRPU = CBRPU or {}
CBRPU.PROT_STATE = tonumber("%cbrpu_state%") or -1
CBRPU.SCROLL_STATE = tonumber("%cbrpu_scroll_state%") or -1
CBRPU.SPEC_LOW = tonumber("%cbrpu_spec_low%") or -1
CBRPU.SPEC_MID = tonumber("%cbrpu_spec_mid%") or -1

if CBRPU.queued then return end
CBRPU.queued = true

local ok, why = pcall(function()
    assert(EEex_Active, "EEex is not active; start the game through InfinityLoader")
    assert(type(Infinity_DoFile) == "function", "missing Infinity_DoFile")
    Infinity_DoFile("CBRPU")
    assert(CBRPU.core and type(CBRPU.Start) == "function", "CBRPU.lua did not load")
    if type(EEex_GameState_AddInitializedListener) == "function" then
        EEex_GameState_AddInitializedListener(CBRPU.Start)
    end
end)

if not ok then
    local okStr, text = pcall(tostring, why)
    if not okStr or type(text) ~= "string" then text = "unprintable error" end
    CBRPU.refused = text:gsub("[\r\n]+", " ")
    pcall(print, "[CBR Protection from Undead] EEex runtime inactive: " .. CBRPU.refused)
end
