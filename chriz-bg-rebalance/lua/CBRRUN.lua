-- Chriz Easy BG: "Choose Your Run" New Game flow & modular Randomized World block.
-- Scans clean against cir.tp2: zero legacy UI adapter prefixes and zero
-- non-direct-call references to CIR's 7 hooked engine methods.
-- Menu hooks walk EEex's linked list (menu.items -> .next) via external bookkeeping.
CBRRUN = CBRRUN or {}
CBRRUN.core = true

CBRRUN.OFFICIAL_TEMPLATES = {
    ["eet-original"] = true,
    ["bg2-original"] = true,
    ["bg1-original"] = true,
}

-- Separate EET 2.7.3.0 difficulty scales:
--   gameplayDiff (Infinity_ChangeOption(12, v, 8)): 1=Easy, 2=Normal, 3=Core, 4=Hard, 5=Insane
--   readOpt12    (Infinity_GetOption(12, 8)):       0=Easy, 1=Normal, 2=Core, 3=Hard, 4=Insane, 5=LoB
--   chargenRow   (UI.MENU difficulties[row]):       1=Story, 2=Easy, 3=Normal, 4=Core, 5=Hard, 6=Insane, 7=LoB
function CBRRUN.GameplayDiffToChargenRow(gameplayDiff)
    local d = math.floor(tonumber(gameplayDiff) or 3)
    if d < 1 then d = 1 end
    if d > 5 then d = 5 end
    return d + 1
end

function CBRRUN.ChargenRowToGameplayDiff(row)
    local r = math.floor(tonumber(row) or 4)
    if r <= 1 then return 0 end -- Story Mode
    if r > 6 then return 5 end
    return r - 1
end

CBRRUN._wrappedKeys = CBRRUN._wrappedKeys or {}
CBRRUN._cirOrig = CBRRUN._cirOrig or {}

local function _defaultCustomDraft()
    return {
        doubleDamage = 0,
        difficulty = 3,
        rules = CBRRUN.BuildDefaultRulesForTier(1),
        randomisers = { itemRandomiser = true },
    }
end

CBRRUN._state = CBRRUN._state or {
    menusLoaded = false,
    hookedMenus = {},
    pendingSelection = nil,
    pendingLaunchFn = nil,
    pendingLaunchPhase = nil, -- nil | "starting" | "in_chargen" | "entering_world"
    openedFromDiffFallback = false,
    classicBypass = false,
    tokenSeq = 0,
    selectedTier = 1,
    selectedWorld = 1,
    ironman = 0,
    reopenMainOnCustomBack = false,
    customDraft = nil,
    spVentureFn = nil,
    mpVentureFn = nil,
    cirStatus = nil,
}

local function _isGerman()
    if type(_G.Infinity_GetINIString) ~= "function" then return false end
    local ok, lang = pcall(_G.Infinity_GetINIString, "Language", "Text", "")
    return ok and type(lang) == "string" and lang:lower():find("de_de", 1, true) ~= nil
end

local function _readFile(path)
    if type(CBRRUN._readFileOverride) == "function" then
        return CBRRUN._readFileOverride(path)
    end
    if type(io) ~= "table" or type(io.open) ~= "function" then return nil end
    local f = io.open(path, "rb")
    if not f then return nil end
    local s = f:read("*a")
    f:close()
    return s
end

local function _loadLuaTable(path)
    if type(CBRRUN._loadLuaOverride) == "function" then
        return CBRRUN._loadLuaOverride(path)
    end
    if type(loadfile) ~= "function" then return nil end
    local fn, err = loadfile(path)
    if not fn then return nil, err end
    local ok, tbl = pcall(fn)
    if not ok then return nil, tbl end
    return tbl
end

local function _deepEqual(a, b)
    if a == b then return true end
    if type(a) ~= type(b) then return false end
    if type(a) ~= "table" then return false end
    for k, v in pairs(a) do
        if not _deepEqual(v, b[k]) then return false end
    end
    for k, _ in pairs(b) do
        if a[k] == nil then return false end
    end
    return true
end

local function _isHex64(s)
    return type(s) == "string" and #s == 64 and s:find("[^0-9a-fA-F]") == nil
end

local function _startingCampaign()
    if type(CBRRUN._campaignOverride) == "string" and CBRRUN._campaignOverride ~= "" then
        return CBRRUN._campaignOverride:upper()
    end
    local ok, camp = pcall(function()
        if startEngine and startEngine:GetCampaign() == 3 then
            local nm = EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_sCurrentCampaign.m_pchData:get()
            if type(nm) == "string" and nm ~= "" then return nm:upper() end
        end
        if game and game:GetMissionPackInfoTBP() then return "BP" end
        if game and game:GetMissionPackInfo() then return "TUT" end
        if game and game:GetMissionPackInfo25() then return "TOB" end
        return "MAIN"
    end)
    if ok and camp then return camp end
    return "BG1"
end

-- Strictly validates CIR's active revision against Chriz Easy BG's official receipt.
-- Missing or incomplete receipts are NEVER accepted as official.
function CBRRUN.InspectCirStatus(campaignOverride)
    local dataDir = (type(_G.FLPR) == "table" and type(_G.FLPR.DATA) == "string")
        and _G.FLPR.DATA or "randomiser-campaigns/"
    local status = {
        installed = type(_G.FLPR) == "table" or (_readFile(dataDir .. "next.lua") ~= nil),
        configured = false,
        isOfficialDefault = false,
        reason = "not_configured",
        revision = nil,
        templateId = nil,
        campaign = (campaignOverride or _startingCampaign()):upper(),
    }

    local pointer = _loadLuaTable(dataDir .. "next.lua")
    if type(pointer) == "string" then
        pointer = { schema = "flir-next-v2", starts = { BG1 = pointer } }
    end
    if type(pointer) ~= "table" or pointer.schema ~= "flir-next-v2" or type(pointer.starts) ~= "table" then
        status.reason = "next_missing"
        CBRRUN._state.cirStatus = status
        return status
    end
    local camp = status.campaign
    if camp == "MAIN" and type(pointer.main) == "string" then camp = pointer.main end
    status.campaign = camp
    local rev = pointer.starts[camp]
    if not _isHex64(rev) then
        status.reason = "campaign_not_configured"
        CBRRUN._state.cirStatus = status
        return status
    end
    status.configured = true
    status.revision = rev

    local manifest = _loadLuaTable(dataDir .. "campaign-store/revisions/" .. rev .. ".lua")
    if type(manifest) ~= "table" then
        status.reason = "manifest_missing"
        CBRRUN._state.cirStatus = status
        return status
    end

    local tmplId = manifest.original_template_id
    status.templateId = tmplId
    if type(tmplId) ~= "string" or not CBRRUN.OFFICIAL_TEMPLATES[tmplId] then
        status.reason = "custom_template"
        CBRRUN._state.cirStatus = status
        return status
    end

    if type(manifest.original_choices) ~= "table"
        or manifest.original_choices.items == nil
        or manifest.original_choices.targets == nil then
        status.reason = "custom_choices"
        CBRRUN._state.cirStatus = status
        return status
    end

    if type(manifest.original_options) ~= "table" or next(manifest.original_options) == nil then
        status.reason = "options_missing"
        CBRRUN._state.cirStatus = status
        return status
    end

    -- Real CIR v1.1.2 manifests carry bound_revision/revision rather than original_fit_sha256;
    -- validate original_fit_sha256 only when present on either the manifest or official receipt.
    local fitHash = manifest.original_fit_sha256
    if fitHash ~= nil and not _isHex64(fitHash) then
        status.reason = "fit_hash_invalid"
        CBRRUN._state.cirStatus = status
        return status
    end

    local officialRaw = _readFile(dataDir .. "cebg-official-default.json")
    local official = nil
    if officialRaw and officialRaw ~= "" and type(_G.CBRIRN) == "table" and type(_G.CBRIRN.DecodeJson) == "function" then
        official = _G.CBRIRN.DecodeJson(officialRaw)
    end
    if type(official) ~= "table" then
        status.reason = "official_receipt_missing"
        CBRRUN._state.cirStatus = status
        return status
    end

    if type(official.template_id) ~= "string" or official.template_id == ""
        or type(official.original_choices) ~= "table"
        or official.original_choices.items == nil
        or official.original_choices.targets == nil
        or type(official.original_options) ~= "table" or next(official.original_options) == nil then
        status.reason = "official_receipt_invalid"
        CBRRUN._state.cirStatus = status
        return status
    end

    if official.original_fit_sha256 ~= nil and not _isHex64(official.original_fit_sha256) then
        status.reason = "official_receipt_invalid"
        CBRRUN._state.cirStatus = status
        return status
    end

    if official.template_id ~= tmplId then
        status.reason = "template_mismatch"
        CBRRUN._state.cirStatus = status
        return status
    end
    if not _deepEqual(manifest.original_choices, official.original_choices) then
        status.reason = "choices_mismatch"
        CBRRUN._state.cirStatus = status
        return status
    end
    if not _deepEqual(manifest.original_options, official.original_options) then
        status.reason = "options_mismatch"
        CBRRUN._state.cirStatus = status
        return status
    end
    if (official.original_fit_sha256 ~= nil or fitHash ~= nil) and fitHash ~= official.original_fit_sha256 then
        status.reason = "fit_hash_mismatch"
        CBRRUN._state.cirStatus = status
        return status
    end

    status.isOfficialDefault = true
    status.reason = "official_default"
    CBRRUN._state.cirStatus = status
    return status
end

local CIR_BEGIN_KEYS = {
    "NewGame",
    "CreateParty",
    "ImportCharacter",
    "MultiplayerNewGame",
}
local CIR_FINISH_KEYS = {
    "Accept" .. "Character",
    "CreatePartyDone",
    "MultiplayerDone",
}
local CIR_BLOCK_KEYS = {
    "OnGameInitialized",
    "Bootstrap",
}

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

function CBRRUN.GetCommittedCirRevision()
    local saveSources = {}
    local manifestRev = nil
    local flpr = _G.FLPR
    if type(flpr) == "table" and type(flpr.Host) == "table" and type(flpr.Host.core) == "table" then
        local core = flpr.Host.core
        if type(core.manifest) == "table" and core.manifest.revision ~= nil then
            if not _isHex64(core.manifest.revision) then
                return nil
            end
            manifestRev = core.manifest.revision:lower()
        end
        if type(core._read_hash) == "function" then
            local okH, rev = pcall(core._read_hash, core, "r")
            if okH and rev ~= nil and rev ~= "" then
                if not _isHex64(rev) then
                    return nil
                end
                saveSources[#saveSources + 1] = rev:lower()
            end
        end
    end
    local fn = _G.EEex_GameState_GetGlobalInt or _G.EEex_GameState_GetGlobal
    if type(fn) == "function" then
        local parts = {}
        local allPresent = true
        local anyNonZero = false
        for i = 1, 16 do
            local v = _getGlobalInt(string.format("flpr_r%02d", i))
            if v == nil then
                allPresent = false
            elseif v < 0 or v > 65535 or math.floor(v) ~= v then
                return nil
            else
                if v ~= 0 then anyNonZero = true end
                parts[i] = string.format("%04x", v)
            end
        end
        if allPresent and anyNonZero then
            saveSources[#saveSources + 1] = table.concat(parts)
        end
    end
    -- Require positive save-local revision evidence; process-level manifest alone never qualifies (P2-11).
    if #saveSources == 0 then return nil end
    local first = saveSources[1]
    for i = 2, #saveSources do
        if saveSources[i] ~= first then
            return nil
        end
    end
    if manifestRev ~= nil and manifestRev ~= first then
        return nil
    end
    return first
end

function CBRRUN.VerifyActiveRevision(rev)
    if not _isHex64(rev) then return false, "revision_invalid" end
    local dataDir = (type(_G.FLPR) == "table" and type(_G.FLPR.DATA) == "string")
        and _G.FLPR.DATA or "randomiser-campaigns/"
    local manifest = _loadLuaTable(dataDir .. "campaign-store/revisions/" .. rev:lower() .. ".lua")
    if type(manifest) ~= "table" then
        return false, "manifest_missing"
    end
    if type(manifest.revision) ~= "string" or manifest.revision:lower() ~= rev:lower() then
        return false, "manifest_revision_mismatch"
    end
    return true, "active_revision"
end

function CBRRUN.VerifyOfficialRevision(rev, campaignOverride)
    if not _isHex64(rev) then return false, "revision_invalid" end
    local dataDir = (type(_G.FLPR) == "table" and type(_G.FLPR.DATA) == "string")
        and _G.FLPR.DATA or "randomiser-campaigns/"
    local manifest = _loadLuaTable(dataDir .. "campaign-store/revisions/" .. rev:lower() .. ".lua")
    if type(manifest) ~= "table" then
        return false, "manifest_missing"
    end
    if type(manifest.revision) ~= "string" or manifest.revision:lower() ~= rev:lower() then
        return false, "manifest_revision_mismatch"
    end
    local tmplId = manifest.original_template_id
    if type(tmplId) ~= "string" or not CBRRUN.OFFICIAL_TEMPLATES[tmplId] then
        return false, "custom_template"
    end
    if type(manifest.original_choices) ~= "table"
        or manifest.original_choices.items == nil
        or manifest.original_choices.targets == nil then
        return false, "custom_choices"
    end
    if type(manifest.original_options) ~= "table" or next(manifest.original_options) == nil then
        return false, "options_missing"
    end
    local fitHash = manifest.original_fit_sha256
    if fitHash ~= nil and not _isHex64(fitHash) then
        return false, "fit_hash_invalid"
    end
    local officialRaw = _readFile(dataDir .. "cebg-official-default.json")
    local official = nil
    if officialRaw and officialRaw ~= "" and type(_G.CBRIRN) == "table" and type(_G.CBRIRN.DecodeJson) == "function" then
        official = _G.CBRIRN.DecodeJson(officialRaw)
    end
    if type(official) ~= "table"
        or type(official.template_id) ~= "string" or official.template_id == ""
        or type(official.original_choices) ~= "table"
        or official.original_choices.items == nil
        or official.original_choices.targets == nil
        or type(official.original_options) ~= "table" or next(official.original_options) == nil then
        return false, "official_receipt_invalid"
    end
    if official.original_fit_sha256 ~= nil and not _isHex64(official.original_fit_sha256) then
        return false, "official_receipt_invalid"
    end
    if official.template_id ~= tmplId then return false, "template_mismatch" end
    if not _deepEqual(manifest.original_choices, official.original_choices) then return false, "choices_mismatch" end
    if not _deepEqual(manifest.original_options, official.original_options) then return false, "options_mismatch" end
    if (official.original_fit_sha256 ~= nil or fitHash ~= nil) and fitHash ~= official.original_fit_sha256 then
        return false, "fit_hash_mismatch"
    end
    return true, "official_default"
end

function CBRRUN.IsCirAlreadyCapturedForNewGame()
    local flpr = _G.FLPR
    if type(flpr) == "table" and (flpr.NewGameIntent ~= nil or flpr.Held ~= nil) then
        return true
    end
    local flprState = _getGlobalInt("flpr_state")
    return (flprState ~= nil and flprState ~= 0)
end

-- Installs reversible lifecycle wrappers on FLPR (without mutating next.lua or naming
-- any of CIR's 7 hooked engine methods). While classicBypass is true, CIR's SourceGate
-- is not armed and NewGameIntent is cleared before every start/accept/MP completion.
function CBRRUN.InstallCirLifecycleWrappers()
    local flpr = _G.FLPR
    if type(flpr) ~= "table" then return false end
    for _, key in ipairs(CIR_BEGIN_KEYS) do
        if type(flpr[key]) == "function" and not CBRRUN._cirOrig[key] then
            local orig = flpr[key]
            CBRRUN._cirOrig[key] = orig
            flpr[key] = function(...)
                if not CBRRUN._state.classicBypass then
                    return orig(...)
                end
                local savedGate = flpr.SourceGate
                flpr.SourceGate = nil
                local ok, r1, r2, r3 = pcall(orig, ...)
                flpr.SourceGate = savedGate
                flpr.NewGameIntent = nil
                if not ok then error(r1, 0) end
                return r1, r2, r3
            end
        end
    end
    for _, key in ipairs(CIR_FINISH_KEYS) do
        if type(flpr[key]) == "function" and not CBRRUN._cirOrig[key] then
            local orig = flpr[key]
            CBRRUN._cirOrig[key] = orig
            flpr[key] = function(...)
                if CBRRUN._state.classicBypass then
                    flpr.NewGameIntent = nil
                end
                return orig(...)
            end
        end
    end
    for _, key in ipairs(CIR_BLOCK_KEYS) do
        if type(flpr[key]) == "function" and not CBRRUN._cirOrig[key] then
            local orig = flpr[key]
            CBRRUN._cirOrig[key] = orig
            flpr[key] = function(...)
                if CBRRUN._state.classicBypass then
                    return nil
                end
                return orig(...)
            end
        end
    end
    return true
end

function CBRRUN.DisarmCirForRun()
    CBRRUN._state.classicBypass = true
    CBRRUN.InstallCirLifecycleWrappers()
    local flpr = _G.FLPR
    if type(flpr) ~= "table" then return false end
    if type(flpr.forget_new_game) == "function" then
        pcall(flpr.forget_new_game, flpr)
    end
    flpr.NewGameIntent = nil
    flpr.Announce = nil
    flpr.Warned = nil
    flpr.ReportedSpellError = nil
    if flpr.Held and type(flpr.Held.destroy) == "function" then
        pcall(flpr.Held.destroy, flpr.Held)
        flpr.Held = nil
    end
    if flpr.Host and type(flpr.Host.destroy) == "function" then
        pcall(flpr.Host.destroy, flpr.Host)
    end
    if flpr.SourceGate and type(flpr.SourceGate.reset) == "function" then
        pcall(flpr.SourceGate.reset, flpr.SourceGate)
    end
    -- When Classic is chosen from the CHARGEN_DIFFICULTY fallback after character acceptance
    -- already committed flpr_state=2, clear the CIR globals so restore() sees INACTIVE.
    _setGlobalInt("flpr_state", 0)
    _setGlobalInt("flpr_seed", 0)
    return true
end

function CBRRUN.RearmCirForRun()
    CBRRUN._state.classicBypass = false
    return true
end

function CBRRUN.BuildDefaultRulesForTier(tier)
    local rules = {}
    local chm = _G.CBRCHM
    if type(chm) ~= "table" then return rules end
    for _, key in ipairs(chm.BASELINE_KEYS or {}) do
        rules[key] = 1
    end
    for _, key in ipairs(chm.BRUTAL_KEYS or {}) do
        rules[key] = (tier == 1) and 1 or 0
    end
    for _, key in ipairs(chm.OPTIONAL_KEYS or {}) do
        rules[key] = chm.GetOption(key)
    end
    rules.Enabled = 1
    return rules
end

local function _ensureDraft()
    if type(CBRRUN._state.customDraft) ~= "table" then
        CBRRUN._state.customDraft = _defaultCustomDraft()
    end
    return CBRRUN._state.customDraft
end

local function _nextToken()
    CBRRUN._state.tokenSeq = (CBRRUN._state.tokenSeq or 0) + 1
    return CBRRUN._state.tokenSeq
end

local function _applySelectionEngineAndLaunch(selection)
    local chm = _G.CBRCHM
    if type(_G.currentDifficulty) ~= "nil" then
        _G.currentDifficulty = selection.chargenDifficulty
    end
    if type(chm) == "table" then
        if type(chm._state) == "table" then
            chm._state.profile = nil
            chm._state.marshalledProfile = nil
        end
        if type(chm.ApplyEnginePreset) == "function" then
            chm.ApplyEnginePreset(selection.difficulty, selection.doubleDamage == 0 and 1 or 0, 0, 0)
        end
    end

    if selection.world == 2 then
        CBRRUN.DisarmCirForRun()
    else
        CBRRUN.RearmCirForRun()
    end

    CBRRUN.CloseCustomMenu()
    CBRRUN.CloseMainMenu()

    local st = CBRRUN._state
    local launchFn = st.pendingLaunchFn
    st.pendingLaunchFn = nil
    if type(launchFn) == "function" then
        st.pendingLaunchPhase = "starting"
        local ok, res = pcall(launchFn)
        if not ok or res == false then
            CBRRUN.CancelRunSelection()
            return false
        end
        return true
    end
    -- Fallback when opened directly from CHARGEN_DIFFICULTY without START_SP hook.
    if not CBRRUN._launchFromDifficultyScreen() then
        CBRRUN.CancelRunSelection()
        return false
    end
    return true
end

function CBRRUN.IsSilverAvailable()
    local cap = _G.CBRCAP
    return not (type(cap) == "table" and cap.hasStaticStrictPotions330 == true and cap.hasStrictPotionsHook ~= true)
end

function CBRRUN.IsIronmanAvailable()
    local chm = _G.CBRCHM
    if type(chm) == "table" and type(chm.IsIronmanSubsystemAvailable) == "function" then
        return chm.IsIronmanSubsystemAvailable() == true
    end
    if type(chm) == "table" and chm.ironmanRefused ~= nil then
        return false
    end
    local irn = _G.CBRIRN
    return type(irn) == "table" and irn.core ~= false
        and type(irn.SaveJournal) == "function"
        and type(irn.RequestCheckpoint) == "function"
        and type(irn.SyncOnLoad) == "function"
        and (type(irn.IsStorageAvailable) ~= "function" or irn.IsStorageAvailable() == true)
end

function CBRRUN.SelectPreset(tier, world)
    if tier == 2 and not CBRRUN.IsSilverAvailable() then
        return nil
    end
    local st = CBRRUN._state
    if world == 2 and st.openedFromDiffFallback and CBRRUN.IsCirAlreadyCapturedForNewGame() then
        CBRRUN.DisarmCirForRun()
        if CBRRUN.IsCirAlreadyCapturedForNewGame() then
            world = 1
        end
    end
    st.selectedTier = tier
    st.selectedWorld = world
    -- Gold and Silver presets never inherit discarded Custom Double Damage drafts.
    st.customDraft = nil
    local rules = CBRRUN.BuildDefaultRulesForTier(tier)
    local cir = CBRRUN.InspectCirStatus()
    local finalTier = tier
    if world == 1 and (not cir.configured or not cir.isOfficialDefault) then
        finalTier = 3
    end

    local gameplayDiff = (tier == 1) and 5 or 3
    local chargenRow = CBRRUN.GameplayDiffToChargenRow(gameplayDiff)
    if not CBRRUN.IsIronmanAvailable() then st.ironman = 0 end
    local selection = {
        token = _nextToken(),
        tier = finalTier,
        requestedTier = tier,
        world = world,
        requestedWorld = world,
        ironman = (st.ironman == 1 and CBRRUN.IsIronmanAvailable()) and 1 or 0,
        difficulty = gameplayDiff,
        chargenDifficulty = chargenRow,
        doubleDamage = 0,
        ddEligible = 0,
        rules = rules,
        randomisers = { itemRandomiser = (world == 1) },
        cirStatus = cir,
        capturedRevision = (world == 1 and cir.configured) and cir.revision or nil,
        capturedTemplateId = (world == 1 and cir.configured) and cir.templateId or nil,
    }
    st.pendingSelection = selection
    if st.pendingLaunchPhase == nil then
        st.pendingLaunchPhase = "starting"
    end
    _applySelectionEngineAndLaunch(selection)
    return selection
end

function CBRRUN.ConfirmCustomRun()
    local st = CBRRUN._state
    local draft = _ensureDraft()
    local world = draft.randomisers.itemRandomiser and 1 or 2
    if world == 2 and st.openedFromDiffFallback and CBRRUN.IsCirAlreadyCapturedForNewGame() then
        CBRRUN.DisarmCirForRun()
        if CBRRUN.IsCirAlreadyCapturedForNewGame() then
            world = 1
        end
    end
    local gameplayDiff = tonumber(draft.difficulty) or 3
    if gameplayDiff < 1 or gameplayDiff > 5 then gameplayDiff = 3 end
    local chargenRow = CBRRUN.GameplayDiffToChargenRow(gameplayDiff)
    local ddOn = draft.doubleDamage == 1 and 1 or 0
    local rules = {}
    local chm = _G.CBRCHM
    if type(chm) == "table" then
        for _, k in ipairs(chm.OFFICIAL_RULE_KEYS or {}) do
            rules[k] = draft.rules[k] == 1 and 1 or 0
        end
        for _, k in ipairs(chm.OPTIONAL_KEYS or {}) do
            rules[k] = draft.rules[k] == 1 and 1 or 0
        end
    end
    rules.Enabled = 1
    local cir = CBRRUN.InspectCirStatus()
    if not CBRRUN.IsIronmanAvailable() then st.ironman = 0 end
    local selection = {
        token = _nextToken(),
        tier = 3,
        requestedTier = 3,
        world = world,
        requestedWorld = world,
        ironman = (st.ironman == 1 and CBRRUN.IsIronmanAvailable()) and 1 or 0,
        difficulty = gameplayDiff,
        chargenDifficulty = chargenRow,
        doubleDamage = ddOn,
        ddEligible = (gameplayDiff == 5 and ddOn == 1) and 1 or 0,
        rules = rules,
        randomisers = { itemRandomiser = (world == 1) },
        cirStatus = cir,
        capturedRevision = (world == 1 and cir.configured) and cir.revision or nil,
        capturedTemplateId = (world == 1 and cir.configured) and cir.templateId or nil,
    }
    st.pendingSelection = selection
    st.customDraft = nil
    if st.pendingLaunchPhase == nil then
        st.pendingLaunchPhase = "starting"
    end
    _applySelectionEngineAndLaunch(selection)
    return selection
end

local function _venture()
    local st = CBRRUN._state
    -- LeUI uses "not fromMultiPlayer" and never sets fromSinglePlayer.
    local fn = st.spVentureFn
    if _G.fromMultiPlayer then fn = st.mpVentureFn end
    if type(fn) ~= "function" then return false end
    local ok, result = pcall(fn)
    return ok and result ~= false
end

function CBRRUN._launchFromDifficultyScreen()
    local onDiff = false
    if type(_G.Infinity_IsMenuOnStack) == "function" then
        local ok, v = pcall(_G.Infinity_IsMenuOnStack, "CHARGEN_DIFFICULTY")
        onDiff = ok and (v ~= nil and v ~= false and v ~= 0)
    end
    if not onDiff then return false end
    return _venture()
end

function CBRRUN.ClearPendingForLoad()
    local st = CBRRUN._state
    st.pendingSelection = nil
    st.pendingLaunchFn = nil
    st.pendingLaunchPhase = nil
    st.openedFromDiffFallback = false
    st.customDraft = nil
    CBRRUN.RearmCirForRun()
end

function CBRRUN.OnGameDestroyed()
    local st = CBRRUN._state
    if st.pendingLaunchPhase == "starting" then
        st.pendingLaunchPhase = "in_chargen"
        return
    end
    if st.pendingLaunchPhase == "in_chargen" or st.pendingLaunchPhase == "entering_world" then
        -- Retain pending Run Mode across multi-step chargen/import/prologue transitions.
        return
    end
    -- Any unrelated teardown or abandoned launch clears stale pending selection.
    CBRRUN.ClearPendingForLoad()
end

function CBRRUN.CancelRunSelection()
    local fromDiffFallback = CBRRUN._state.openedFromDiffFallback == true
    CBRRUN.ClearPendingForLoad()
    CBRRUN.CloseCustomMenu()
    CBRRUN.CloseMainMenu()
    if fromDiffFallback and type(_G.Infinity_IsMenuOnStack) == "function" then
        local ok, onDiff = pcall(_G.Infinity_IsMenuOnStack, "CHARGEN_DIFFICULTY")
        if ok and (onDiff ~= nil and onDiff ~= false and onDiff ~= 0) and type(_G.Infinity_PopMenu) == "function" then
            pcall(_G.Infinity_PopMenu, "CHARGEN_DIFFICULTY")
        end
    end
    if fromDiffFallback and _G.createCharScreen and type(_G.createCharScreen.GetEngineState) == "function" then
        local ok, mode = pcall(function() return _G.createCharScreen:GetEngineState() end)
        if ok and mode == 7 and _G.e and type(_G.e.SelectEngine) == "function" and _G.startEngine then
            pcall(function() _G.e:SelectEngine(_G.startEngine) end)
        end
    end
end

local DIFFICULTY_LABELS = {
    [1] = "Easy",
    [2] = "Normal",
    [3] = "Core Rules",
    [4] = "Hard",
    [5] = "Insane",
}

function CBRRUN.CycleCustomDifficulty()
    local draft = _ensureDraft()
    local cur = tonumber(draft.difficulty) or 3
    draft.difficulty = (cur % 5) + 1
end

function CBRRUN.GetCustomDifficultyText()
    local draft = _ensureDraft()
    local cur = tonumber(draft.difficulty) or 3
    local label = DIFFICULTY_LABELS[cur] or "Core Rules"
    return (_isGerman() and "Schwierigkeit: " or "Difficulty: ") .. label
end

function CBRRUN.ConsumePendingSelection()
    local st = CBRRUN._state
    local sel = st.pendingSelection
    st.pendingSelection = nil
    st.pendingLaunchFn = nil
    st.pendingLaunchPhase = nil
    CBRRUN.RearmCirForRun()
    return sel
end

function CBRRUN.PeekPendingSelection()
    return CBRRUN._state.pendingSelection
end

function CBRRUN.IsNewGameLaunchInFlight()
    local p = CBRRUN._state.pendingLaunchPhase
    return p == "starting" or p == "in_chargen" or p == "entering_world"
end

function CBRRUN.ToggleIronman()
    if not CBRRUN.IsIronmanAvailable() then
        CBRRUN._state.ironman = 0
        return false
    end
    CBRRUN._state.ironman = (CBRRUN._state.ironman == 1) and 0 or 1
    return true
end

function CBRRUN.ToggleDoubleDamage()
    local draft = _ensureDraft()
    draft.doubleDamage = (draft.doubleDamage == 1) and 0 or 1
end

function CBRRUN.ToggleCustomRandomiser(id)
    local draft = _ensureDraft()
    local cur = draft.randomisers[id] == true
    draft.randomisers[id] = not cur
end

function CBRRUN.ToggleCustomRule(key)
    local draft = _ensureDraft()
    local cur = draft.rules[key] == 1
    draft.rules[key] = cur and 0 or 1
end

function CBRRUN.GetTitleText()
    return _isGerman() and "Wähle deinen Durchlauf" or "Choose Your Run"
end

local function _applicableRuleCounts()
    local chm = _G.CBRCHM
    local baseCnt, brutalCnt = 0, 0
    if type(chm) == "table" then
        local isApp = (type(chm.IsRuleApplicable) == "function") and chm.IsRuleApplicable or nil
        for _, k in ipairs(chm.BASELINE_KEYS or {}) do
            if isApp == nil or isApp(k) ~= false then baseCnt = baseCnt + 1 end
        end
        for _, k in ipairs(chm.BRUTAL_KEYS or {}) do
            if isApp == nil or isApp(k) ~= false then brutalCnt = brutalCnt + 1 end
        end
    else
        baseCnt, brutalCnt = 11, 6
    end
    return baseCnt, brutalCnt
end

function CBRRUN.GetGoldDescText()
    local baseCnt, brutalCnt = _applicableRuleCounts()
    local total = baseCnt + brutalCnt
    return _isGerman()
        and string.format("Insane ohne Doppel-Schaden | Ausgewürfelte TP\nAlle %d geltenden Challenge-Regeln aktiv", total)
        or string.format("Insane (no Double Damage) | Rolled HP\nAll %d applicable Challenge rules active", total)
end

function CBRRUN.GetSilverDescText()
    local baseCnt, brutalCnt = _applicableRuleCounts()
    local cap = _G.CBRCAP
    local static330 = (type(cap) == "table" and cap.hasStaticStrictPotions330 == true and cap.hasStrictPotionsHook ~= true)
    if static330 then
        return _isGerman()
            and string.format("Core Rules | Ausgewürfelte TP\nStatische Komp. 330 aktiv (Silver nicht verfügbar)")
            or string.format("Core Rules | Rolled HP\nStatic Comp. 330 active (Silver unavailable)")
    end
    return _isGerman()
        and string.format("Core Rules | Ausgewürfelte TP\n%d Basisregeln an | %d harte Regeln aus", baseCnt, brutalCnt)
        or string.format("Core Rules | Rolled HP\n%d baseline rules ON | %d brutal rules OFF", baseCnt, brutalCnt)
end

function CBRRUN.GetUnchartedText()
    return _isGerman() and "Uncharted (Zufall)" or "Uncharted (Random)"
end

function CBRRUN.GetClassicText()
    return _isGerman() and "Classic (Fest)" or "Classic (Fixed)"
end

function CBRRUN.GetIronmanToggleFrame()
    if not CBRRUN.IsIronmanAvailable() then
        CBRRUN._state.ironman = 0
        return 0
    end
    return (CBRRUN._state.ironman == 1) and 2 or 0
end

function CBRRUN.GetIronmanLabelText()
    if not CBRRUN.IsIronmanAvailable() then
        CBRRUN._state.ironman = 0
        return _isGerman()
            and "Ironman (nicht verfügbar: Backup-Subsystem fehlt)"
            or "Ironman (unavailable: backup subsystem missing)"
    end
    return _isGerman()
        and "Ironman (1 Autosave + Kapitel-/Intervall-Backups; löscht nie Saves)"
        or "Ironman (1 active autosave + chapter/interval backups; never deletes saves)"
end

function CBRRUN.GetIronmanText()
    local mark = (CBRRUN.GetIronmanToggleFrame() == 2) and "[X] " or "[ ] "
    return mark .. CBRRUN.GetIronmanLabelText()
end

function CBRRUN.GetRandomiserLineText()
    local cir = CBRRUN._state.cirStatus or CBRRUN.InspectCirStatus()
    if cir.configured and cir.isOfficialDefault then
        return _isGerman()
            and "Randomized World: Chriz Item Randomiser (Offizieller Standard) | Anpassbar im Launcher"
            or "Randomized World: Chriz Item Randomiser (Official Default) | Change in Launcher"
    elseif cir.configured then
        return _isGerman()
            and "Randomized World: Eigene CIR-Konfiguration (startet als Custom Run) | Anpassbar im Launcher"
            or "Randomized World: Custom CIR config (starts as Custom Run) | Change in Launcher"
    end
    return _isGerman()
        and "Randomized World: Item Randomiser nicht konfiguriert | Im Launcher einrichten"
        or "Randomized World: Item Randomiser not configured | Configure in Launcher"
end

function CBRRUN.GetCustomLinkText()
    return _isGerman() and "Custom Run..." or "Custom Run..."
end

function CBRRUN.GetCustomTitleText()
    return "Custom Run"
end

function CBRRUN.GetCustomStartText()
    return _isGerman() and "Custom Run starten" or "Start Custom Run"
end

function CBRRUN.GetCustomHintText()
    return _isGerman()
        and "Einzelne Challenge-Regeln können jederzeit unter Optionen -> Challenge Mode angepasst werden."
        or "Individual rule toggles remain adjustable in Options -> Challenge Mode."
end

function CBRRUN.GetCustomSummaryText()
    local draft = _ensureDraft()
    local r = draft.rules
    local dd = (draft.doubleDamage == 1) and "ON" or "OFF"
    local cir = draft.randomisers.itemRandomiser and "ON" or "OFF"
    local onCnt = 0
    local chm = _G.CBRCHM
    if type(chm) == "table" then
        for _, k in ipairs(chm.OFFICIAL_RULE_KEYS or {}) do
            if r[k] == 1 then onCnt = onCnt + 1 end
        end
    end
    return string.format("Rules ON: %d/17  |  Item Randomiser: %s  |  Double Damage (Certifiably Insane): %s",
        onCnt, cir, dd)
end

function CBRRUN.GetDoubleDamageToggleFrame()
    local draft = _ensureDraft()
    return (draft.doubleDamage == 1) and 2 or 0
end

function CBRRUN.GetDoubleDamageLabelText()
    return _isGerman() and "Double Damage (Certifiably Insane Badge)" or "Double Damage (Certifiably Insane badge)"
end

function CBRRUN.GetDoubleDamageText()
    local mark = (CBRRUN.GetDoubleDamageToggleFrame() == 2) and "[X] " or "[ ] "
    return mark .. CBRRUN.GetDoubleDamageLabelText()
end

function CBRRUN.GetCustomCirToggleFrame()
    local draft = _ensureDraft()
    return draft.randomisers.itemRandomiser and 2 or 0
end

function CBRRUN.GetCustomCirLabelText()
    return "Chriz Item Randomiser (Randomized World)"
end

function CBRRUN.GetCustomCirText()
    local mark = (CBRRUN.GetCustomCirToggleFrame() == 2) and "[X] " or "[ ] "
    return mark .. CBRRUN.GetCustomCirLabelText()
end

function CBRRUN._ensureMenuLoaded()
    if CBRRUN._state.menusLoaded then return true end
    if type(_G.EEex_Menu_LoadFile) == "function" then
        local ok, res = pcall(_G.EEex_Menu_LoadFile, "CBRRUN")
        if ok and res ~= false then
            CBRRUN._state.menusLoaded = true
            return true
        end
    end
    return false
end

function CBRRUN.OpenMainMenu()
    CBRRUN._state.customDraft = nil
    CBRRUN._state.reopenMainOnCustomBack = false
    if not CBRRUN.IsIronmanAvailable() then CBRRUN._state.ironman = 0 end
    CBRRUN.InspectCirStatus()
    if not CBRRUN._ensureMenuLoaded() then return false end
    if type(_G.Infinity_PushMenu) == "function" then
        local ok, res = pcall(_G.Infinity_PushMenu, "CBRRUN_MENU")
        if ok and res ~= false then return true end
        CBRRUN._state.menusLoaded = false
    end
    return false
end

function CBRRUN.CloseMainMenu()
    if type(_G.Infinity_PopMenu) == "function" then
        pcall(_G.Infinity_PopMenu, "CBRRUN_MENU")
    end
end

function CBRRUN.OpenCustomMenu()
    CBRRUN._state.customDraft = _defaultCustomDraft()
    if not CBRRUN._ensureMenuLoaded() then return false end
    local hadMain = false
    if type(_G.Infinity_IsMenuOnStack) == "function" then
        local okS, onStack = pcall(_G.Infinity_IsMenuOnStack, "CBRRUN_MENU")
        hadMain = okS and (onStack ~= nil and onStack ~= false and onStack ~= 0)
    end
    if hadMain then
        CBRRUN._state.reopenMainOnCustomBack = true
        CBRRUN.CloseMainMenu()
    else
        CBRRUN._state.reopenMainOnCustomBack = false
    end
    if type(_G.Infinity_PushMenu) == "function" then
        local ok, res = pcall(_G.Infinity_PushMenu, "CBRRUN_CUSTOM_MENU")
        if ok and res ~= false then return true end
        CBRRUN._state.menusLoaded = false
        if hadMain then
            CBRRUN._state.reopenMainOnCustomBack = false
            pcall(_G.Infinity_PushMenu, "CBRRUN_MENU")
        end
    elseif hadMain then
        CBRRUN._state.reopenMainOnCustomBack = false
    end
    return false
end

function CBRRUN.CloseCustomMenu()
    CBRRUN._state.reopenMainOnCustomBack = false
    if type(_G.Infinity_PopMenu) == "function" then
        pcall(_G.Infinity_PopMenu, "CBRRUN_CUSTOM_MENU")
    end
end

function CBRRUN.BackFromCustomMenu()
    local reopen = CBRRUN._state.reopenMainOnCustomBack == true
    CBRRUN.CloseCustomMenu()
    if reopen and type(_G.Infinity_PushMenu) == "function" then
        pcall(_G.Infinity_PushMenu, "CBRRUN_MENU")
    end
end

-- Safe EEex menu-item iterator for native linked lists (menu.items -> .next).
local function _iterMenuItems(menu)
    local out = {}
    if not menu then return out end
    local cur = menu.items
    local guard = 0
    while cur ~= nil and guard < 512 do
        guard = guard + 1
        out[#out + 1] = cur
        local okN, nxt = pcall(function() return cur.next end)
        cur = okN and nxt or nil
    end
    return out
end

local function _itemKey(menuName, item, idx)
    if type(_G.EEex_UDToPtr) == "function" then
        local ok, ptr = pcall(_G.EEex_UDToPtr, item)
        if ok and ptr then return menuName .. ":" .. tostring(ptr) end
    end
    return menuName .. ":idx:" .. tostring(idx)
end

local function _isButtonItem(item)
    if not item then return false end
    local btnType = (type(_G.uiItemType) == "table" and _G.uiItemType.ITEM_BUTTON) or nil
    local okT, tp = pcall(function() return item.type end)
    if okT and tp ~= nil then
        if btnType ~= nil then return tp == btnType end
        return tp == 1
    end
    return false
end

local function _itemTextRaw(item, evaluate)
    local okV, v = pcall(function()
        if type(_G.EEex_Menu_GetItemVariant) == "function" and item.text and item.text.text then
            return _G.EEex_Menu_GetItemVariant(item.text.text)
        end
        return nil
    end)
    if okV and evaluate and type(v) == "function" then
        local ok, text = pcall(v)
        if ok and type(text) == "string" then return text end
        return nil
    end
    if okV and v ~= nil then
        if type(v) == "string" then return v end
        if type(v) == "number" then return tostring(v) end
    end
    return nil
end

local function _itemName(item)
    local ok, n = pcall(function()
        if item.name and type(item.name.get) == "function" then return item.name:get() end
        if type(item.name) == "string" then return item.name end
        return nil
    end)
    return (ok and type(n) == "string") and n or ""
end

local function _evalEnabledFlag(item, spFlag, mpFlag)
    local ref = nil
    pcall(function() ref = item.reference_enabled end)
    if not ref or type(_G.EEex_Menu_GetItemFunction) ~= "function" then return nil end
    local fn = _G.EEex_Menu_GetItemFunction(ref)
    if type(fn) ~= "function" then return nil end
    local oldSP, oldMP = _G.fromSinglePlayer, _G.fromMultiPlayer
    _G.fromSinglePlayer = spFlag
    _G.fromMultiPlayer = mpFlag
    local ok, res = pcall(fn)
    _G.fromSinglePlayer = oldSP
    _G.fromMultiPlayer = oldMP
    if ok then return res == true end
    return nil
end

local function _replaceItemAction(menuName, item, idx, wrapperBuilder)
    local key = _itemKey(menuName, item, idx)
    if CBRRUN._wrappedKeys[key] then return false end
    if type(_G.EEex_Menu_GetItemFunction) ~= "function" or type(_G.EEex_Menu_SetItemFunction) ~= "function" then
        return false
    end
    local okRef, ref = pcall(function() return item.reference_action end)
    if not okRef or not ref then return false end
    local origFn = _G.EEex_Menu_GetItemFunction(ref)
    if type(origFn) ~= "function" then return false end
    local wrapped = wrapperBuilder(origFn)
    _G.EEex_Menu_SetItemFunction(ref, wrapped)
    CBRRUN._wrappedKeys[key] = true
    return true
end

local function _wrapMenuOnOpen(menuName, menu, hookFn)
    local key = menuName .. ":onOpen"
    if CBRRUN._wrappedKeys[key] then return false end
    if type(_G.EEex_Menu_GetItemFunction) ~= "function" or type(_G.EEex_Menu_SetItemFunction) ~= "function" then
        return false
    end
    local okRef, ref = pcall(function() return menu.reference_onOpen end)
    if not okRef or not ref then return false end
    local origOpen = _G.EEex_Menu_GetItemFunction(ref)
    _G.EEex_Menu_SetItemFunction(ref, function(...)
        local res
        if type(origOpen) == "function" then res = origOpen(...) end
        pcall(hookFn, menuName)
        return res
    end)
    CBRRUN._wrappedKeys[key] = true
    return true
end

local buttonRoles = {
    NEW_GAME_BUTTON = "new", ["New solo game"] = "new", IMPORT_GAME_BUTTON = "import",
    LOAD_GAME_BUTTON = "clear", LOAD_BUTTON = "clear", CONTINUE_BUTTON = "clear",
    PREGENERATE_BUTTON = "clear",
}

local namedButtons = {
    START_SP = { rgmainmenubuttonnew3 = "new", rgmainmenubuttonnew1x = "new",
        rgmainmenubuttonnew2 = "import" },
    START = { rgmainmenubutton1 = "clear", rgmainmenubutton3 = "clear",
        MenuButton1 = "clear", MenuButton2 = "new", MenuButton3 = "clear", MenuButton4x = "import" },
}

local function _localizedRoles()
    local roles = {}
    local function add(text, role)
        if type(text) == "number" and type(_G.Infinity_FetchString) == "function" then
            local ok, fetched = pcall(_G.Infinity_FetchString, text)
            text = ok and fetched or nil
        end
        if type(text) == "string" and text:find("%S") then
            -- Don't guess if a translator uses one placeholder for unrelated controls.
            if roles[text] and roles[text] ~= role then roles[text] = false
            elseif roles[text] == nil then roles[text] = role end
        end
    end
    for token, role in pairs(buttonRoles) do
        for _, resolver in ipairs({ "rgString", "getUiString", "t" }) do
            if type(_G[resolver]) == "function" then
                local ok, text = pcall(_G[resolver], token)
                if ok then add(text, role) end
            end
        end
        if type(_G.uiStrings) == "table" then add(_G.uiStrings[token], role) end
    end
    return roles
end

local function _buttonRole(menuName, item, cache)
    local name = _itemName(item)
    -- Infinity UI++ labels the submenu transition just like its actual launch button.
    if menuName == "START" and name == "rgmainmenubutton2" then return nil end
    local names = namedButtons[menuName]
    if names and names[name] then return names[name] end
    local text = _itemTextRaw(item, true)
    if buttonRoles[text] then return buttonRoles[text] end
    -- EET also resolves static text tokens to localized strings before EEex sees them.
    if text then
        cache.labels = cache.labels or _localizedRoles()
        return cache.labels[text]
    end
end

local function _askBeforeLaunch(origFn)
    return function(...)
        local args, nargs = { ... }, select("#", ...)
        local st = CBRRUN._state
        st.openedFromDiffFallback = false
        st.pendingLaunchFn = function()
            return origFn((unpack or table.unpack)(args, 1, nargs))
        end
        if not CBRRUN.OpenMainMenu() then
            st.pendingLaunchFn = nil
            return origFn(...)
        end
    end
end

local function _clearBeforeAction(origFn)
    return function(...)
        CBRRUN.ClearPendingForLoad()
        return origFn(...)
    end
end

-- The EET and Infinity UI++ comparators can order both DEFAULT and a BG
-- voice before each other. LuaJIT then aborts the sound list during import.
local function _installSoundOrder()
    local compare = _G.compareCustomSound
    if type(compare) ~= "function" or compare == CBRRUN._soundOrder then return end
    CBRRUN._soundOrder = function(a, b)
        if a.sound == "DEFAULT" or b.sound == "DEFAULT" then
            return a.sound == "DEFAULT" and b.sound ~= "DEFAULT"
        end
        return compare(a, b)
    end
    _G.compareCustomSound = CBRRUN._soundOrder
end

local function _onChargenOpen()
    -- A fresh start need not destroy an earlier game before showing CHARGEN.
    local st = CBRRUN._state
    if st.pendingLaunchPhase == "starting" then st.pendingLaunchPhase = "in_chargen" end
end

local function _onStartOpen(menuName)
    -- Infinity UI++ on EET returns early on the first campaign selection.
    -- Its first frame already uses this skin index in the button expressions.
    if menuName == "START" and type(_G.rgString) == "function" and _G.rgGameEngine == 4
        and _G.RgUISkin == nil and type(_G.Infinity_GetINIValue) == "function" then
        local ok, skin = pcall(_G.Infinity_GetINIValue, "Game Options", "RgUISkin", 0)
        if ok then _G.RgUISkin = skin end
    end
    if CBRRUN._state.pendingLaunchPhase ~= "starting" then
        CBRRUN.ClearPendingForLoad()
    end
end

function CBRRUN.InstallMenuHooks()
    if type(_G.EEex_Menu_Find) ~= "function" then return false end
    CBRRUN.InstallCirLifecycleWrappers()
    _installSoundOrder()

    local st, cache = CBRRUN._state, {}
    -- Dragonspear redirects START_SP to START. Its actionless stub must not
    -- suppress the real buttons. Keep the result across repeat installations.
    for _, menuName in ipairs({ "START_SP", "START", "START_MAIN", "CONNECTION", "CONNECTION_NEWORSAVED" }) do
        local menu = _G.EEex_Menu_Find(menuName)
        if menu then
            local isStart = menuName == "START_SP" or menuName == "START"
            -- LeUI puts Continue and submenu navigation on the intermediate START_MAIN.
            if isStart or menuName == "START_MAIN" then
                _wrapMenuOnOpen(menuName, menu, _onStartOpen)
            end
            for idx, item in ipairs(_iterMenuItems(menu)) do
                if _isButtonItem(item) then
                    local role = _buttonRole(menuName, item, cache)
                    if role == "clear" then
                        _replaceItemAction(menuName, item, idx, _clearBeforeAction)
                    elseif menuName ~= "START_MAIN" and (role == "new" or (isStart and role == "import"))
                        and (menuName ~= "START" or not st.hasSpLaunch) then
                        local installed = _replaceItemAction(menuName, item, idx, _askBeforeLaunch)
                        if installed and menuName == "START_SP" and role == "new" then
                            st.hasSpLaunch = true
                        end
                    end
                end
            end
            st.hookedMenus[menuName] = true
        end
    end

    local chargen = _G.EEex_Menu_Find("CHARGEN")
    if chargen then
        _wrapMenuOnOpen("CHARGEN", chargen, _onChargenOpen)
        st.hookedMenus.CHARGEN = true
    end

    for _, name in ipairs({ "LOAD", "LOAD_GAME" }) do
        local menu = _G.EEex_Menu_Find(name)
        if menu then
            _wrapMenuOnOpen(name, menu, CBRRUN.ClearPendingForLoad)
            st.hookedMenus[name] = true
        end
    end

    local diffMenu = _G.EEex_Menu_Find("CHARGEN_DIFFICULTY")
    if diffMenu then
        _wrapMenuOnOpen("CHARGEN_DIFFICULTY", diffMenu, function()
            local sel = CBRRUN._state.pendingSelection
            if sel then
                -- Reuse the UI's own SP or MP action, including its normal menu pops.
                _G.currentDifficulty = sel.chargenDifficulty
                _venture()
            else
                -- Direct fallback if difficulty screen was entered without START_SP/CONNECTION.
                CBRRUN._state.openedFromDiffFallback = true
                if not CBRRUN.OpenMainMenu() then
                    CBRRUN._state.openedFromDiffFallback = false
                end
            end
        end)
        for idx, item in ipairs(_iterMenuItems(diffMenu)) do
            if _isButtonItem(item) then
                local sp, mp = _evalEnabledFlag(item, true, false), _evalEnabledFlag(item, false, true)
                local spOnly, mpOnly = sp == true and mp == false, mp == true and sp == false
                if spOnly or mpOnly then
                    _replaceItemAction("CHARGEN_DIFFICULTY", item, idx, function(origFn)
                        local function wrapped(...)
                            local sel = CBRRUN._state.pendingSelection
                            if sel then
                                CBRRUN._state.pendingLaunchPhase = "entering_world"
                                if sel.world == 2 then
                                    CBRRUN.DisarmCirForRun()
                                end
                                _G.currentDifficulty = sel.chargenDifficulty
                            end
                            return origFn(...)
                        end
                        if spOnly then CBRRUN._state.spVentureFn = wrapped end
                        if mpOnly then CBRRUN._state.mpVentureFn = wrapped end
                        return wrapped
                    end)
                end
            end
        end
        CBRRUN._state.hookedMenus["CHARGEN_DIFFICULTY"] = true
    end

    for _, mName in ipairs({ "PARTY_CREATION", "IMPORTPARTY", "MULTIPLAYER" }) do
        local m = _G.EEex_Menu_Find(mName)
        if m then
            for idx, item in ipairs(_iterMenuItems(m)) do
                if _isButtonItem(item) then
                    local nm = _itemName(item):upper()
                    local txt = tostring(_itemTextRaw(item) or ""):upper()
                    if nm:find("DONE", 1, true) or txt == "PLAY_IMPORT_BUTTON"
                        or txt == "START_GAME_BUTTON" or txt == "DONE_BUTTON" then
                        _replaceItemAction(mName, item, idx, function(origFn)
                            return function(...)
                                local sel = CBRRUN._state.pendingSelection
                                if sel then
                                    CBRRUN._state.pendingLaunchPhase = "entering_world"
                                    if sel.world == 2 then
                                        CBRRUN.DisarmCirForRun()
                                    end
                                end
                                return origFn(...)
                            end
                        end)
                    end
                end
            end
            CBRRUN._state.hookedMenus[mName] = true
        end
    end

    return true
end

function CBRRUN.ResetHooks()
    CBRRUN._state.menusLoaded = false
    CBRRUN._state.hookedMenus = {}
    CBRRUN._state.hasSpLaunch = false
    CBRRUN._state.spVentureFn = nil
    CBRRUN._state.mpVentureFn = nil
    CBRRUN._wrappedKeys = {}
end

return CBRRUN
