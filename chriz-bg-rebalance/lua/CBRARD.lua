-- Chriz Easy BG: Challenge Mode Rule #24 verified trilogy data (Component 372).
-- Every area code, trigger name, and trigger type below is verified against the
-- EET 2.7.3.0 reference snapshot (and tested offline against ARE binaries).

CBRARD = CBRARD or {}
CBRARD.loaded = true

-- Optional install-time flag: set to true only on standalone BG:EE / SoD
-- (never on BG2:EE or EET, where ARxxxx codes belong to BG2 and would collide).
CBRARD.BGEE_ONLY = CBRARD.BGEE_ONLY or false

-- Areas that must never have travel flags altered (e.g., Spellhold dream AR0028,
-- Copper Coronet AR0406 with neutral Firkraag, SoD mass battles / infiltrations).
CBRARD.NEVER_TOUCH_AREAS = {
    AR0028 = true,
    AR0406 = true,
    BD0120 = true,
    BD1000 = true,
    BD2000 = true,
    BD2100 = true,
    BD3000 = true,
    BD4000 = true,
    BD4100 = true,
    BD4300 = true,
    BD5000 = true,
    BD5100 = true,
    BD5200 = true,
}

-- Peaceful town / city / camp destinations where native NPC pursuit (0x200) must
-- always remain blocked so combat enemies never chase into civilian hubs.
CBRARD.PEACEFUL_HUB_DESTS = {
    -- BG1 cities & hubs (EET BG* and standalone BG:EE AR* mapped dynamically)
    BG0100 = true, BG0200 = true, BG0300 = true, BG0600 = true, BG0700 = true,
    BG0800 = true, BG1000 = true, BG1100 = true, BG1200 = true, BG1300 = true,
    BG2300 = true, BG2600 = true, BG3300 = true, BG4800 = true,
    -- SoD hubs & camps
    BD0010 = true, BD0020 = true, BD0030 = true, BD0040 = true, BD0050 = true,
    BD0101 = true, BD1000 = true, BD2000 = true, BD2100 = true, BD3000 = true,
    -- BG2 / ToB cities & hubs
    AR0020 = true, AR0021 = true, AR0300 = true, AR0400 = true, AR0500 = true,
    AR0700 = true, AR0800 = true, AR0900 = true, AR1000 = true, AR1100 = true,
    AR1600 = true, AR2000 = true, AR2200 = true, AR5000 = true, AR5500 = true,
}

-- Helper entry builders:
--   string            -> triggerType == 2 (normal travel trigger)
--   { name, type=1 }  -> explicit script portal trigger (e.g. Watcher's Keep / Odamaron)

-- BG1 Boss Arenas (stored under canonical EET BG* keys; mapped to AR* only when BGEE_ONLY == true).
CBRARD.BG1_BOSS_ARENAS = {
    BG5405 = { "DOOR5404" },                                        -- Mulahey (Nashkel Mines)
    BG1901 = { "DOOR1900" },                                        -- Bandit Camp Tent (Venkt/Raemon)
    BG2101 = { "DOOR2100" },                                        -- Centeol Spider Lair
    BG1803 = { "DOOR1801", "DOOR1802" },                            -- Davaeorn (Cloakwood Mines)
    BG0615 = { "DOOR0614", "DOOR0621" },                            -- Iron Throne 5F (Zhalimar)
    BG1009 = { "DOOR1008", "DOOR1010" },                            -- Ice Island (Andris)
    BG1010 = { "DOOR1008", "DOOR1009" },                            -- Ice Island (Dezkiel)
    BG1504 = { "DOOR1503" },                                        -- Balduran's Ship Top (Karoug)
    BG0506 = { "DOOR0514" },                                        -- Durlag's Tower Chessboard
    BG0516 = { "DOOR0514" },                                        -- Durlag's Tower Demon Knight
    BG1002 = { "DOOR1003" },                                        -- Ulgoth's Beard Cult Basement (Aec'Letec)
    BG5506 = { "DOOR2619", "DOOR2626" },                            -- Candlekeep Catacombs (Prat)
    BG0125 = { "DOOR0123" },                                        -- Temple of Bhaal (Sarevok)
    BG0108 = { "DOOR0200", "DOOR0109A", "DOOR0109B", "DOOR0111" },  -- Ducal Palace Coronation
}

-- Siege of Dragonspear Boss Arenas (same BD* keys on SoD and EET).
CBRARD.SOD_BOSS_ARENAS = {
    BD1200 = { "TRANBD1100" },                                      -- Coldhearth Lich (Korkorran)
    BD7110 = { "TRANBD7100" },                                      -- Troll Claw Cave (Shamaness)
    BD7210 = { "TRAN_BD7200", "TRANBD7220" },                       -- Wyrm Cave (Morentherene)
    BD7230 = { "TRANBD7220" },                                      -- Temple of Cyric (Akanna / Shadow Aspect)
    BD5110 = { "TRANBD5100" },                                      -- Underground River Dark Ritual
    BD5300 = { "TRANBD5100" },                                      -- Kanaglym (Kherriun)
}

-- BG2 SoA & ToB Boss Arenas (AR* keys on BG2:EE and EET).
CBRARD.BG2_BOSS_ARENAS = {
    -- Athkatla & Underdark Liches
    AR0082 = { "TRAN0021" },                                        -- Crooked Crane Secret Lich
    AR0331 = { "TRAN0330" },                                        -- Docks Tomb (Kangaxx)
    AR0528 = { "TRAN0527" },                                        -- Gate District Secret Room (Daystar Lich)
    AR0206 = { "TRAN0201A", "TRAN0201B" },                          -- Temple Sewers Crypt (Shade Lich)
    AR2207 = { "TRAN2200" },                                        -- Ust Natha Tower (Deirex)

    -- SoA Major Bosses & Stronghold / Quest Arenas
    AR0205 = { "TRAN0201", "TRAN0202" },                            -- Unseeing Eye Beholders
    AR0410 = { "TRAN0412B", "TRAN0419", "TRAN0420" },               -- Planar Sphere (Lavok)
    AR0414 = { "EXIT0414" },                                        -- Planar Sphere (Tanar'ri Demon Heart)
    AR0705 = { "TRAN0701", "TRAN0500" },                            -- Mekrath's Lair
    AR0804 = { "TRAN0801", "TRAN0808" },                            -- Pai'Na's Spider Lair
    AR0808 = { "TRAN0800", "TRAN0802", "TRAN0804", "TRAN0809" },    -- Bodhi's Lair Chapter 6 Hall
    AR0809 = { "TRAN0808" },                                        -- Bodhi's Inner Sanctum
    AR0907 = { "TRAN0906A", "TRAN0906B" },                          -- Guarded Compound Upstairs (Sion/Koshi)
    AR1203 = { "TRAN1202" },                                        -- Firkraag's Lair
    AR1301 = { "TRAN1303" },                                        -- De'Arnise Keep Cellar (TorGal)
    AR1402 = { "TRAN1400", "TRAN1401", "TRAN1404" },                -- Shadow Dragon (Thaxll'ssillyia)
    AR1512 = { "DOOR1513", "DOOR1513A", "DOOR1514" },               -- Spellhold Bodhi Ambush
    AR2101 = { "EXIT2100" },                                        -- Underdark Beholder Hive (Elder Orb)
    AR2400 = { "TRAN2100" },                                        -- Underdark Mind Flayer Lair (Elder Brain)
    AR2806 = { "TRAN2805" },                                        -- Tree of Life (Jon Irenicus)
    AR2807 = { "TRAN2800" },                                        -- Suldanessellar (Nizidramanii'yt)
    AR2808 = { "TRAN2800" },                                        -- Temple of Rillifane (Balor)
    AR2901 = { "TRAN2900" },                                        -- Hell Trial: Fear
    AR2902 = { "TRAN2900" },                                        -- Hell Trial: Pride
    AR2903 = { "TRAN2900" },                                        -- Hell Trial: Greed
    AR2904 = { "TRAN2900" },                                        -- Hell Trial: Selfishness
    AR2905 = { "TRAN2900" },                                        -- Hell Trial: Wrath (Wraith Sarevok)

    -- Watcher's Keep Bosses (Type 2 + Type 1 script portals)
    AR3027 = { "TRAN3022" },                                        -- Watcher's Keep Demi-Lich
    AR3024 = { "TRAN3019" },                                        -- Watcher's Keep Green Dragon
    AR3021 = { "TRAN3017" },                                        -- Watcher's Keep Illithids
    AR3015 = {
        { name = "TRAN3014", type = 1 },
        { name = "TRAN3016", type = 1 },
    },                                                              -- Watcher's Keep (Aesgareth)
    AR3020 = {
        { name = "TRAN3000", type = 1 },
        { name = "TRAN3019", type = 1 },
    },                                                              -- Watcher's Keep (Demogorgon)

    -- ToB Main Path Bosses
    AR5002 = { "TRAN5000", "TRAN5001" },                            -- Gromnir Il-Khan
    AR5006 = { "TRAN5000", "TRAN5007" },                            -- Saradush Vampire Cellar
    AR5007 = { "TRAN5001", "TRAN5006", "TRAN5013" },                -- Saradush Prison (Kiser Jhaeri)
    AR5204 = { "TRAN5201" },                                        -- Fire Giant Temple (Imix / Brimstone)
    AR6003 = { "TRAN6001" },                                        -- Abazigal's Lair (Iycanth / Beholders)
    AR6004 = { "TRAN6001", "TRAN6005" },                            -- Abazigal's Lair (Fll'Yissetat)
    AR6005 = { "TRAN6004" },                                        -- Abazigal & Tamah
    AR6012 = { "TRAN6001" },                                        -- Anadramatis (Yellow Dragon)
    AR6105 = { "TRAN6104", "TRAN6106" },                            -- Sendai's Enclave (Diaytha / Ogremoch)
    AR6108 = { "TRAN6100", "TRAN6107" },                            -- Sendai's Sanctum
    AR6110 = {
        { name = "TRAN6104", type = 1 },
    },                                                              -- Sendai's Enclave (Odamaron Lich)
}

-- Core Dungeons: 1-round (90 ticks) combat exit lock from enemy contact / combat / offensive action.
-- `allType2 = true` locks all travel triggers (type 2) in the area; optional `portals` adds type 1 script portals.
CBRARD.BG1_CORE_DUNGEONS = {
    BG0511 = { allType2 = true }, -- Durlag's Tower Basement 1
    BG0512 = { allType2 = true }, -- Durlag's Tower Basement 2
    BG0513 = { allType2 = true }, -- Durlag's Tower Basement 3
    BG0514 = { allType2 = true }, -- Durlag's Tower Basement 4
    BG1801 = { allType2 = true }, -- Cloakwood Mines Level 1
    BG1802 = { allType2 = true }, -- Cloakwood Mines Level 3
    BG1804 = { allType2 = true }, -- Cloakwood Mines Level 2
    BG2615 = { allType2 = true }, -- Candlekeep Catacombs Level 1
    BG2619 = { allType2 = true }, -- Candlekeep Catacombs Level 2
}

CBRARD.SOD_CORE_DUNGEONS = {
    BD0130 = { allType2 = true }, -- Korlasz's Crypt Lower (multi-wing crypt; avoids side-wing undead softlock)
    BD7220 = { allType2 = true }, -- Bugbear Caverns (Wyrm Cave -> Cyric Temple)
}

CBRARD.BG2_CORE_DUNGEONS = {
    AR0601 = { allType2 = true }, -- Irenicus Dungeon Level 1 (Portal Room)
    AR0602 = { allType2 = true }, -- Irenicus Dungeon Level 1
    AR0603 = { allType2 = true }, -- Irenicus Dungeon Level 2
    AR1302 = { allType2 = true }, -- De'Arnise Keep Ground Floor
    AR1303 = { allType2 = true }, -- De'Arnise Keep Upper Floor
    AR1201 = { allType2 = true }, -- Windspear Dungeon Level 1
    AR1202 = { allType2 = true }, -- Windspear Dungeon Level 2
    AR0411 = { allType2 = true }, -- Planar Sphere Main Hall
    AR0412 = { allType2 = true }, -- Planar Sphere Fire/Ice Wing
    AR0413 = { allType2 = true }, -- Planar Sphere Engine Room
    AR1513 = { allType2 = true }, -- Spellhold Maze Level 2
    AR1514 = { allType2 = true }, -- Spellhold Maze Level 3
    AR1515 = { allType2 = true }, -- Spellhold Main Floor
    AR1516 = { allType2 = true }, -- Spellhold Upper Floor
    AR2402 = { allType2 = true }, -- Underdark Kuo-Toa / Beholder Tunnels
    AR3001 = { allType2 = true, portals = { "TRAN3000" } },
    AR3004 = { allType2 = true, portals = { "TRAN3008", "TRAN3009", "TRAN3006", "TRAN3012" } },
    AR3008 = { allType2 = true, portals = { "TRAN3004", "TRAN3012", "TRAN3006", "TRAN3003" } },
    AR3010 = { allType2 = true, portals = { "TRAN3003", "TRAN3013", "TRAN3010", "TRAN3005" } },
    AR3012 = { allType2 = true, portals = { "TRAN3008", "TRAN3004" } },
    AR3017 = { allType2 = true }, -- Watcher's Keep Level 4
    AR3019 = { allType2 = true }, -- Watcher's Keep Level 5
    AR3022 = { allType2 = true }, -- Watcher's Keep Level 4 Githyanki
    AR6001 = { allType2 = true }, -- Abazigal's Lair Entry
    AR6002 = { allType2 = true }, -- Abazigal's Lair Kuo-Toa
    AR6101 = { allType2 = true }, -- Sendai's Enclave Entry
    AR6102 = { allType2 = true }, -- Sendai's Enclave Barracks
    AR6103 = { allType2 = true }, -- Sendai's Enclave Spiders
    AR6104 = { allType2 = true }, -- Sendai's Enclave Crossroads
    AR6106 = { allType2 = true }, -- Sendai's Enclave Captain Egeissag
    AR6107 = { allType2 = true }, -- Sendai's Enclave Mind Flayers
}

-- Curated dungeon-to-dungeon transitions where native NPC pursuit (clearing bit 0x200)
-- is safe and immersive when DungeonPursuit == 1. Never points to cities, dragons, or cutscenes.
CBRARD.BG1_DUNGEON_PURSUIT = {
    BG1801 = { DOOR1804 = true },
    BG1804 = { DOOR1801 = true, DOOR1802 = true },
    BG1802 = { DOOR1804 = true },
    BG1501 = { DOOR1501 = true },
    BG1502 = { DOOR1501 = true, DOOR1503 = true },
    BG1503 = { DOOR1502 = true },
    BG2615 = { DOOR2619 = true },
    BG2619 = { DOOR2615 = true },
}

CBRARD.SOD_DUNGEON_PURSUIT = {
    BD7220 = { TRANBD7230 = true },
}

CBRARD.BG2_DUNGEON_PURSUIT = {
    AR0412 = { TRAN0413A = true, TRAN0413B = true },
    AR0413 = { TRAN0412A = true, TRAN0412B = true },
    AR0601 = { TRAN0602 = true },
    AR0602 = { TRAN0601 = true },
    AR1201 = { TRAN1202 = true },
    AR1202 = { TRAN1201 = true },
    AR1302 = { TRAN1303 = true },
    AR1303 = { TRAN1302 = true },
    AR1512 = { DOOR1513 = true, DOOR1513A = true, DOOR1514 = true },
    AR1513 = { DOOR1512 = true, DOOR1512A = true },
    AR1514 = { DOOR1512 = true },
    AR6001 = { TRAN6002 = true },
    AR6002 = { TRAN6001 = true },
    AR6101 = { TRAN6102 = true, TRAN6103 = true },
    AR6102 = { TRAN6101 = true, TRAN6104 = true },
    AR6103 = { TRAN6101 = true, TRAN6104 = true },
    AR6104 = { TRAN6102 = true, TRAN6103 = true },
    AR6106 = { TRAN6107 = true },
    AR6107 = { TRAN6106 = true },
}

local function _aliasBg1Key(key, bgeeOnly)
    if bgeeOnly and key:sub(1, 2) == "BG" then
        return "AR" .. key:sub(3)
    end
    return key
end

function CBRARD.BuildTables(bgeeOnly)
    if bgeeOnly == nil then bgeeOnly = (CBRARD.BGEE_ONLY == true) end

    local boss = {}
    local dungeons = {}
    local pursuit = {}
    local hubs = {}

    for k, v in pairs(CBRARD.PEACEFUL_HUB_DESTS) do
        if v then
            if bgeeOnly then
                if k:sub(1, 2) == "BG" then
                    hubs["AR" .. k:sub(3)] = true
                elseif k:sub(1, 2) == "BD" then
                    hubs[k] = true
                end
            else
                hubs[k] = true
            end
        end
    end

    local function _addBossGroup(src, aliasBg1)
        for k, entries in pairs(src) do
            local key = aliasBg1 and _aliasBg1Key(k, bgeeOnly) or k
            local spec = { type2 = {}, type1 = {} }
            for _, entry in ipairs(entries) do
                if type(entry) == "string" then
                    spec.type2[entry:upper()] = true
                elseif type(entry) == "table" and type(entry.name) == "string" then
                    if entry.type == 1 then
                        spec.type1[entry.name:upper()] = true
                    else
                        spec.type2[entry.name:upper()] = true
                    end
                end
            end
            boss[key] = spec
        end
    end

    local function _addDungeonGroup(src, aliasBg1)
        for k, cfg in pairs(src) do
            local key = aliasBg1 and _aliasBg1Key(k, bgeeOnly) or k
            local spec = { allType2 = (cfg.allType2 == true), type1 = {} }
            if type(cfg.portals) == "table" then
                for _, p in ipairs(cfg.portals) do
                    if type(p) == "string" then spec.type1[p:upper()] = true end
                end
            end
            dungeons[key] = spec
        end
    end

    local function _addPursuitGroup(src, aliasBg1)
        for k, trigs in pairs(src) do
            local key = aliasBg1 and _aliasBg1Key(k, bgeeOnly) or k
            local map = {}
            for tname, ok in pairs(trigs) do
                if ok then map[tname:upper()] = true end
            end
            pursuit[key] = map
        end
    end

    _addBossGroup(CBRARD.BG1_BOSS_ARENAS, true)
    _addBossGroup(CBRARD.SOD_BOSS_ARENAS, false)
    _addDungeonGroup(CBRARD.BG1_CORE_DUNGEONS, true)
    _addDungeonGroup(CBRARD.SOD_CORE_DUNGEONS, false)
    _addPursuitGroup(CBRARD.BG1_DUNGEON_PURSUIT, true)
    _addPursuitGroup(CBRARD.SOD_DUNGEON_PURSUIT, false)

    if not bgeeOnly then
        _addBossGroup(CBRARD.BG2_BOSS_ARENAS, false)
        _addDungeonGroup(CBRARD.BG2_CORE_DUNGEONS, false)
        _addPursuitGroup(CBRARD.BG2_DUNGEON_PURSUIT, false)
    end

    return {
        boss = boss,
        dungeons = dungeons,
        pursuit = pursuit,
        hubs = hubs,
        neverTouch = CBRARD.NEVER_TOUCH_AREAS,
    }
end

return CBRARD
