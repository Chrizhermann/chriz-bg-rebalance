-- Chriz Easy BG: Challenge Mode EEex bootstrap (Component 370).
CBRCHM = CBRCHM or {}
if CBRCHM.queued then return end
CBRCHM.queued = true

local ok, why = pcall(function()
    assert(EEex_Active, "EEex is not active; start the game through InfinityLoader")
    assert(type(Infinity_DoFile) == "function", "missing Infinity_DoFile")
    CBRCHM.moduleLoadErrors = CBRCHM.moduleLoadErrors or {}
    for _, name in ipairs({ "CBRIRN", "CBRCRT", "CBRRUN", "CBRCHM" }) do
        local mOk, mErr = pcall(Infinity_DoFile, name)
        if not mOk then
            local okS, msg = pcall(tostring, mErr)
            local text = (okS and type(msg) == "string") and msg:gsub("[\r\n]+", " ") or "load error"
            CBRCHM.moduleLoadErrors[name] = text
            pcall(print, "[CBR Challenge Mode] failed to load " .. name .. ": " .. text)
            if name == "CBRIRN" then
                _G.CBRIRN = nil
                CBRCHM.ironmanRefused = "CBRIRN load failed: " .. text
            end
        elseif name == "CBRIRN" then
            local irn = _G.CBRIRN
            if type(irn) ~= "table" or irn.core ~= true
                or type(irn.SaveJournal) ~= "function"
                or type(irn.RequestCheckpoint) ~= "function"
                or type(irn.SyncOnLoad) ~= "function" then
                _G.CBRIRN = nil
                CBRCHM.moduleLoadErrors[name] = "CBRIRN missing required core exports"
                CBRCHM.ironmanRefused = "CBRIRN missing required core exports"
                pcall(print, "[CBR Challenge Mode] failed to load CBRIRN: missing required core exports")
            end
        end
    end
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
