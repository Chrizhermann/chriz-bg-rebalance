-- Chriz Easy BG: Positive Run Certificate generator (HTML 1200x675 + JSON).
-- Self-contained SVG crest, zero external assets/URLs, zero shaming labels.
CBRCRT = CBRCRT or {}
CBRCRT.core = true
CBRCRT.core = true

CBRCRT._state = CBRCRT._state or {
    menuLoaded = false,
    lastCert = nil,
    pendingModal = nil,
    emitted = {},
    retryNotBefore = {},
    retryEpochAt = {},
    retryTickNotBefore = {},
    startupTxnChecked = {},
}

local function _nowEpoch()
    local irn = _G.CBRIRN
    if type(irn) == "table" and type(irn._clockOverride) == "function" then
        return tonumber(irn._clockOverride()) or 0
    end
    if type(os) == "table" and type(os.time) == "function" then
        return tonumber(os.time()) or 0
    end
    return 0
end

local function _curTick()
    if type(_G.CBRCHM) == "table" and type(_G.CBRCHM._getWorldTick) == "function" then
        local t = _G.CBRCHM._getWorldTick()
        if type(t) == "number" then return t end
    end
    return nil
end

local function _isCertBackedOff(key)
    local nb = CBRCRT._state.retryNotBefore and CBRCRT._state.retryNotBefore[key]
    if not nb or nb <= 0 then return false end
    local now = _nowEpoch()
    if now < nb then
        local at = CBRCRT._state.retryEpochAt and CBRCRT._state.retryEpochAt[key]
        local tkNb = CBRCRT._state.retryTickNotBefore and CBRCRT._state.retryTickNotBefore[key]
        local ct = _curTick()
        if at ~= nil and now == at and tkNb ~= nil and ct ~= nil and ct >= tkNb then
            return false
        end
        return true
    end
    return false
end

local function _markCertBackoff(key)
    local now = _nowEpoch()
    CBRCRT._state.retryNotBefore = CBRCRT._state.retryNotBefore or {}
    CBRCRT._state.retryEpochAt = CBRCRT._state.retryEpochAt or {}
    CBRCRT._state.retryTickNotBefore = CBRCRT._state.retryTickNotBefore or {}
    CBRCRT._state.retryNotBefore[key] = now + 30
    CBRCRT._state.retryEpochAt[key] = now
    local ct = _curTick()
    CBRCRT._state.retryTickNotBefore[key] = (ct ~= nil) and (ct + 450) or nil
end

local function _clearCertBackoff(key)
    if CBRCRT._state.retryNotBefore then CBRCRT._state.retryNotBefore[key] = nil end
    if CBRCRT._state.retryEpochAt then CBRCRT._state.retryEpochAt[key] = nil end
    if CBRCRT._state.retryTickNotBefore then CBRCRT._state.retryTickNotBefore[key] = nil end
end

local function _htmlEscape(s)
    s = tostring(s or "")
    s = s:gsub("&", "&amp;")
    s = s:gsub("<", "&lt;")
    s = s:gsub(">", "&gt;")
    s = s:gsub('"', "&quot;")
    s = s:gsub("'", "&#39;")
    return s
end

local function _isGerman()
    if type(_G.Infinity_GetINIString) ~= "function" then return false end
    local ok, lang = pcall(_G.Infinity_GetINIString, "Language", "Text", "")
    return ok and type(lang) == "string" and lang:lower():find("de_de", 1, true) ~= nil
end

local function _safeFilePart(s)
    s = tostring(s or "run"):gsub("[^A-Za-z0-9_%-]", "_")
    if s == "" then return "run" end
    return s
end

local function _tierTitle(tier, world, de)
    if tier == 1 then
        if world == 1 then
            return de and "Chriz Challenge — Uncharted" or "Chriz Challenge — Uncharted"
        end
        return de and "Chriz Challenge — Classic" or "Chriz Challenge — Classic"
    elseif tier == 2 then
        if world == 1 then
            return de and "Adventurer's Run — Uncharted" or "Adventurer's Run — Uncharted"
        end
        return de and "Adventurer's Run — Classic" or "Adventurer's Run — Classic"
    end
    return de and "Custom Run" or "Custom Run"
end

local function _tierName(tier)
    if tier == 1 then return "GOLD" end
    if tier == 2 then return "SILVER" end
    return "CUSTOM"
end

local function _worldName(world)
    return world == 1 and "Uncharted (Randomized)" or "Classic (Fixed World)"
end

local function _campaignLabel(campaign, de)
    local c = tostring(campaign or "RUN"):upper()
    if c == "BG1" then return "Baldur's Gate I" end
    if c == "SOD" then return "Siege of Dragonspear" end
    if c == "SOA" then return "Shadows of Amn" end
    if c == "TOB" then return "Throne of Bhaal" end
    return de and "Aktueller Stand" or "In-Progress Snapshot"
end

local function _partySnapshot()
    local names = {}
    local p1Name = "Charname"
    local chm = _G.CBRCHM
    local hasStrict = (type(chm) == "table" and type(chm._getStrictPlayer1) == "function")
    if type(chm) == "table" then
        local getter = hasStrict and chm._getStrictPlayer1 or chm._getPlayer1
        if type(getter) == "function" then
            local okP1, p1 = pcall(getter)
            if okP1 and p1 then
                local okN, n = pcall(function() return p1:getName() end)
                if okN and type(n) == "string" and n ~= "" then
                    p1Name = n
                end
            end
        end
    end
    if type(_G.EEex_Sprite_GetInPortrait) == "function" then
        for i = 0, 5 do
            local ok, sp = pcall(_G.EEex_Sprite_GetInPortrait, i)
            if ok and sp then
                local okN, n = pcall(function() return sp:getName() end)
                local nm = (okN and type(n) == "string" and n ~= "") and n or ("Companion " .. tostring(i + 1))
                names[#names + 1] = nm
                if not hasStrict and p1Name == "Charname" and i == 0 then p1Name = nm end
            end
        end
    end
    return p1Name, names
end

local function _readSeed()
    if type(_G.EEex_GameState_GetGlobalInt) == "function" then
        local ok, v = pcall(_G.EEex_GameState_GetGlobalInt, "flpr_seed")
        if ok and tonumber(v) and tonumber(v) ~= 0 then
            return tostring(tonumber(v))
        end
    end
    local flpr = _G.FLPR
    if type(flpr) == "table" and flpr.Announce then
        return tostring(flpr.Announce)
    end
    return nil
end

local function _getProfile()
    local chm = _G.CBRCHM
    if type(chm) == "table" and type(chm.GetRunProfile) == "function" then
        return chm.GetRunProfile()
    end
    return {
        runId = "manual",
        tier = 3,
        world = 2,
        ironman = 0,
        ddEligible = 0,
        deaths = 0,
        emergencyReloads = 0,
        consoleInterventions = 0,
        rules = {},
    }
end

local function _hasUnresolvedMarshal()
    local chm = _G.CBRCHM
    return type(chm) == "table"
        and type(chm._state) == "table"
        and type(chm._state.marshalCandidates) == "table"
        and #chm._state.marshalCandidates > 0
end

local function _isPlayer1Unresolved()
    if _hasUnresolvedMarshal() then return true end
    local chm = _G.CBRCHM
    return type(chm) == "table"
        and type(chm._isPlayer1Resolved) == "function"
        and not chm._isPlayer1Resolved()
end

local function _isUnchartedUnverified(p)
    if type(p) ~= "table" then return false end
    if (tonumber(p.world) == 1 or tonumber(p.requestedWorld) == 1) and p._sessionCirVerified ~= true then
        local chm = _G.CBRCHM
        if type(chm) == "table" and type(chm._verifyProfileCirNow) == "function" then
            pcall(chm._verifyProfileCirNow, p)
        end
    end
    if (tonumber(p.world) == 1 or tonumber(p.requestedWorld) == 1) and p._sessionCirVerified ~= true then
        return true
    end
    return false
end

local function _validateCertificatePair(dataTbl, htmlRaw, expectedRunId, expectedCamp)
    if type(dataTbl) ~= "table" or type(htmlRaw) ~= "string" or htmlRaw == "" then
        return false
    end
    if dataTbl.runId ~= expectedRunId or tostring(dataTbl.campaign or ""):upper() ~= expectedCamp then
        return false
    end
    local reqStr = { "campaignLabel", "tierName", "title", "worldLabel", "hero" }
    for _, k in ipairs(reqStr) do
        if type(dataTbl[k]) ~= "string" or dataTbl[k] == "" then return false end
    end
    local reqNum = { "tier", "world", "deaths", "emergencyReloads", "consoleInterventions" }
    for _, k in ipairs(reqNum) do
        if type(dataTbl[k]) ~= "number" or dataTbl[k] ~= dataTbl[k] then return false end
    end
    if type(dataTbl.badges) ~= "table" or type(dataTbl.rulesOn) ~= "table" or type(dataTbl.rulesOff) ~= "table" then
        return false
    end
    if not htmlRaw:find("<!DOCTYPE html>", 1, true) or not htmlRaw:find("</html>", 1, true) then
        return false
    end
    local expectedHtml = CBRCRT.RenderHtml(dataTbl)
    return htmlRaw == expectedHtml
end

function CBRCRT.BuildCertificateData(campaign, profileOverride, preVerifiedJournalOk)
    local p = profileOverride or _getProfile()
    local chm = _G.CBRCHM
    if type(chm) == "table" and type(chm.CheckExternalDifficultyDrift) == "function"
        and (profileOverride == nil or (type(chm._state) == "table" and profileOverride == chm._state.profile)) then
        pcall(chm.CheckExternalDifficultyDrift)
    end
    if type(chm) == "table" and type(chm.ReconcileProfileTier) == "function" then
        pcall(chm.ReconcileProfileTier, p)
    end
    local unresolved = _isPlayer1Unresolved()
        or p.unresolvedPlayer1 == true
        or p.marshalIdentityLost == true
        or p.runId == "pending"
        or p.runId == "unresolved"
    local unverifiedCir = _isUnchartedUnverified(p)
    local tier = tonumber(p.tier) or 3
    if unresolved or unverifiedCir then
        tier = 3
    end
    local world = unverifiedCir and 2 or (tonumber(p.world) or 2)
    local ironman = (tonumber(p.ironman) or 0) == 1
    -- Verify and refresh journal FIRST so deaths/reloads/console counts come from the exact same snapshot.
    local journalOk = true
    if preVerifiedJournalOk ~= nil then
        journalOk = (preVerifiedJournalOk == true)
    elseif ironman and type(_G.CBRIRN) == "table" and type(_G.CBRIRN.IsJournalVerified) == "function" then
        journalOk = _G.CBRIRN.IsJournalVerified(p) == true
    end
    local deaths = tonumber(p.deaths) or 0
    local reloads = tonumber(p.emergencyReloads) or 0
    local consoleCnt = tonumber(p.consoleInterventions) or 0
    local ddEligible = (tonumber(p.ddEligible) or 0) == 1
    local unbroken = (not unresolved) and (p.journalContinuityLost ~= true) and ((tonumber(p.manualSaveFallbackUsed) or 0) == 0)
        and ironman and journalOk and deaths == 0 and reloads == 0
    local de = _isGerman()
    local hero, party = _partySnapshot()
    local seed = (world == 1) and (_readSeed() or "default") or nil

    local rulesOn, rulesOff = {}, {}
    local allRuleKeys = (type(chm) == "table" and chm.OFFICIAL_RULE_KEYS) or {}
    local rulesTbl = p.rules or {}
    local masterEnabled = (rulesTbl.Enabled == nil) or ((tonumber(rulesTbl.Enabled) or 0) ~= 0)
    local isApplicableFn = (type(chm) == "table" and type(chm.IsRuleApplicable) == "function") and chm.IsRuleApplicable or nil
    local hasProviderFn = (type(chm) == "table" and type(chm.IsRuleProviderAvailable) == "function") and chm.IsRuleProviderAvailable or nil
    for _, key in ipairs(allRuleKeys) do
        local applicable = (isApplicableFn == nil) or (isApplicableFn(key) ~= false)
        if applicable then
            local provOk = (hasProviderFn == nil) or (hasProviderFn(key) == true)
            local static330 = (key == "StrictPotions" and type(_G.CBRCAP) == "table"
                and _G.CBRCAP.hasStaticStrictPotions330 == true and _G.CBRCAP.hasStrictPotionsHook ~= true)
            local on = static330 or (masterEnabled and ((tonumber(rulesTbl[key]) or 0) == 1) and provOk)
            if on then rulesOn[#rulesOn + 1] = key else rulesOff[#rulesOff + 1] = key end
        end
    end

    local badges = {}
    if unbroken then badges[#badges + 1] = "Unbroken" end
    if ddEligible then badges[#badges + 1] = "Certifiably Insane" end

    return {
        schema = 2,
        runId = tostring(p.runId or "run"),
        campaign = tostring(campaign or "RUN"):upper(),
        campaignLabel = _campaignLabel(campaign, de),
        tier = tier,
        tierName = _tierName(tier),
        title = _tierTitle(tier, world, de),
        world = world,
        worldLabel = _worldName(world),
        hero = hero,
        party = party,
        seed = seed,
        masterEnabled = masterEnabled,
        ironman = ironman,
        deaths = deaths,
        emergencyReloads = reloads,
        consoleInterventions = consoleCnt,
        unbroken = unbroken,
        certifiablyInsane = ddEligible,
        badges = badges,
        rulesOn = rulesOn,
        rulesOff = rulesOff,
        issuedAt = (type(os) == "table" and type(os.date) == "function") and os.date("!%Y-%m-%dT%H:%M:%SZ") or "",
    }
end

function CBRCRT.RenderHtml(data)
    local accent = "#c9a24b"
    local bgGlow = "#3d3015"
    if data.tier == 2 then
        accent = "#a9b7c6"
        bgGlow = "#25303b"
    elseif data.tier == 3 then
        accent = "#6f9f92"
        bgGlow = "#1b332d"
    end

    local badgeHtml = ""
    for _, b in ipairs(data.badges or {}) do
        badgeHtml = badgeHtml .. '<span class="badge">' .. _htmlEscape(b) .. '</span>'
    end
    local seedLine = ""
    if data.seed then
        seedLine = '<div class="meta"><strong>Seed:</strong> ' .. _htmlEscape(data.seed) .. '</div>'
    end
    local partyStr = table.concat(data.party or { data.hero }, ", ")
    local rulesSummary = ""
    if data.tier == 3 then
        rulesSummary = '<div class="rules"><div><strong>ON:</strong> ' .. _htmlEscape(table.concat(data.rulesOn or {}, ", "))
            .. '</div><div><strong>OFF:</strong> ' .. _htmlEscape(table.concat(data.rulesOff or {}, ", ")) .. '</div></div>'
    else
        rulesSummary = '<div class="rules"><strong>Rules Active:</strong> ' .. tostring(#(data.rulesOn or {})) .. ' / ' .. tostring(#(data.rulesOn or {}) + #(data.rulesOff or {})) .. '</div>'
    end

    local svgCrest = '<svg width="88" height="88" viewBox="0 0 88 88" xmlns="http://www.w3.org/2000/svg">'
        .. '<path d="M44 4 L78 18 L72 56 L44 82 L16 56 L10 18 Z" fill="' .. bgGlow .. '" stroke="' .. accent .. '" stroke-width="3"/>'
        .. '<path d="M44 16 L64 26 L60 52 L44 70 L28 52 L24 26 Z" fill="none" stroke="' .. accent .. '" stroke-width="1.5" opacity="0.7"/>'
        .. '<circle cx="44" cy="42" r="10" fill="' .. accent .. '"/></svg>'

    return '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"/>'
        .. '<title>' .. _htmlEscape(data.title) .. ' - ' .. _htmlEscape(data.campaignLabel) .. '</title>'
        .. '<style>'
        .. '*{box-sizing:border-box;margin:0;padding:0}'
        .. 'body{width:1200px;height:675px;overflow:hidden;font-family:Georgia,serif;background:#101216;color:#f3efe6;display:flex;align-items:center;justify-content:center}'
        .. '.card{width:1120px;height:595px;border:3px solid ' .. accent .. ';background:radial-gradient(circle at 50% 18%,' .. bgGlow .. ' 0%,#14171d 68%);padding:44px 56px;display:flex;flex-direction:column;justify-content:space-between;position:relative}'
        .. '.top{display:flex;justify-content:space-between;align-items:center}'
        .. '.eyebrow{letter-spacing:3px;text-transform:uppercase;color:' .. accent .. ';font-size:15px}'
        .. 'h1{font-size:46px;line-height:1.1;margin-top:10px;color:#fff7e6}'
        .. '.campaign{font-size:24px;color:' .. accent .. ';margin-top:8px}'
        .. '.hero{font-size:28px;margin-top:16px}'
        .. '.party{font-size:16px;color:#c9c3b5;margin-top:6px}'
        .. '.meta{font-size:16px;color:#e3dccb;margin-top:8px}'
        .. '.badges{display:flex;gap:12px;margin-top:14px;min-height:32px}'
        .. '.badge{padding:6px 14px;border:1.5px solid ' .. accent .. ';color:' .. accent .. ';font-size:14px;letter-spacing:1px;text-transform:uppercase;background:rgba(0,0,0,0.28)}'
        .. '.rules{font-size:13px;color:#cbc5b7;line-height:1.45;margin-top:14px;max-height:76px;overflow:hidden}'
        .. '.footer{display:flex;justify-content:space-between;align-items:center;border-top:1px solid rgba(255,255,255,0.16);padding-top:16px;font-size:14px;color:#bfb8a8}'
        .. '</style></head><body><div class="card">'
        .. '<div class="top"><div><div class="eyebrow">Chriz Easy BG &middot; ' .. _htmlEscape(data.tierName) .. '</div>'
        .. '<h1>' .. _htmlEscape(data.title) .. '</h1>'
        .. '<div class="campaign">' .. _htmlEscape(data.campaignLabel) .. '</div></div>'
        .. svgCrest .. '</div>'
        .. '<div><div class="hero">' .. _htmlEscape(data.hero) .. '</div>'
        .. '<div class="party">' .. _htmlEscape(partyStr) .. '</div>'
        .. seedLine
        .. '<div class="badges">' .. badgeHtml .. '</div>'
        .. rulesSummary .. '</div>'
        .. '<div class="footer">'
        .. '<span>Deaths: ' .. tostring(data.deaths)
        .. ' &nbsp;&middot;&nbsp; Emergency Backups: ' .. tostring(data.emergencyReloads)
        .. ' &nbsp;&middot;&nbsp; Console Interventions: ' .. tostring(data.consoleInterventions) .. '</span>'
        .. '<span>' .. _htmlEscape(data.issuedAt) .. ' &middot; ' .. _htmlEscape(data.runId) .. '</span>'
        .. '</div></div></body></html>'
end

function CBRCRT.GetCertificatesDir()
    local irn = _G.CBRIRN
    local root = type(irn) == "table" and type(irn.GetProfileRoot) == "function" and irn.GetProfileRoot() or nil
    if not root or root == "" then return nil end
    local sep = root:find("\\", 1, true) and "\\" or "/"
    return root .. sep .. "Certificates"
end

function CBRCRT.EmitCampaign(campaign, profileOverride, showModal)
    local p = profileOverride or _getProfile()
    local camp = tostring(campaign or "RUN"):upper()
    if _isPlayer1Unresolved()
        or p.unresolvedPlayer1 == true
        or p.runId == "pending"
        or p.runId == "unresolved" then
        return nil, "profile_unresolved"
    end
    if _isUnchartedUnverified(p) then
        return nil, "cir_verification_pending"
    end
    local key = tostring(p.runId or "run") .. ":" .. camp
    local irn = _G.CBRIRN
    local function _removeCertFile(path)
        if type(irn._removeFileOverride) == "function" then
            local ok, res = pcall(irn._removeFileOverride, path)
            if not ok or res == false then return false end
            if type(irn.ReadFileChecked) == "function" then
                local _, stAfter = irn.ReadFileChecked(path)
                return stAfter == "missing"
            end
            return true
        end
        if type(irn.RemoveFile) == "function" then
            local ok, res = pcall(irn.RemoveFile, path)
            return ok and res == true
        end
        return false
    end
    local htmlPath, jsonPath, txnPath = nil, nil, nil
    local function _readChecked(path)
        if type(irn.ReadFileChecked) == "function" then
            return irn.ReadFileChecked(path)
        end
        local d = (type(irn.ReadFile) == "function") and irn.ReadFile(path) or nil
        if type(d) == "string" then return d, "ok" end
        return nil, "missing"
    end
    local function _reconcileCertTxn(curTxnPath)
        local raw, rawSt = _readChecked(curTxnPath)
        if rawSt == "missing" then return true end
        if rawSt ~= "ok" or raw == "" then return false end
        local txn = (type(irn.DecodeJson) == "function") and irn.DecodeJson(raw) or nil
        if type(txn) ~= "table" or txn.runId ~= p.runId or tostring(txn.campaign or ""):upper() ~= camp then
            return false
        end
        if type(txn.hadPrevHtml) ~= "boolean" or type(txn.hadPrevJson) ~= "boolean" then
            return false
        end
        if type(txn.nextHtml) ~= "string" or txn.nextHtml == ""
            or type(txn.nextJson) ~= "string" or txn.nextJson == "" then
            return false
        end
        if (txn.hadPrevHtml == true and type(txn.prevHtml) ~= "string")
            or (txn.hadPrevJson == true and type(txn.prevJson) ~= "string") then
            return false
        end
        local curH, hSt = _readChecked(htmlPath)
        local curJ, jSt = _readChecked(jsonPath)
        if hSt == "read_error" or jSt == "read_error" then return false end
        if type(txn.nextHtml) == "string" and type(txn.nextJson) == "string"
            and curH == txn.nextHtml and curJ == txn.nextJson then
            return _removeCertFile(curTxnPath)
        end
        local okR = true
        if txn.hadPrevHtml == true then
            if curH ~= txn.prevHtml then
                if not irn.WriteFileAtomic(htmlPath, tostring(txn.prevHtml or "")) then okR = false end
            end
        elseif hSt == "ok" then
            if not _removeCertFile(htmlPath) then okR = false end
        end
        if txn.hadPrevJson == true then
            if curJ ~= txn.prevJson then
                if not irn.WriteFileAtomic(jsonPath, tostring(txn.prevJson or "")) then okR = false end
            end
        elseif jSt == "ok" then
            if not _removeCertFile(jsonPath) then okR = false end
        end
        if okR then
            return _removeCertFile(curTxnPath)
        end
        return false
    end

    local certDir = CBRCRT.GetCertificatesDir()
    if not certDir or type(irn) ~= "table" then
        _markCertBackoff(key)
        return nil, "certificates_dir_unavailable"
    end
    local sep = certDir:find("\\", 1, true) and "\\" or "/"
    if not irn._ensureDir(certDir) then
        _markCertBackoff(key)
        return nil, "mkdir_failed"
    end
    local base = certDir .. sep .. _safeFilePart(tostring(p.runId or "run")) .. "-" .. _safeFilePart(camp)
    htmlPath = base .. ".html"
    jsonPath = base .. ".json"
    txnPath = base .. ".cert_txn.json"

    if showModal == "cleanup_only" then
        local cleaned = false
        if type(irn.WithRunLock) == "function" then
            local lockOk = irn.WithRunLock(tostring(p.runId or "run"), function()
                cleaned = _reconcileCertTxn(txnPath)
                return true
            end)
            cleaned = (lockOk and cleaned == true)
        else
            cleaned = _reconcileCertTxn(txnPath)
        end
        CBRCRT._state.pendingTxnCleanup = CBRCRT._state.pendingTxnCleanup or {}
        if cleaned then
            CBRCRT._state.pendingTxnCleanup[key] = nil
            _clearCertBackoff(key)
        else
            CBRCRT._state.pendingTxnCleanup[key] = true
            _markCertBackoff(key)
        end
        return nil, cleaned and "cleaned" or "write_failed"
    end

    local function _publishLocked()
        if not _reconcileCertTxn(txnPath) then
            _markCertBackoff(key)
            return nil, "write_failed", false
        end
        local preVerifiedJournalOk = nil
        if (tonumber(p.ironman) or 0) == 1 and type(irn.IsJournalVerified) == "function" then
            -- Evaluate/sync initial load decision BEFORE flushing expired leases so rollback + expired lease count once.
            local verified = (irn.IsJournalVerified(p) == true)
            if not verified then
                local inBackoff = (type(irn.IsInRetryBackoff) == "function") and irn.IsInRetryBackoff() or false
                if not inBackoff and type(irn.SyncOnLoad) == "function" then
                    local okSync, synced = pcall(irn.SyncOnLoad, p)
                    if okSync and synced ~= nil then
                        if type(irn.FlushExpiredCombatLeases) == "function" then
                            pcall(irn.FlushExpiredCombatLeases, p)
                        end
                        verified = (irn.IsJournalVerified(p) == true)
                    end
                elseif not inBackoff and type(irn.FlushExpiredCombatLeases) == "function" then
                    pcall(irn.FlushExpiredCombatLeases, p)
                    verified = (irn.IsJournalVerified(p) == true)
                end
            end
            if not verified then
                _markCertBackoff(key)
                return nil, "journal_unavailable", false
            end
            preVerifiedJournalOk = true
        end
        local builtData = CBRCRT.BuildCertificateData(camp, p, preVerifiedJournalOk)
        key = builtData.runId .. ":" .. camp

        -- Never overwrite a complete, valid milestone certificate (e.g. Gold) with a later
        -- degraded profile when an earlier MarkCampaignEmitted journal write had failed transiently.
        local prevJsonRaw, prevJsonSt = _readChecked(jsonPath)
        local prevHtmlRaw, prevHtmlSt = _readChecked(htmlPath)
        if prevJsonSt == "read_error" or prevHtmlSt == "read_error" then
            _markCertBackoff(key)
            return nil, "write_failed", false
        end
        if camp ~= "SNAPSHOT" and type(irn.DecodeJson) == "function" then
            local existingData = (type(prevJsonRaw) == "string" and prevJsonRaw ~= "") and irn.DecodeJson(prevJsonRaw) or nil
            if _validateCertificatePair(existingData, prevHtmlRaw, builtData.runId, camp) then
                p.emittedCampaigns = type(p.emittedCampaigns) == "table" and p.emittedCampaigns or {}
                p.emittedCampaigns[camp] = true
                local persistedOk = true
                if type(irn.MarkCampaignEmitted) == "function" then
                    local okM, resM = pcall(irn.MarkCampaignEmitted, p, camp)
                    if (tonumber(p.ironman) or 0) == 1 then
                        persistedOk = (okM and resM == true)
                    end
                end
                if persistedOk then
                    if CBRCRT._state.pendingTxnCleanup then
                        CBRCRT._state.pendingTxnCleanup[key] = nil
                    end
                    _clearCertBackoff(key)
                    CBRCRT._state.emitted[key] = true
                else
                    _markCertBackoff(key)
                end
                existingData.htmlPath = htmlPath
                existingData.jsonPath = jsonPath
                CBRCRT._state.lastCert = existingData
                return existingData, nil, true
            end
        end
        local newHtml = CBRCRT.RenderHtml(builtData)
        local newJson = irn.EncodeJson(builtData)
        local txnOk = irn.WriteFileAtomic(txnPath, irn.EncodeJson({
            runId = builtData.runId,
            campaign = camp,
            hadPrevHtml = (type(prevHtmlRaw) == "string"),
            prevHtml = (type(prevHtmlRaw) == "string") and prevHtmlRaw or "",
            hadPrevJson = (type(prevJsonRaw) == "string"),
            prevJson = (type(prevJsonRaw) == "string") and prevJsonRaw or "",
            nextHtml = newHtml,
            nextJson = newJson,
        }))
        if not txnOk then
            _markCertBackoff(key)
            return nil, "write_failed", false
        end
        local okH = irn.WriteFileAtomic(htmlPath, newHtml)
        local okJ = okH and irn.WriteFileAtomic(jsonPath, newJson)
        if not (okH and okJ) then
            -- Restore previous generation (or remove orphan single file) so HTML and JSON never diverge (R14/P2-08).
            local rbOk = true
            if okH then
                if type(prevHtmlRaw) == "string" then
                    if not irn.WriteFileAtomic(htmlPath, prevHtmlRaw) then rbOk = false end
                elseif not _removeCertFile(htmlPath) then
                    rbOk = false
                end
            end
            if okJ then
                if type(prevJsonRaw) == "string" then
                    if not irn.WriteFileAtomic(jsonPath, prevJsonRaw) then rbOk = false end
                elseif not _removeCertFile(jsonPath) then
                    rbOk = false
                end
            end
            if rbOk then
                _removeCertFile(txnPath)
            end
            _markCertBackoff(key)
            return nil, "write_failed", false
        end
        local txnCleaned = _removeCertFile(txnPath)
        return builtData, nil, false, txnCleaned
    end

    local pubData, pubErr, reused, txnCleaned = nil, nil, false, true
    if type(irn.WithRunLock) == "function" then
        local lockRes, lErr
        lockRes, lErr = irn.WithRunLock(tostring(p.runId or "run"), function()
            pubData, pubErr, reused, txnCleaned = _publishLocked()
            return true
        end)
        if not lockRes then
            _markCertBackoff(key)
            return nil, lErr or "lock_busy"
        end
    else
        pubData, pubErr, reused, txnCleaned = _publishLocked()
    end
    if not pubData then
        return nil, pubErr or "write_failed"
    end
    if reused then
        if showModal then
            if camp == "TOB" then
                CBRCRT._state.pendingModal = pubData
            else
                CBRCRT.ShowCertificateModal(pubData)
            end
        end
        return pubData
    end

    local data = pubData
    data.htmlPath = htmlPath
    data.jsonPath = jsonPath
    CBRCRT._state.lastCert = data
    if camp ~= "SNAPSHOT" then
        p.emittedCampaigns = type(p.emittedCampaigns) == "table" and p.emittedCampaigns or {}
        p.emittedCampaigns[camp] = true
        local persistedOk = true
        if type(irn.MarkCampaignEmitted) == "function" then
            local okM, resM = pcall(irn.MarkCampaignEmitted, p, camp)
            if (tonumber(p.ironman) or 0) == 1 then
                persistedOk = (okM and resM == true)
            end
        end
        CBRCRT._state.pendingTxnCleanup = CBRCRT._state.pendingTxnCleanup or {}
        if txnCleaned ~= false then
            CBRCRT._state.pendingTxnCleanup[key] = nil
        else
            CBRCRT._state.pendingTxnCleanup[key] = true
        end
        if persistedOk and txnCleaned ~= false then
            _clearCertBackoff(key)
            CBRCRT._state.emitted[key] = true
        else
            _markCertBackoff(key)
        end
    elseif txnCleaned ~= false then
        if CBRCRT._state.pendingTxnCleanup then
            CBRCRT._state.pendingTxnCleanup[key] = nil
        end
        _clearCertBackoff(key)
        CBRCRT._state.emitted[key] = true
    else
        CBRCRT._state.pendingTxnCleanup = CBRCRT._state.pendingTxnCleanup or {}
        CBRCRT._state.pendingTxnCleanup[key] = true
        _markCertBackoff(key)
    end

    if showModal then
        if camp == "TOB" then
            CBRCRT._state.pendingModal = data
        else
            CBRCRT.ShowCertificateModal(data)
        end
    end
    return data
end

function CBRCRT.EmitCurrent()
    local data, err = CBRCRT.EmitCampaign("SNAPSHOT", nil, true)
    if not data then
        if type(_G.CBRCHM) == "table" and type(_G.CBRCHM._notify) == "function" then
            _G.CBRCHM._notify("cert_export_err", "Could not save run certificate (" .. tostring(err or "io_error") .. ").")
        end
        return nil, err
    end
    if type(_G.CBRCHM) == "table" and type(_G.CBRCHM._notify) == "function" then
        _G.CBRCHM._notify("cert_export", "Run certificate saved to Certificates folder.")
    end
    return data
end

function CBRCRT.GetModalTitle()
    local d = CBRCRT._state.lastCert
    if not d then return "Run Certificate" end
    return d.title .. " — " .. d.campaignLabel
end

function CBRCRT.GetModalBody()
    local d = CBRCRT._state.lastCert
    if not d then return "" end
    local badges = type(d.badges) == "table" and d.badges or {}
    local lines = {
        tostring(d.hero or "Charname") .. " (" .. tostring(d.tierName or "Run") .. ")",
        "World: " .. tostring(d.worldLabel or "Standard"),
    }
    if d.seed then lines[#lines + 1] = "Seed: " .. tostring(d.seed) end
    if #badges > 0 then lines[#lines + 1] = "Badges: " .. table.concat(badges, ", ") end
    lines[#lines + 1] = string.format("Deaths: %d  |  Emergency Backups: %d  |  Console Interventions: %d",
        tonumber(d.deaths) or 0, tonumber(d.emergencyReloads) or 0, tonumber(d.consoleInterventions) or 0)
    if d.htmlPath then lines[#lines + 1] = "Saved: " .. tostring(d.htmlPath) end
    return table.concat(lines, "\n")
end

function CBRCRT._ensureMenuLoaded()
    if CBRCRT._state.menuLoaded then return true end
    if type(_G.EEex_Menu_LoadFile) == "function" then
        local ok, res = pcall(_G.EEex_Menu_LoadFile, "CBRCRT")
        if ok and res ~= false then
            CBRCRT._state.menuLoaded = true
            return true
        end
    end
    return false
end

function CBRCRT.ShowCertificateModal(data)
    if data then CBRCRT._state.lastCert = data end
    if not CBRCRT._ensureMenuLoaded() then return false end
    if type(_G.Infinity_PushMenu) == "function" then
        local ok, res = pcall(_G.Infinity_PushMenu, "CBRCRT_MENU")
        if ok and res ~= false then return true end
        CBRCRT._state.menuLoaded = false
    end
    return false
end

function CBRCRT.CloseModal()
    if type(_G.Infinity_PopMenu) == "function" then
        pcall(_G.Infinity_PopMenu, "CBRCRT_MENU")
    end
end

function CBRCRT.FlushPendingModal()
    local pending = CBRCRT._state.pendingModal
    if not pending then return false end
    local shown = CBRCRT.ShowCertificateModal(pending)
    if shown then
        CBRCRT._state.pendingModal = nil
    end
    return shown
end

-- Snapshot skipped campaigns at the very start of a run so direct SoD/SoA/ToB starts
-- never earn certificates for campaigns that were not played.
function CBRCRT.InitCampaignEligibility(profile)
    if type(profile) ~= "table" then return end
    if type(profile.skippedCampaigns) == "table" then return end
    local skipped = {}
    local gInt = function(name)
        if type(_G.EEex_GameState_GetGlobalInt) ~= "function" then return 0 end
        local ok, v = pcall(_G.EEex_GameState_GetGlobalInt, name)
        return ok and (tonumber(v) or 0) or 0
    end
    local startArea = ""
    local chm = _G.CBRCHM
    if type(chm) == "table" and type(chm._getPlayer1) == "function" then
        local okA, ar = pcall(function()
            local p1 = chm._getPlayer1()
            return p1 and p1.m_pArea and p1.m_pArea.m_resref and p1.m_pArea.m_resref:get()
        end)
        if okA and type(ar) == "string" then startArea = ar:upper() end
    end
    local eobg1 = gInt("ENDOFBG1")
    local chapter = gInt("CHAPTER")
    local newSod = gInt("NEWGAME_SOD")
    local ewSoa = gInt("CBM_EWP_SOA")
    local ewTob = gInt("CBM_EWP_TOB")
    local sodSkipChoice = gInt("CSR_SKIP_CHOICE")
    local sodSkipped = (gInt("CSR_SOD_SKIPPED") >= 1) or (sodSkipChoice == 1) or (sodSkipChoice == 3)
    -- Defer initializing skippedCampaigns until area and campaign globals are actually populated (R13).
    if startArea == "" and eobg1 == 0 and newSod == 0 and ewSoa == 0 and ewTob == 0 and not sodSkipped then
        return
    end
    if eobg1 >= 1 or newSod >= 1 or startArea:match("^BD") or startArea == "AR0602" or startArea == "AR4000" then
        skipped.BG1 = true
    end
    if eobg1 >= 2 or chapter >= 13 or ewSoa >= 1 or sodSkipped or startArea == "AR0602" or startArea == "AR4000" then
        skipped.SOD = true
    end
    if ewTob >= 1 or startArea == "AR4000" or gInt("DEFEATEDJON") >= 2 then
        skipped.SOA = true
    end
    profile.skippedCampaigns = skipped
end

function CBRCRT.CheckMilestones(profile)
    if type(profile) ~= "table" or not profile.runId then return end
    if type(_G.EEex_GameState_GetGlobalInt) ~= "function" then return end
    -- Hold milestone awards until Uncharted CIR capture verification completes.
    if _isUnchartedUnverified(profile) then
        return
    end
    if type(profile.skippedCampaigns) ~= "table" then
        CBRCRT.InitCampaignEligibility(profile)
    end
    local skipped = profile.skippedCampaigns or {}
    local emitted = profile.emittedCampaigns or {}
    profile.earnedCampaigns = type(profile.earnedCampaigns) == "table" and profile.earnedCampaigns or {}
    local earned = profile.earnedCampaigns
    local function gInt(name)
        local ok, v = pcall(_G.EEex_GameState_GetGlobalInt, name)
        return ok and (tonumber(v) or 0) or 0
    end
    local curArea = ""
    local chm = _G.CBRCHM
    if type(chm) == "table" and type(chm._getPlayer1) == "function" then
        local okA, ar = pcall(function()
            local p1 = chm._getPlayer1()
            return p1 and p1.m_pArea and p1.m_pArea.m_resref and p1.m_pArea.m_resref:get()
        end)
        if okA and type(ar) == "string" then curArea = ar:upper() end
    end
    if curArea:match("^BD") then
        profile.sawSodArea = true
    end
    if gInt("NEWGAME_SOD") >= 1 then
        skipped.BG1 = true
        earned.BG1 = nil
    end
    -- Latch earned milestones BEFORE disk I/O so transitioning into SoA while storage
    -- is temporarily failing never cancels a pending SoD award.
    if gInt("ENDOFBG1") >= 1 and not skipped.BG1 then earned.BG1 = true end
    local sodSkipChoice = gInt("CSR_SKIP_CHOICE")
    local sodSkipped = (gInt("CSR_SOD_SKIPPED") >= 1) or (sodSkipChoice == 1) or (sodSkipChoice == 3)
    if sodSkipped then
        skipped.SOD = true
        earned.SOD = nil
    end
    local playedSod = (gInt("CBM_EWP_SOD") >= 1) or (gInt("BD_PLOT") > 0) or (profile.sawSodArea == true) or curArea:match("^BD") ~= nil
    if gInt("CHAPTER") >= 13 and not sodSkipped and not skipped.SOD and playedSod and gInt("CBM_EWP_SOA") == 0 and gInt("CBM_EWP_TOB") == 0 then
        earned.SOD = true
    end
    if gInt("DEFEATEDJON") >= 2 and not skipped.SOA then earned.SOA = true end
    if gInt("CEBG_TOB_COMPLETE") >= 1 and not skipped.TOB then earned.TOB = true end

    -- On first check for a run in this Lua session, discover any leftover .cert_txn.json markers
    -- left by an earlier marker-removal failure so cleanup resumes even after restart (incl. SNAPSHOT).
    CBRCRT._state.startupTxnChecked = CBRCRT._state.startupTxnChecked or {}
    if not CBRCRT._state.startupTxnChecked[profile.runId] then
        local certDir = CBRCRT.GetCertificatesDir()
        local irn = _G.CBRIRN
        if certDir and type(irn) == "table" then
            local sep = certDir:find("\\", 1, true) and "\\" or "/"
            CBRCRT._state.pendingTxnCleanup = CBRCRT._state.pendingTxnCleanup or {}
            for _, c in ipairs({ "BG1", "SOD", "SOA", "TOB", "SNAPSHOT" }) do
                local tp = certDir .. sep .. _safeFilePart(tostring(profile.runId)) .. "-" .. _safeFilePart(c) .. ".cert_txn.json"
                local _, tst
                if type(irn.ReadFileChecked) == "function" then
                    _, tst = irn.ReadFileChecked(tp)
                elseif type(irn.ReadFile) == "function" then
                    local d = irn.ReadFile(tp)
                    tst = (type(d) == "string") and "ok" or "missing"
                end
                if tst ~= nil and tst ~= "missing" then
                    CBRCRT._state.pendingTxnCleanup[profile.runId .. ":" .. c] = true
                end
            end
            CBRCRT._state.startupTxnChecked[profile.runId] = true
        end
    end

    local function tryEmit(camp)
        local key = profile.runId .. ":" .. camp
        local needsCleanup = (CBRCRT._state.pendingTxnCleanup and CBRCRT._state.pendingTxnCleanup[key] == true)
        if needsCleanup then
            if _isCertBackedOff(key) then
                return
            end
            CBRCRT.EmitCampaign(camp, profile, "cleanup_only")
            if CBRCRT._state.pendingTxnCleanup and CBRCRT._state.pendingTxnCleanup[key] == true then
                return
            end
        end
        if camp == "SNAPSHOT" then return end
        if not earned[camp] or skipped[camp] or emitted[camp] then return end
        if CBRCRT._state.emitted[key] or _isCertBackedOff(key) then return end
        CBRCRT.EmitCampaign(camp, profile, true)
    end
    for _, camp in ipairs({ "BG1", "SOD", "SOA", "TOB", "SNAPSHOT" }) do
        tryEmit(camp)
    end
end

return CBRCRT
