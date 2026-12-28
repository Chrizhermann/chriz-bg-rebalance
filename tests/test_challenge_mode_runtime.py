"""Real WeiDU + lupa tests for Component 370 (Live Challenge Mode runtime)."""
from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from lupa import LuaRuntime

from tests.test_cloud_forms import Game, ROOT
from tests.test_release_components import run_public


LUA_DIR = ROOT / "chriz-bg-rebalance/lua"


class _PtrList:
    def __init__(self, items):
        self.items = list(items)


class _Action:
    def __init__(self, action_id, res="", specific_id=0, target_obj=None):
        self.m_actionID = action_id
        self.m_specificID = specific_id
        self.m_targetObject = target_obj
        self.m_targetID = None
        if res:
            class _Pch:
                def __init__(self, v):
                    self._v = v
                def get(self):
                    return self._v
            class _Str:
                def __init__(self, v):
                    self.m_pchData = _Pch(v)
            self.m_string1 = _Str(res)
        else:
            self.m_string1 = None


class _SpellEntry:
    def __init__(self, res, flags):
        self._res = res
        self.m_flags = flags
        class _ResId:
            def __init__(self, v):
                self._v = v
            def get(self):
                return self._v
        self.m_spellId = _ResId(res)


class _MemLists:
    def __init__(self, level8_entries):
        self._entries = level8_entries
    def getReference(self, lvl):
        return self._entries if lvl == 8 else None


class _LevelInfo:
    def __init__(self, count):
        self.m_count = count


class _LevelInfos:
    def __init__(self, count):
        self.info = _LevelInfo(count)
    def get(self, lvl):
        return self.info if lvl == 8 else None


class _Equipment:
    def __init__(self, slot_map):
        self._slots = slot_map
        class _Items:
            def __init__(self, sm):
                self._sm = sm
            def get(self, slot):
                res = self._sm.get(slot)
                if not res:
                    return None
                class _ResRef:
                    def __init__(self, v): self._v = v
                    def get(self): return self._v
                class _PRes:
                    def __init__(self, v): self.resref = _ResRef(v)
                class _Itm:
                    def __init__(self, v): self.pRes = _PRes(v)
                return _Itm(res)
        self.m_items = _Items(slot_map)


class _Sprite:
    def __init__(self, sprite_id, name="Mage", ea=2, cls=1, puppet_master=0, slot_map=None, l9_entries=None, sorc_l9=0, enemies_near=0):
        self.m_id = sprite_id
        self._name = name
        self.m_typeAI = type("AI", (), {"m_EnemyAlly": ea, "m_Class": cls})()
        self.m_baseStats = type("BS", (), {"m_generalState": 0})()
        self.m_derivedStats = type("DS", (), {"m_nPuppetMasterId": puppet_master})()
        self.m_equipment = _Equipment(slot_map or {})
        self.m_memorizedSpellsMage = _MemLists(l9_entries) if l9_entries is not None else None
        self.m_memorizedSpellsLevelMage = _LevelInfos(sorc_l9)
        self.cleared = 0
        self.m_pArea = None
        self._enemies_near = enemies_near

    def getName(self):
        return self._name

    def getStat(self, stat_id):
        if stat_id == 138:
            return self.m_derivedStats.m_nPuppetMasterId
        return 0

    def countAllOfTypeStringInRange(self, kind, radius):
        return self._enemies_near

    def virtual_ClearActions(self, flag):
        self.cleared += 1


def _safe_getattr(obj, name):
    return getattr(obj, name, None)


def _boot_runtime(*, init_ini=None):
    lua = LuaRuntime(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
    g = lua.globals()
    ini = {"Challenge Mode": dict(init_ini or {})}
    globals_store = {}
    displays = []
    options_store = {}
    tabs = []
    portraits = {}
    listeners = {"init": [], "destroy": [], "action": [], "tick": [], "trans": [], "menu_loaded": [], "menu_reloaded": []}
    world = type("World", (), {"m_gameTime": 100})()
    obj_game = type("Game", (), {
        "m_worldTime": world,
        "m_nCombatCounter": 0,
        "m_nTimeStopCaster": 0,
        "m_characters": type("Chars", (), {"get": lambda self, i: 1 if int(i) == 0 else 0})(),
    })()
    g["_py_world"] = world
    g["_py_game"] = obj_game
    lua.execute("""
    EngineGlobals = {
        g_pBaldurChitin = {
            m_pObjectGame = setmetatable({
                m_worldTime = setmetatable({}, {
                    __index = function(_, k) return _py_world[k] end
                }),
            }, {
                __index = function(_, k) return _py_game[k] end
            })
        }
    }
    """)

    g["EEex_Active"] = True
    g["uiStrings"] = lua.table()
    g["_py_doFile"] = lambda name: lua.execute((LUA_DIR / f"{name}.lua").read_text(encoding="utf-8"))
    g["_py_getIni"] = lambda sec, key, default: ini.get(sec, {}).get(key, default)
    g["_py_setIni"] = lambda sec, key, val: ini.setdefault(sec, {}).__setitem__(key, val)
    g["_py_display"] = lambda s: displays.append(s)
    g["_py_inCutscene"] = lambda: False

    g["_py_band"] = lambda a, b: int(a) & int(b)
    g["_py_getGlobal"] = lambda k: globals_store.get(k, 0)
    g["_py_setGlobal"] = lambda k, v: globals_store.__setitem__(k, v)
    g["_py_getPortrait"] = lambda idx: portraits.get(int(idx))
    g["_py_getEA"] = lambda s: s.m_typeAI.m_EnemyAlly
    g["_py_udToPtr"] = lambda o: id(o) if o is not None else 0

    def iterate_list(lst, fn):
        if lst is None:
            return
        items = lst.items if hasattr(lst, "items") else list(lst.values())
        for el in items:
            if fn(el) is True:
                break
    g["_py_iterate"] = iterate_list

    lua.execute("""
    function Infinity_DoFile(n) return _py_doFile(n) end
    function Infinity_GetINIValue(s, k, d) return _py_getIni(s, k, d) end
    function Infinity_SetINIValue(s, k, v) return _py_setIni(s, k, v) end
    function Infinity_DisplayString(s) return _py_display(s) end
    function Infinity_GetInCutsceneMode() return _py_inCutscene() end
    function EEex_BAnd(a, b) return _py_band(a, b) end
    function EEex_GameState_GetGlobalInt(k) return _py_getGlobal(k) end
    function EEex_GameState_SetGlobalInt(k, v) return _py_setGlobal(k, v) end
    function EEex_Sprite_GetInPortrait(i) return _py_getPortrait(i) end
    function EEex_Sprite_GetEA(s) return _py_getEA(s) end
    function EEex_UDToPtr(o) return _py_udToPtr(o) end
    function EEex_Utility_IterateCPtrList(l, fn) return _py_iterate(l, fn) end
    """)

    # Minimal EEex_Options mock matching BfBotThm / CBRCHM expectations
    lua.execute("""
    EEex_Options_Private_Storage = {}
    EEex_Options_Private_Storage.__index = EEex_Options_Private_Storage
    function EEex_Options_Private_Storage:canReadEarly() return false end

    EEex_Options_Option = {}
    EEex_Options_Option.__index = EEex_Options_Option
    function EEex_Options_Option.new(o)
        o = o or {}
        setmetatable(o, EEex_Options_Option)
        return o
    end
    function EEex_Options_Option:_getDefault() return self.default end
    function EEex_Options_Option:_read() return self.storage:read(self) end
    function EEex_Options_Option:_set(val, _)
        self._workingValue = val
        self.storage:write(self, val)
    end
    EEex_Options_ToggleType = { new = function() return {} end }
    EEex_Options_ToggleWidget = { new = function() return {} end }
    EEex_Options_ClampedAccessor = { new = function(o) return o end }
    EEex_Options_DisplayEntry = { new = function(o) return o end }
    """)
    g["_py_optRegister"] = lambda oid, opt: options_store.__setitem__(oid, opt)
    g["_py_optGet"] = lambda oid: options_store.get(oid)
    g["_py_optAddTab"] = lambda label, fn: tabs.append((label, fn))
    g["_py_addInit"] = lambda fn: listeners["init"].append(fn)
    g["_py_addDestroy"] = lambda fn: listeners["destroy"].append(fn)
    g["_py_addAction"] = lambda fn: listeners["action"].append(fn)
    g["_py_addTick"] = lambda fn: listeners["tick"].append(fn)
    g["_py_addTrans"] = lambda fn: listeners["trans"].append(fn)
    g["_py_addMenuLoaded"] = lambda fn: listeners["menu_loaded"].append(fn)
    g["_py_addMenuReloaded"] = lambda fn: listeners["menu_reloaded"].append(fn)
    ini_set_calls = []
    g["_py_setIni"] = lambda sec, key, val: (ini_set_calls.append((sec, key, val)), ini.setdefault(sec, {}).__setitem__(key, val))[1]
    lua.execute("""
    function EEex_Options_Register(i, o) return _py_optRegister(i, o) end
    function EEex_Options_Get(i) return _py_optGet(i) end
    function EEex_Options_AddTab(l, f) return _py_optAddTab(l, f) end
    function EEex_GameState_AddInitializedListener(f) return _py_addInit(f) end
    function EEex_GameState_AddDestroyedListener(f) return _py_addDestroy(f) end
    function EEex_Action_AddSpriteStartedActionListener(f) return _py_addAction(f) end
    function EEex_Opcode_AddDeferredListsResolvedListener(f) return _py_addTick(f) end
    function EEex_Menu_AddTranslationLoadedListener(f) return _py_addTrans(f) end
    function EEex_Menu_AddAfterMainFileLoadedListener(f) return _py_addMenuLoaded(f) end
    function EEex_Menu_AddAfterMainFileReloadedListener(f) return _py_addMenuReloaded(f) end
    """)
    g["_py_ini_set_calls"] = ini_set_calls

    arena_state = {"calls": []}
    g["_py_arenaSet"] = lambda val: arena_state["calls"].append(bool(val))
    lua.execute("""
    _bgseArenaApi = {}
    function _bgseArenaApi:setEnabled(val) _py_arenaSet(val) end
    """)

    orig_reform_clicks = []
    g["_py_origClick"] = lambda: orig_reform_clicks.append("clicked")
    lua.execute("""
    characterScreen = {}
    function characterScreen:IsReformPartyButtonClickable() return true end
    function characterScreen:OnReformPartyButtonClick() _py_origClick() end
    """)

    irn_files = {}
    irn_dirs = set()
    g["_py_irn_write"] = lambda p, d: (irn_files.__setitem__(p, d), True)[-1]
    g["_py_irn_read"] = lambda p: irn_files.get(p)
    g["_py_irn_mkdir"] = lambda p: (irn_dirs.add(p), True)[-1]
    g["_py_irn_dirExists"] = lambda p: p in irn_dirs
    g["_py_irn_copyDir"] = lambda s, d: (irn_dirs.add(d), True)[-1]
    lua.execute("""
    CBRCAP = {
        isEet = true,
        hasBg2Content = true,
        hasToBBalthazar = true,
        hasSodBridge = true,
        hasBaeloth = true,
        hasStaticStrictPotions330 = false,
        hasDragonsHook = true,
        hasEmotionHook = true,
        hasStrictPotionsHook = true,
        hasBackTravelHook = true,
        hasBaelothHook = true,
        hasXpCapsConfig = true,
        hasXpCapsPolicy = true,
    }
    CZCombatQuickLoot = { SetEnabled = function() end }
    CZSpellLearnXP = { SetEnabled = function() end }
    CBRPhysRes = { SetEnabled = function() end }
    CZSTL = { SetEnabled = function() end }
    CBREMOEX = function() end
    CBRDVGO = function() end
    CBMBank_OnCapToggleChanged = function() end
    CBRPGUNQ = function() end
    CBMEWP = { SyncBackTravel = function() return true end }
    CBMBAE = {}
    CBRIRN = {
        _profileRootOverride = "C:\\\\FakeTestDocs\\\\EET",
        _writeOverride = function(p, d) return _py_irn_write(p, d) end,
        _readOverride = function(p) return _py_irn_read(p) end,
        _mkdirOverride = function(p) return _py_irn_mkdir(p) end,
        _dirExistsOverride = function(p) return _py_irn_dirExists(p) end,
        _copyDirOverride = function(s, d) return _py_irn_copyDir(s, d) end,
    }
    """)
    lua.execute((LUA_DIR / "M_CBRCHM.lua").read_text(encoding="utf-8"))
    for fn in listeners["init"]:
        fn()
    return lua, g, ini, globals_store, displays, options_store, tabs, portraits, listeners, obj_game, world, arena_state, orig_reform_clicks


class ChallengeModeRuntimeTests(unittest.TestCase):
    def test_weidu_install_and_uninstall(self):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-chm-weidu-")
        self.addCleanup(tmp.cleanup)
        g = Game(Path(tmp.name), {"M___EEex.lua": b"-- EEex\n"}, public=True)
        (g.root / "WeiDU.log").write_text("")
        code, out = run_public(g, 370)
        self.assertEqual(0, code, out)
        self.assertIn("SUCCESSFULLY INSTALLED", out)
        snap = g.snapshot()
        self.assertEqual((LUA_DIR / "CBRCHM.lua").read_bytes(), snap["CBRCHM.LUA"])
        self.assertEqual((LUA_DIR / "M_CBRCHM.lua").read_bytes(), snap["M_CBRCHM.LUA"])
        code, uout = run_public(g, 370, uninstall=True)
        self.assertEqual(0, code, uout)
        restored = g.snapshot()
        self.assertNotIn("CBRCHM.LUA", restored)
        self.assertNotIn("M_CBRCHM.LUA", restored)

    def test_live_toggle_arena_sync_and_save_purity_tracking(self):
        lua, g, ini, globals_store, displays, options_store, tabs, portraits, listeners, obj_game, world, arena_state, _ = _boot_runtime()
        self.assertEqual(1, len(tabs))
        self.assertEqual("CBRCHM_Tab", tabs[0][0])
        cols = tabs[0][1]()
        self.assertEqual(2, len(cols))
        self.assertEqual("Challenge Mode", g["uiStrings"]["CBRCHM_Tab"])

        p0 = _Sprite(101, "Charname", ea=2)
        portraits[0] = p0
        cbrchm = g["CBRCHM"]
        cbrchm.OnTick()
        self.assertEqual(1, globals_store["CEBG_CHALLENGE_ACTIVE"])
        self.assertEqual(1, globals_store["CEBG_CHALLENGE_PURE"])
        self.assertEqual(1, globals_store["CBR_CHM_NO_BALTH_ALLY"])
        self.assertEqual(0, globals_store.get("CEBG_CHALLENGE_TAINTED", 0))
        self.assertTrue(arena_state["calls"][-1])

        # Optional 2e RAW & BlockWands toggles must NOT taint purity.
        self.assertEqual(0, cbrchm.GetOption("BlockWands"))
        cbrchm.SetOption("TimeStopNoHostile", 1)
        cbrchm.SetOption("TimeStopNoHostile", 0)
        cbrchm.SetOption("BlockWands", 1)
        cbrchm.SetOption("BlockWands", 0)
        self.assertEqual(1, globals_store["CEBG_CHALLENGE_PURE"])
        self.assertEqual(0, globals_store.get("CEBG_CHALLENGE_TAINTED", 0))

        # Disabling Challenge Mode syncs BGSE & Balthazar off and permanently taints this save.
        cbrchm.SetOption("Enabled", 0)
        self.assertEqual(0, ini["Challenge Mode"]["Enabled"])
        self.assertFalse(arena_state["calls"][-1])
        self.assertEqual(0, globals_store["CEBG_CHALLENGE_ACTIVE"])
        self.assertEqual(0, globals_store["CBR_CHM_NO_BALTH_ALLY"])
        self.assertEqual(0, globals_store["CEBG_CHALLENGE_PURE"])
        self.assertEqual(1, globals_store["CEBG_CHALLENGE_TAINTED"])

        # Re-enabling keeps TAINTED=1 and PURE=0 on that save.
        cbrchm.SetOption("Enabled", 1)
        self.assertTrue(arena_state["calls"][-1])
        self.assertEqual(1, globals_store["CEBG_CHALLENGE_ACTIVE"])
        self.assertEqual(1, globals_store["CBR_CHM_NO_BALTH_ALLY"])
        self.assertEqual(0, globals_store["CEBG_CHALLENGE_PURE"])
        self.assertEqual(1, globals_store["CEBG_CHALLENGE_TAINTED"])

    def test_wands_and_whitelist_and_enemy_exemption_and_live_disable(self):
        lua, g, _, globals_store, _, _, _, portraits, _, _, _, _, _ = _boot_runtime()
        cbrchm = g["CBRCHM"]
        p0 = _Sprite(10, "PC", ea=2, slot_map={1: "WAND02"})
        portraits[0] = p0
        enemy = _Sprite(99, "EnemyMage", ea=255)

        # Default BlockWands=0 keeps wands usable with Rebalanced Wands & stays PURE.
        self.assertEqual(0, cbrchm.GetOption("BlockWands"))
        cbrchm.OnActionStarted(p0, _Action(34, "WAND05"))
        self.assertEqual(0, p0.cleared)

        # Enabling optional strict BlockWands blocks combat wands (name + slot) without tainting.
        cbrchm.SetOption("BlockWands", 1)
        cbrchm.OnTick()
        self.assertEqual(1, globals_store["CEBG_CHALLENGE_PURE"])
        cbrchm.OnActionStarted(p0, _Action(34, "WAND05"))
        self.assertEqual(1, p0.cleared)
        cbrchm.OnActionStarted(p0, _Action(34, "", specific_id=1)) # slot 1 -> WAND02
        self.assertEqual(2, p0.cleared)

        # Mod wand resolved dynamically via EEex_Resource_Demand (real Item_Header_st.itemType = 35 and legacy m_itemType fallback)
        g["_py_resDemand"] = lambda res, ext: (
            type("H", (), {"itemType": 35})() if res == "MODZAP1"
            else (type("H", (), {"m_itemType": 35})() if res == "MODZAP2" else None)
        )
        lua.execute("function EEex_Resource_Demand(r, e) return _py_resDemand(r, e) end")
        cbrchm.OnActionStarted(p0, _Action(34, "MODZAP1"))
        self.assertEqual(3, p0.cleared)
        cbrchm.OnActionStarted(p0, _Action(34, "MODZAP2"))
        self.assertEqual(4, p0.cleared)

        # Whitelisted devices / rods / flutes stay allowed
        for allowed in ("MISC5C", "BRDFLUTE", "RODS03", "BDMISC07", "OHBREW03", "X3WART"):
            cbrchm.OnActionStarted(p0, _Action(34, allowed))
        self.assertEqual(4, p0.cleared)

        # Enemies can always use wands
        cbrchm.OnActionStarted(enemy, _Action(34, "WAND05"))
        self.assertEqual(0, enemy.cleared)

        # Live toggle off immediately unlocks player wands and leaves purity intact
        cbrchm.SetOption("BlockWands", 0)
        cbrchm.OnActionStarted(p0, _Action(34, "WAND05"))
        self.assertEqual(4, p0.cleared)
        self.assertEqual(1, globals_store["CEBG_CHALLENGE_PURE"])

        # Same for master Enabled=0 when BlockWands=1
        cbrchm.SetOption("BlockWands", 1)
        cbrchm.SetOption("Enabled", 0)
        cbrchm.OnActionStarted(p0, _Action(34, "WAND05"))
        self.assertEqual(4, p0.cleared)

    def test_traps_and_skull_trap_limits_and_expiry(self):
        lua, g, _, _, _, _, _, portraits, _, obj_game, world, _, _ = _boot_runtime()
        cbrchm = g["CBRCHM"]
        thief = _Sprite(20, "Imoen", ea=2)
        portraits[0] = thief

        # Static + dynamic op252 snares blocked for party, allowed for enemies.
        cbrchm.OnActionStarted(thief, _Action(31, "SPCL412"))
        cbrchm.OnActionStarted(thief, _Action(31, "SPCL910"))
        self.assertEqual(2, thief.cleared)

        g["_py_resDemand2"] = lambda res, ext: "SPL" if res == "C0SNARE" else None
        g["_py_iterSpl2"] = lambda spl, ab, fn: fn(type("E", (), {"effectID": 252})())
        lua.execute("""
        function EEex_Resource_Demand(r, e) return _py_resDemand2(r, e) end
        function EEex_Resource_IterateSpellAbilityEffects(s, a, f) return _py_iterSpl2(s, a, f) end
        """)
        cbrchm.OnActionStarted(thief, _Action(31, "C0SNARE"))
        self.assertEqual(3, thief.cleared)

        # Skull Trap OOC: max 1 before combat; expires after 90 ticks (1 round)
        world.m_gameTime = 200
        cbrchm.OnActionStarted(thief, _Action(95, "SPWI313"))
        self.assertEqual(3, thief.cleared)
        cbrchm.OnActionStarted(thief, _Action(34, "SCRL1P")) # 2nd OOC blocked
        self.assertEqual(4, thief.cleared)

        # Advance 90 ticks OOC -> expired; can cast 1 again
        world.m_gameTime = 290
        cbrchm.OnTick()
        cbrchm.OnActionStarted(thief, _Action(95, "SPWI313"))
        self.assertEqual(4, thief.cleared)

        # In combat: up to 2 Skull Traps allowed, 3rd blocked
        world.m_gameTime = 300
        obj_game.m_nCombatCounter = 1
        cbrchm.OnActionStarted(thief, _Action(95, "SPWI313")) # total in window now 2
        self.assertEqual(4, thief.cleared)
        cbrchm.OnActionStarted(thief, _Action(95, "SPWI313")) # 3rd blocked
        self.assertEqual(5, thief.cleared)

    def test_wish_memorization_sorcerer_and_clone_per_combat_limits(self):
        lua, g, _, _, _, _, _, portraits, _, obj_game, world, _, _ = _boot_runtime()
        cbrchm = g["CBRCHM"]
        w1 = _SpellEntry("SPWI915", 3) # bit 0 + bit 1
        w2 = _SpellEntry("SPWI915", 3)
        w3 = _SpellEntry("SPWI915", 1)
        mage1 = _Sprite(1, "Edwin", ea=2, cls=1, l9_entries=_PtrList([w1, w2, w3]))
        mage2 = _Sprite(2, "Neera", ea=2, cls=19, sorc_l9=4)
        clone1 = _Sprite(90, "Edwin", ea=5, cls=1, puppet_master=1) # Project Image owned by Edwin
        portraits[0] = mage1
        portraits[1] = mage2

        world.m_gameTime = 400
        cbrchm.OnTick()
        self.assertEqual(3, w1.m_flags)
        self.assertEqual(2, w2.m_flags) # bit 1 preserved, bit 0 cleared!
        self.assertEqual(0, w3.m_flags)

        # Combat: mage1 casts Wish -> clone1 CANNOT also cast Wish in same combat, mage2 CAN!
        obj_game.m_nCombatCounter = 1
        cbrchm.OnActionStarted(mage1, _Action(31, "SPWI915"))
        self.assertEqual(0, mage1.cleared)
        cbrchm.OnActionStarted(clone1, _Action(34, "SCRL9X"))
        self.assertEqual(1, clone1.cleared)
        cbrchm.OnActionStarted(mage2, _Action(31, "SPWI915")) # different owner (Sorcerer mage2)
        self.assertEqual(0, mage2.cleared)

        # After combat ends (OOC starts at 401, grace 15t expires by 420): mage1 can Wish in next combat;
        # Sorcerer mage2 still 1/rest until L9 slots recover
        obj_game.m_nCombatCounter = 0
        world.m_gameTime = 401
        cbrchm.OnTick()
        world.m_gameTime = 420
        cbrchm.OnTick()
        obj_game.m_nCombatCounter = 1
        cbrchm.OnActionStarted(mage1, _Action(31, "SPWI915"))
        self.assertEqual(0, mage1.cleared)
        cbrchm.OnActionStarted(mage2, _Action(31, "SPWI915")) # blocked: Sorcerer still hadn't rested
        self.assertEqual(1, mage2.cleared)

        # Simulate rest recovering Sorcerer L9 slots (3 -> 4)
        mage2.m_memorizedSpellsLevelMage.info.m_count = 3
        world.m_gameTime = 425
        cbrchm.OnTick()
        mage2.m_memorizedSpellsLevelMage.info.m_count = 4
        world.m_gameTime = 430
        cbrchm.OnTick()
        obj_game.m_nCombatCounter = 0
        world.m_gameTime = 450
        cbrchm.OnTick()
        obj_game.m_nCombatCounter = 1
        cbrchm.OnActionStarted(mage2, _Action(31, "SPWI915"))
        self.assertEqual(1, mage2.cleared) # allowed after rest!

    def test_timestop_chain_optional_no_hostile_and_reform_lock(self):
        lua, g, _, _, _, _, _, portraits, listeners, obj_game, world, _, orig_clicks = _boot_runtime()
        cbrchm = g["CBRCHM"]
        t1 = _SpellEntry("SPWI909", 1)
        t2 = _SpellEntry("SPWI909", 1)
        mage = _Sprite(5, "Aeris", ea=2, cls=1, l9_entries=_PtrList([t1, t2]))
        enemy = _Sprite(77, "Firkraag", ea=255)
        portraits[0] = mage

        world.m_gameTime = 500
        cbrchm.OnTick()
        self.assertEqual(1, t1.m_flags)
        self.assertEqual(0, t2.m_flags)

        # Start Time Stop; cannot immediately chain a 2nd Time Stop or within 90t cooldown
        cbrchm.OnActionStarted(mage, _Action(31, "SPWI909"))
        self.assertEqual(0, mage.cleared)
        world.m_gameTime = 600 # still active (500 + 270 = 770)
        cbrchm.OnActionStarted(mage, _Action(34, "SCRL9R"))
        self.assertEqual(1, mage.cleared)
        world.m_gameTime = 800 # Time Stop ended at 770, cooldown until 860
        cbrchm.OnTick()
        cbrchm.OnActionStarted(mage, _Action(31, "SPWI909"))
        self.assertEqual(2, mage.cleared)
        world.m_gameTime = 865 # Cooldown expired -> allowed
        cbrchm.OnActionStarted(mage, _Action(31, "SPWI909"))
        self.assertEqual(2, mage.cleared)

        # Optional 2e RAW TimeStopNoHostile blocks attack & enemy spells, allows self buff
        cbrchm.SetOption("TimeStopNoHostile", 1)
        cbrchm.OnActionStarted(mage, _Action(3, "", target_obj=enemy))
        self.assertEqual(3, mage.cleared)
        cbrchm.OnActionStarted(mage, _Action(31, "SPWI304", target_obj=enemy))
        self.assertEqual(4, mage.cleared)
        cbrchm.OnActionStarted(mage, _Action(31, "SPWI408", target_obj=mage)) # Stoneskin self
        self.assertEqual(4, mage.cleared)

        # Reform Party locked in combat, clickable out of combat
        cs = g["characterScreen"]
        obj_game.m_nCombatCounter = 1
        self.assertFalse(cs.IsReformPartyButtonClickable(cs))
        cs.OnReformPartyButtonClick(cs)
        self.assertEqual([], orig_clicks)

        obj_game.m_nCombatCounter = 0
        self.assertTrue(cs.IsReformPartyButtonClickable(cs))
        cs.OnReformPartyButtonClick(cs)
        self.assertEqual(["clicked"], orig_clicks)

        # Destroyed listener clears per-session m_id state for new game
        for fn in listeners["destroy"]:
            fn()
        self.assertEqual(0, len(cbrchm._state.wishUsedInCombat))
        self.assertEqual(None, cbrchm._state.timeStopActiveUntil)

    def test_balthazar_option1_runtime_and_dlg_patch(self):
        # 1. Runtime toggle: BlockBalthazarBargain syncs CBR_CHM_NO_BALTH_ALLY and affects run purity.
        lua, g, _, globals_store, _, _, _, portraits, _, _, _, _, _ = _boot_runtime()
        portraits[0] = _Sprite(1, "PC", ea=2)
        cbrchm = g["CBRCHM"]
        cbrchm.OnTick()
        self.assertEqual(1, globals_store["CBR_CHM_NO_BALTH_ALLY"])
        self.assertEqual(1, globals_store["CEBG_CHALLENGE_PURE"])

        cbrchm.SetOption("BlockBalthazarBargain", 0)
        self.assertEqual(0, globals_store["CBR_CHM_NO_BALTH_ALLY"])
        self.assertEqual(0, globals_store["CEBG_CHALLENGE_PURE"])
        self.assertEqual(1, globals_store["CEBG_CHALLENGE_TAINTED"])

        # 2. WeiDU BALTH.DLG patch (Ascension triggers, idempotence, vanilla no-op, uninstall)
        def _build_dlg(trigs: list[str]) -> bytes:
            n_st, n_tr = 2, len(trigs)
            off_st = 0x34
            off_tr = off_st + n_st * 16
            off_strig = off_tr + n_tr * 32
            off_ttrig = off_strig
            off_act = off_ttrig + n_tr * 8
            hdr = struct.pack(
                "<8s11I", b"DLG V1.0", n_st, off_st, n_tr, off_tr,
                off_strig, 0, off_ttrig, n_tr, off_act, 0, 0,
            )
            states = (
                struct.pack("<4I", 1, 0, n_tr, 0xFFFFFFFF)
                + struct.pack("<4I", 2, 0, 0, 0xFFFFFFFF)
            )
            trans = b"".join(
                struct.pack("<5I8sI", 0x02, 0xFFFFFFFF, 0, i, 0, b"BALTH\0\0\0", 1)
                for i in range(n_tr)
            )
            strings = bytearray()
            ttrig_rows = bytearray()
            for t in trigs:
                tb = t.encode("ascii")
                ttrig_rows.extend(struct.pack("<2I", off_act + len(strings), len(tb)))
                strings.extend(tb)
            return bytes(hdr + states + trans + ttrig_rows + strings)

        def _read_ttrigs(dlg: bytes) -> list[str]:
            off_ttrig, n_ttrig = struct.unpack_from("<II", dlg, 0x20)
            out = []
            for i in range(n_ttrig):
                toff, tlen = struct.unpack_from("<II", dlg, off_ttrig + i * 8)
                out.append(dlg[toff : toff + tlen].decode("ascii"))
            return out

        ids_base = {
            "M___EEex.lua": b"-- EEex\n",
            "TRIGGER.IDS": (
                b"IDS V1.0\n"
                b"0x4001 True()\n"
                b"0x400F Global(S:Name*,S:Area*,I:Value*)\n"
                b"0x4034 GlobalGT(S:Name*,S:Area*,I:Value*)\n"
                b"0x4089 OR(I:OrCount*)\n"
            ),
            "ACTION.IDS": b"IDS V1.0\n0 NoAction()\n",
            "OBJECT.IDS": b"IDS V1.0\n0 Nothing\n",
        }
        asc_trigs = [
            'GlobalGT("ConvinceBalth","GLOBAL",3)',
            '!GlobalGT("ConvinceBalth","GLOBAL",3)',
            'GlobalGT("ConvinceBalth","GLOBAL",0)',
            '!GlobalGT("ConvinceBalth","GLOBAL",0)',
        ]
        res_asc = dict(ids_base)
        res_asc["BALTH.DLG"] = _build_dlg(asc_trigs)
        tmp = tempfile.TemporaryDirectory(prefix="cbr-chm-balth-")
        self.addCleanup(tmp.cleanup)
        g_asc = Game(Path(tmp.name), res_asc, public=True)
        (g_asc.root / "WeiDU.log").write_text("")
        code, out = run_public(g_asc, 370)
        self.assertEqual(0, code, out)
        patched_dlg = g_asc.snapshot()["BALTH.DLG"]
        parsed = _read_ttrigs(patched_dlg)
        self.assertEqual(4, len(parsed))
        self.assertIn('GlobalGT("ConvinceBalth","GLOBAL",3)', parsed[0])
        self.assertIn('Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)', parsed[0])
        self.assertIn("OR(2)", parsed[1])
        self.assertIn('!GlobalGT("ConvinceBalth","GLOBAL",3)', parsed[1])
        self.assertIn('!Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)', parsed[1])
        self.assertIn('Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)', parsed[2])
        self.assertIn("OR(2)", parsed[3])
        self.assertIn('!GlobalGT("ConvinceBalth","GLOBAL",0)', parsed[3])

        # Idempotent when applied again to an already-patched BALTH.DLG
        res_re = dict(ids_base)
        res_re["BALTH.DLG"] = patched_dlg
        tmp2 = tempfile.TemporaryDirectory(prefix="cbr-chm-balth-re-")
        self.addCleanup(tmp2.cleanup)
        g_re = Game(Path(tmp2.name), res_re, public=True)
        (g_re.root / "WeiDU.log").write_text("")
        code2, out2 = run_public(g_re, 370)
        self.assertEqual(0, code2, out2)
        self.assertEqual(parsed, _read_ttrigs(g_re.snapshot()["BALTH.DLG"]))

        # Uninstall restores original Ascension BALTH.DLG byte-for-byte
        code_u, uout = run_public(g_asc, 370, uninstall=True)
        self.assertEqual(0, code_u, uout)
        self.assertEqual(g_asc.original["BALTH.DLG"], g_asc.snapshot()["BALTH.DLG"])

        # Round 21 P2 #6: positive GlobalGT inside OR(2) splits into gated ConvinceBalth + preserved sibling branch.
        res_or_pos = dict(ids_base)
        res_or_pos["BALTH.DLG"] = _build_dlg([
            'GlobalGT("ConvinceBalth","GLOBAL",3)',
            'OR(2)\nGlobalGT("ConvinceBalth","GLOBAL",7)\nTrue()',
        ])
        tmp_op = tempfile.TemporaryDirectory(prefix="cbr-chm-balth-op-")
        self.addCleanup(tmp_op.cleanup)
        g_op = Game(Path(tmp_op.name), res_or_pos, public=True)
        (g_op.root / "WeiDU.log").write_text("")
        code_op, out_op = run_public(g_op, 370)
        self.assertEqual(0, code_op, out_op)
        op_parsed = _read_ttrigs(g_op.snapshot()["BALTH.DLG"])
        self.assertGreaterEqual(len(op_parsed), 3)
        self.assertTrue(any('GlobalGT("ConvinceBalth","GLOBAL",3)' in t and 'Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)' in t for t in op_parsed))
        self.assertTrue(any('GlobalGT("ConvinceBalth","GLOBAL",7)' in t and 'Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)' in t for t in op_parsed))
        self.assertTrue(any('!Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)' in t and "True()" in t for t in op_parsed))
        self.assertIn("hasToBBalthazar = (1 == 1)", (g_op.override / "m_cbrcap.lua").read_text(encoding="utf-8"))
        # Idempotence on split BALTH.DLG.
        res_op_re = dict(ids_base)
        res_op_re["BALTH.DLG"] = g_op.snapshot()["BALTH.DLG"]
        tmp_op2 = tempfile.TemporaryDirectory(prefix="cbr-chm-balth-op2-")
        self.addCleanup(tmp_op2.cleanup)
        g_op2 = Game(Path(tmp_op2.name), res_op_re, public=True)
        (g_op2.root / "WeiDU.log").write_text("")
        code_op2, out_op2 = run_public(g_op2, 370)
        self.assertEqual(0, code_op2, out_op2)
        self.assertEqual(op_parsed, _read_ttrigs(g_op2.snapshot()["BALTH.DLG"]))

        # Preceding unrelated OR(2) stays intact while following OR(2) with positive ConvinceBalth splits cleanly.
        res_or_two = dict(ids_base)
        res_or_two["BALTH.DLG"] = _build_dlg([
            'OR(2)\nGlobal("FOO","GLOBAL",1)\nGlobal("BAR","GLOBAL",1)\nOR(2)\nGlobalGT("ConvinceBalth","GLOBAL",7)\nTrue()',
        ])
        tmp_ot = tempfile.TemporaryDirectory(prefix="cbr-chm-balth-ot-")
        self.addCleanup(tmp_ot.cleanup)
        g_ot = Game(Path(tmp_ot.name), res_or_two, public=True)
        (g_ot.root / "WeiDU.log").write_text("")
        code_ot, out_ot = run_public(g_ot, 370)
        self.assertEqual(0, code_ot, out_ot)
        ot_parsed = _read_ttrigs(g_ot.snapshot()["BALTH.DLG"])
        self.assertEqual(2, len(ot_parsed))
        self.assertTrue(any('OR(2)' in t and 'Global("FOO","GLOBAL",1)' in t and 'Global("BAR","GLOBAL",1)' in t and 'True()' in t and 'ConvinceBalth' not in t for t in ot_parsed))
        self.assertTrue(any('OR(2)' in t and 'Global("FOO","GLOBAL",1)' in t and 'Global("BAR","GLOBAL",1)' in t and 'GlobalGT("ConvinceBalth","GLOBAL",7)' in t and 'Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)' in t for t in ot_parsed))

        # Top-level state trigger OR(2) with positive ConvinceBalth splits without shifting existing state indices.
        def _build_dlg_with_strig(st_trig: str) -> bytes:
            n_st, n_tr = 2, 1
            off_st = 0x34
            off_tr = off_st + n_st * 16
            off_strig = off_tr + n_tr * 32
            off_ttrig = off_strig + 8
            off_act = off_ttrig + n_tr * 8
            sb = st_trig.encode("ascii")
            tb = b"True()"
            hdr = struct.pack(
                "<8s11I", b"DLG V1.0", n_st, off_st, n_tr, off_tr,
                off_strig, 1, off_ttrig, n_tr, off_act, 0, 0,
            )
            states = (
                struct.pack("<4I", 1, 0, 1, 0)
                + struct.pack("<4I", 2, 0, 0, 0xFFFFFFFF)
            )
            trans = struct.pack("<5I8sI", 0x02, 0xFFFFFFFF, 0, 0, 0, b"BALTH\0\0\0", 1)
            strig_tbl = struct.pack("<2I", off_act, len(sb))
            ttrig_tbl = struct.pack("<2I", off_act + len(sb), len(tb))
            return bytes(hdr + states + trans + strig_tbl + ttrig_tbl + sb + tb)

        res_st = dict(ids_base)
        res_st["BALTH.DLG"] = _build_dlg_with_strig('OR(2)\nGlobalGT("ConvinceBalth","GLOBAL",5)\nGlobal("ALT","GLOBAL",1)')
        tmp_st = tempfile.TemporaryDirectory(prefix="cbr-chm-balth-st-")
        self.addCleanup(tmp_st.cleanup)
        g_st = Game(Path(tmp_st.name), res_st, public=True)
        (g_st.root / "WeiDU.log").write_text("")
        code_st, out_st = run_public(g_st, 370)
        self.assertEqual(0, code_st, out_st)
        st_dlg = g_st.snapshot()["BALTH.DLG"]
        n_st_out, off_st_out = struct.unpack_from("<II", st_dlg, 0x08)
        off_strig_out, n_strig_out = struct.unpack_from("<II", st_dlg, 0x18)
        self.assertEqual(3, n_st_out)
        self.assertEqual(2, n_strig_out)
        strigs_out = []
        for i in range(n_strig_out):
            so, sl = struct.unpack_from("<II", st_dlg, off_strig_out + i * 8)
            strigs_out.append(st_dlg[so : so + sl].decode("ascii"))
        self.assertTrue(any('Global("ALT","GLOBAL",1)' in s and '!Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)' in s and 'ConvinceBalth' not in s for s in strigs_out))
        self.assertTrue(any('GlobalGT("ConvinceBalth","GLOBAL",5)' in s and 'Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)' in s for s in strigs_out))
        # Existing state 0 keeps response 1 and trigger 0; state 1 stays empty (first_trans normalized to 1); cloned state 2 shares response 1 with its own cloned transition 1 and trigger 1.
        self.assertEqual((1, 0, 1, 0), struct.unpack_from("<4I", st_dlg, off_st_out))
        self.assertEqual((2, 1, 0, 0xFFFFFFFF), struct.unpack_from("<4I", st_dlg, off_st_out + 16))
        self.assertEqual((1, 1, 1, 1), struct.unpack_from("<4I", st_dlg, off_st_out + 32))
        self.assertTrue(any('Global("ALT","GLOBAL",1)' in s and 'Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)' in s and '!Global' not in s for s in strigs_out))

        # Round 22 P1 #3: malformed BALTH.DLG state-trigger count overflows 32-bit math but never aborts component 370.
        bad_dlg = bytearray(0x40)
        bad_dlg[:8] = b"DLG V1.0"
        struct.pack_into("<11I", bad_dlg, 8, 0, 0x34, 0, 0x34, 0x34, 0x20000002, 0x34, 0, 0x34, 0, 0)
        bad_dlg.extend(b"ConvinceBalth")
        res_bad = dict(ids_base)
        res_bad["BALTH.DLG"] = bytes(bad_dlg)
        tmp_bad = tempfile.TemporaryDirectory(prefix="cbr-chm-balth-bad-")
        self.addCleanup(tmp_bad.cleanup)
        g_bad = Game(Path(tmp_bad.name), res_bad, public=True)
        (g_bad.root / "WeiDU.log").write_text("")
        code_bad, out_bad = run_public(g_bad, 370)
        self.assertEqual(0, code_bad, out_bad)
        self.assertEqual(bytes(bad_dlg), g_bad.snapshot()["BALTH.DLG"])
        self.assertIn("hasToBBalthazar = (1 == 1)", (g_bad.override / "m_cbrcap.lua").read_text(encoding="utf-8"))
        self.assertIn("hasBalthazarGate = (0 == 1)", (g_bad.override / "m_cbrcap.lua").read_text(encoding="utf-8"))

        # Round 22 P2 #8: OR(2) with TWO positive ConvinceBalth thresholds collapses cleanly to min(N) without rollback.
        res_mp = dict(ids_base)
        res_mp["BALTH.DLG"] = _build_dlg([
            'GlobalGT("ConvinceBalth","GLOBAL",3)',
            'OR(2)\nGlobalGT("ConvinceBalth","GLOBAL",7)\nGlobalGT("ConvinceBalth","GLOBAL",5)',
        ])
        tmp_mp = tempfile.TemporaryDirectory(prefix="cbr-chm-balth-mp-")
        self.addCleanup(tmp_mp.cleanup)
        g_mp = Game(Path(tmp_mp.name), res_mp, public=True)
        (g_mp.root / "WeiDU.log").write_text("")
        code_mp, out_mp = run_public(g_mp, 370)
        self.assertEqual(0, code_mp, out_mp)
        mp_parsed = _read_ttrigs(g_mp.snapshot()["BALTH.DLG"])
        self.assertEqual(2, len(mp_parsed))
        self.assertTrue(any('GlobalGT("ConvinceBalth","GLOBAL",5)' in t and 'Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)' in t for t in mp_parsed))
        self.assertIn("hasToBBalthazar = (1 == 1)", (g_mp.override / "m_cbrcap.lua").read_text(encoding="utf-8"))

        # Round 22 P2 #9: OR(2) with True() + positive ConvinceBalth keeps split branches mutually exclusive (!True()).
        res_mx = dict(ids_base)
        res_mx["BALTH.DLG"] = _build_dlg(['OR(2)\nTrue()\nGlobalGT("ConvinceBalth","GLOBAL",7)'])
        tmp_mx = tempfile.TemporaryDirectory(prefix="cbr-chm-balth-mx-")
        self.addCleanup(tmp_mx.cleanup)
        g_mx = Game(Path(tmp_mx.name), res_mx, public=True)
        (g_mx.root / "WeiDU.log").write_text("")
        code_mx, out_mx = run_public(g_mx, 370)
        self.assertEqual(0, code_mx, out_mx)
        mx_parsed = _read_ttrigs(g_mx.snapshot()["BALTH.DLG"])
        self.assertEqual(2, len(mx_parsed))
        self.assertTrue(any('!Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)' in t and "True()" in t and 'ConvinceBalth' not in t for t in mx_parsed))
        self.assertTrue(any("True()" in t and "!True()" not in t and 'GlobalGT("ConvinceBalth","GLOBAL",7)' in t and 'Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)' in t and '!Global' not in t for t in mx_parsed))

        # Round 19 P2 #5: negative !GlobalGT inside OR(2) becomes OR(3) and reinstalls idempotently.
        res_or_neg = dict(ids_base)
        res_or_neg["BALTH.DLG"] = _build_dlg(['OR(2)\n!GlobalGT("ConvinceBalth","GLOBAL",7)\nTrue()'])
        tmp_on = tempfile.TemporaryDirectory(prefix="cbr-chm-balth-on-")
        self.addCleanup(tmp_on.cleanup)
        g_on = Game(Path(tmp_on.name), res_or_neg, public=True)
        (g_on.root / "WeiDU.log").write_text("")
        code_on, out_on = run_public(g_on, 370)
        self.assertEqual(0, code_on, out_on)
        on_parsed = _read_ttrigs(g_on.snapshot()["BALTH.DLG"])
        self.assertIn("OR(3)", on_parsed[0])
        self.assertIn('!GlobalGT("ConvinceBalth","GLOBAL",7)', on_parsed[0])
        self.assertIn('!Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)', on_parsed[0])
        self.assertIn("True()", on_parsed[0])
        res_on_re = dict(ids_base)
        res_on_re["BALTH.DLG"] = g_on.snapshot()["BALTH.DLG"]
        tmp_on2 = tempfile.TemporaryDirectory(prefix="cbr-chm-balth-on2-")
        self.addCleanup(tmp_on2.cleanup)
        g_on2 = Game(Path(tmp_on2.name), res_on_re, public=True)
        (g_on2.root / "WeiDU.log").write_text("")
        code_on2, out_on2 = run_public(g_on2, 370)
        self.assertEqual(0, code_on2, out_on2)
        self.assertEqual(on_parsed, _read_ttrigs(g_on2.snapshot()["BALTH.DLG"]))

        # Round 23 P2 #8: 17 all-positive OR groups collapse in one pass; zero offsets on empty tables accepted.
        res_17 = dict(ids_base)
        trig_17 = "\n".join(f'OR(2)\nGlobalGT("ConvinceBalth","GLOBAL",{k})\nGlobalGT("ConvinceBalth","GLOBAL",{k + 1})' for k in range(1, 18))
        res_17["BALTH.DLG"] = _build_dlg([trig_17])
        # Zero out oa (action table offset) with na=0 to verify empty-table zero offset tolerance.
        b17 = bytearray(res_17["BALTH.DLG"])
        struct.pack_into("<II", b17, 0x28, 0, 0)
        res_17["BALTH.DLG"] = bytes(b17)
        with tempfile.TemporaryDirectory(prefix="cbr-370-balth17-") as raw17:
            g17 = Game(Path(raw17), res_17, public=True)
            (g17.root / "WeiDU.log").write_text("")
            rc17, out17 = run_public(g17, 370)
            self.assertEqual(0, rc17, out17)
            cap17 = (g17.override / "m_cbrcap.lua").read_text(encoding="utf-8")
            self.assertIn("hasToBBalthazar = (1 == 1)", cap17)
            self.assertIn("hasBalthazarGate = (1 == 1)", cap17)
            t17 = _read_ttrigs(g17.snapshot()["BALTH.DLG"])
            self.assertEqual(1, len(t17))
            self.assertIn('CBR_CHM_NO_BALTH_ALLY', t17[0])

        # Round 23 P2 #9: mixed OR pass 2 must not leak transition 0's sibling scalar from pass 1.
        res_p9 = dict(ids_base)
        res_p9["BALTH.DLG"] = _build_dlg([
            'OR(2)\nGlobal("A","GLOBAL",1)\nGlobalGT("ConvinceBalth","GLOBAL",2)',
            'OR(2)\nGlobal("B","GLOBAL",1)\nGlobalGT("ConvinceBalth","GLOBAL",3)\nOR(2)\nGlobal("C","GLOBAL",1)\nGlobalGT("ConvinceBalth","GLOBAL",4)',
        ])
        with tempfile.TemporaryDirectory(prefix="cbr-370-balth-p9-") as rawp9:
            gp9 = Game(Path(rawp9), res_p9, public=True)
            (gp9.root / "WeiDU.log").write_text("")
            rcp9, outp9 = run_public(gp9, 370)
            self.assertEqual(0, rcp9, outp9)
            b_out9 = gp9.snapshot()["BALTH.DLG"]
            ttrigs9 = _read_ttrigs(b_out9)
            self.assertEqual(4, len(ttrigs9))  # O(1) Shannon expansion: t0 -> 2 transitions, t1 (2 mixed ORs) -> 2 transitions!
            self.assertEqual(2, sum(1 for t in ttrigs9 if 'Global("A","GLOBAL",1)' in t))
            self.assertEqual(2, sum(1 for t in ttrigs9 if 'Global("B","GLOBAL",1)' in t))

        # Round 24 P2 #3: 17 mixed OR(2) groups in one transition expand in O(1) to 2 mutually-exclusive transitions.
        res_m17 = dict(ids_base)
        trig_m17 = "\n".join(
            f'OR(2)\nGlobalGT("ConvinceBalth","GLOBAL",{k})\nGlobal("M{k}","GLOBAL",1)'
            for k in range(1, 18)
        )
        res_m17["BALTH.DLG"] = _build_dlg([trig_m17])
        with tempfile.TemporaryDirectory(prefix="cbr-370-balth-m17-") as rawm17:
            gm17 = Game(Path(rawm17), res_m17, public=True)
            (gm17.root / "WeiDU.log").write_text("")
            rcm17, outm17 = run_public(gm17, 370)
            self.assertEqual(0, rcm17, outm17)
            capm17 = (gm17.override / "m_cbrcap.lua").read_text(encoding="utf-8")
            self.assertIn("hasBalthazarGate = (1 == 1)", capm17)
            tm17 = _read_ttrigs(gm17.snapshot()["BALTH.DLG"])
            self.assertEqual(2, len(tm17))
            self.assertTrue(any(t.strip().startswith('Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)') and 'ConvinceBalth' in t for t in tm17))
            self.assertTrue(any(t.strip().startswith('!Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)') and 'ConvinceBalth' not in t and 'Global("M17","GLOBAL",1)' in t for t in tm17))

        # Round 20 P2 #6: balanced nested parentheses like See(NearestEnemyOf(Myself)) are preserved intact.
        ids_see = dict(ids_base)
        ids_see["TRIGGER.IDS"] = ids_base["TRIGGER.IDS"] + b"0x401C See(O:Object*)\n"
        ids_see["OBJECT.IDS"] = b"IDS V1.0\n0 Nothing\n1 Myself\n16 NearestEnemyOf(O:Object*)\n"
        res_see = dict(ids_see)
        res_see["BALTH.DLG"] = _build_dlg(['See(NearestEnemyOf(Myself))\nGlobalGT("ConvinceBalth","GLOBAL",3)'])
        tmp_see = tempfile.TemporaryDirectory(prefix="cbr-chm-balth-see-")
        self.addCleanup(tmp_see.cleanup)
        g_see = Game(Path(tmp_see.name), res_see, public=True)
        (g_see.root / "WeiDU.log").write_text("")
        code_see, out_see = run_public(g_see, 370)
        self.assertEqual(0, code_see, out_see)
        see_parsed = _read_ttrigs(g_see.snapshot()["BALTH.DLG"])
        self.assertIn("See(NearestEnemyOf(Myself))", see_parsed[0])
        self.assertIn('Global("CBR_CHM_NO_BALTH_ALLY","GLOBAL",0)', see_parsed[0])

        # Vanilla BALTH.DLG (no ConvinceBalth) stays byte-identical
        res_van = dict(ids_base)
        res_van["BALTH.DLG"] = _build_dlg(["True()"])
        tmp3 = tempfile.TemporaryDirectory(prefix="cbr-chm-balth-van-")
        self.addCleanup(tmp3.cleanup)
        g_van = Game(Path(tmp3.name), res_van, public=True)
        (g_van.root / "WeiDU.log").write_text("")
        code_v, out_v = run_public(g_van, 370)
        self.assertEqual(0, code_v, out_v)
        self.assertEqual(g_van.original["BALTH.DLG"], g_van.snapshot()["BALTH.DLG"])

    def test_uistrings_survive_l_en_us_wipe_and_unchanged_tab_close_skips_ini_writes(self):
        lua, g, ini, globals_store, _, options_store, _, _, listeners, _, _, _, _ = _boot_runtime()
        self.assertEqual("Challenge Mode", g["uiStrings"]["CBRCHM_Tab"])

        # Simulate L_en_US.LUA replacing uiStrings = {} and getUiString self-key caching
        lua.execute('uiStrings = { CBRCHM_Tab = "CBRCHM_Tab", CBRCHM_Enabled = "CBRCHM_Enabled" }')
        for fn in listeners["trans"]:
            fn()
        self.assertEqual("Challenge Mode", g["uiStrings"]["CBRCHM_Tab"])
        self.assertEqual("Challenge Mode Active", g["uiStrings"]["CBRCHM_Enabled"])

        # Same if main menu reloads or re-initializes
        lua.execute('uiStrings = {}')
        for fn in listeners["menu_loaded"]:
            fn()
        self.assertEqual("Challenge Mode", g["uiStrings"]["CBRCHM_Tab"])
        self.assertEqual("Strict No-Wands Mode (Optional)", g["uiStrings"]["CBRCHM_BlockWands"])

        # Closing EEex_Options without changing options must NOT rewrite INI
        ini_calls = g["_py_ini_set_calls"]
        before = len(ini_calls)
        for oid, opt in options_store.items():
            opt.storage.write(opt.storage, opt, opt._workingValue)
        self.assertEqual(before, len(ini_calls))

        # Changing one option writes only that option
        opt_bw = options_store["CBRCHM_BlockWands"]
        opt_bw.storage.write(opt_bw.storage, opt_bw, 1)
        self.assertEqual(before + 1, len(ini_calls))
        self.assertEqual(("Challenge Mode", "BlockWands", 1), ini_calls[-1])

    def test_idle_ontick_performs_zero_area_los_scans(self):
        lua, g, _, _, _, _, _, portraits, _, obj_game, world, _, _ = _boot_runtime()
        cbrchm = g["CBRCHM"]
        scan_calls = [0]

        class _CountingSprite(_Sprite):
            def countAllOfTypeStringInRange(self, kind, radius):
                scan_calls[0] += 1
                return self._enemies_near

        for slot in range(6):
            portraits[slot] = _CountingSprite(slot + 1, f"PC{slot}", ea=2)

        # 300 ticks out of combat with no Skull Traps / Wish trackers -> 0 LOS scans
        for t in range(100, 400):
            world.m_gameTime = t
            cbrchm.OnTick()
        self.assertEqual(0, scan_calls[0])

        # Cast 1 OOC Skull Trap -> OnTick prunes with <= 1 pass per tick, then returns to 0 once expired
        world.m_gameTime = 400
        cbrchm.OnActionStarted(portraits[0], _Action(95, "SPWI313"))
        scans_after_cast = scan_calls[0]
        world.m_gameTime = 401
        cbrchm.OnTick()
        self.assertLessEqual(scan_calls[0] - scans_after_cast, 6)  # at most 1 scan per portrait (not 2x)

        world.m_gameTime = 490
        cbrchm.OnTick()
        scans_after_expire = scan_calls[0]
        for t in range(491, 550):
            world.m_gameTime = t
            cbrchm.OnTick()
        self.assertEqual(scans_after_expire, scan_calls[0])

    def test_15_options_purity_confirmation_modal_and_companion_sync(self):
        lua = LuaRuntime(unpack_returned_tuples=True)
        g = lua.globals()
        ini = {"Challenge Mode": {}}
        globals_store = {}
        portraits = {0: _Sprite(1, "Charname", ea=2)}
        listeners = {"init": [], "destroy": [], "action": [], "tick": [], "trans": [], "menu_loaded": [], "menu_reloaded": []}
        options_store = {}
        tabs = []
        widgets = {}
        pushed = []
        popped = []
        evals = []
        sync_log = {"czstl": [], "czql": [], "czsxp": [], "xpcap": [], "phys": [], "czstl_opt": []}

        world = type("World", (), {"m_gameTime": 100})()
        obj_game = type("Game", (), {"m_worldTime": world, "m_nCombatCounter": 0, "m_nTimeStopCaster": 0, "m_characters": None})()
        g["_py_world"] = world
        g["_py_game"] = obj_game
        lua.execute("""
        EngineGlobals = {
            g_pBaldurChitin = {
                m_pObjectGame = setmetatable({
                    m_worldTime = setmetatable({}, { __index = function(_, k) return _py_world[k] end }),
                }, { __index = function(_, k) return _py_game[k] end })
            }
        }
        """)
        g["EEex_Active"] = True
        g["uiStrings"] = lua.table()
        g["_py_doFile"] = lambda name: lua.execute((LUA_DIR / f"{name}.lua").read_text(encoding="utf-8"))
        g["_py_getIni"] = lambda sec, key, default: ini.get(sec, {}).get(key, default)
        g["_py_getIniStr"] = lambda sec, key, default: "en_US"
        g["_py_setIni"] = lambda sec, key, val: ini.setdefault(sec, {}).__setitem__(key, val)
        g["_py_display"] = lambda s: None
        g["_py_inCutscene"] = lambda: False
        g["_py_band"] = lambda a, b: int(a) & int(b)
        g["_py_getGlobal"] = lambda k: globals_store.get(k, 0)
        g["_py_setGlobal"] = lambda k, v: globals_store.__setitem__(k, v)
        g["_py_getPortrait"] = lambda idx: portraits.get(int(idx))
        g["_py_getEA"] = lambda s: s.m_typeAI.m_EnemyAlly
        g["_py_udToPtr"] = lambda o: id(o) if o is not None else 0
        g["_py_evalMenu"] = lambda s: (evals.append(s), True)[1]
        g["_py_pushMenu"] = lambda n: pushed.append(n)
        g["_py_popMenu"] = lambda n: popped.append(n)
        g["_py_optRegister"] = lambda oid, opt: options_store.__setitem__(oid, opt)
        g["_py_optGet"] = lambda oid: options_store.get(oid)
        g["_py_optAddTab"] = lambda label, fn: tabs.append((label, fn))
        g["_py_addInit"] = lambda fn: listeners["init"].append(fn)
        g["_py_addDestroy"] = lambda fn: listeners["destroy"].append(fn)
        g["_py_addAction"] = lambda fn: listeners["action"].append(fn)
        g["_py_addTick"] = lambda fn: listeners["tick"].append(fn)
        g["_py_addTrans"] = lambda fn: listeners["trans"].append(fn)
        g["_py_addMenuLoaded"] = lambda fn: listeners["menu_loaded"].append(fn)
        g["_py_addMenuReloaded"] = lambda fn: listeners["menu_reloaded"].append(fn)
        g["_py_recordWidget"] = lambda o: widgets.__setitem__(len(widgets), o)
        g["_py_sync"] = lambda k, v, extra=None: sync_log[k].append((v, extra))

        lua.execute("""
        function Infinity_DoFile(n) return _py_doFile(n) end
        function Infinity_GetINIValue(s, k, d) return _py_getIni(s, k, d) end
        function Infinity_GetINIString(s, k, d) return _py_getIniStr(s, k, d) end
        function Infinity_SetINIValue(s, k, v) return _py_setIni(s, k, v) end
        function Infinity_DisplayString(s) return _py_display(s) end
        function Infinity_GetInCutsceneMode() return _py_inCutscene() end
        function EEex_Menu_Eval(s) return _py_evalMenu(s) end
        function Infinity_PushMenu(n) return _py_pushMenu(n) end
        function Infinity_PopMenu(n) return _py_popMenu(n) end
        function EEex_BAnd(a, b) return _py_band(a, b) end
        function EEex_GameState_GetGlobalInt(k) return _py_getGlobal(k) end
        function EEex_GameState_SetGlobalInt(k, v) return _py_setGlobal(k, v) end
        function EEex_Sprite_GetInPortrait(i) return _py_getPortrait(i) end
        function EEex_Sprite_GetEA(s) return _py_getEA(s) end
        function EEex_UDToPtr(o) return _py_udToPtr(o) end
        EEex_Options_Private_Storage = {}
        EEex_Options_Private_Storage.__index = EEex_Options_Private_Storage
        function EEex_Options_Private_Storage:canReadEarly() return false end
        EEex_Options_Option = {}
        EEex_Options_Option.__index = EEex_Options_Option
        function EEex_Options_Option.new(o) return setmetatable(o or {}, EEex_Options_Option) end
        function EEex_Options_Option:_getDefault() return self.default end
        function EEex_Options_Option:_read() return self.storage:read(self) end
        function EEex_Options_Option:_getWorkingValue() return self._workingValue end
        function EEex_Options_Option:_setWorkingValue(v) self._workingValue = v end
        function EEex_Options_Option:_set(val, fromRead)
            self._workingValue = val
            if not fromRead then self.storage:write(self, val) end
        end
        EEex_Options_ToggleType = { new = function() return {} end }
        EEex_Options_ToggleWidget = { new = function(o) local w = o or {}; _py_recordWidget(w); return w end }
        EEex_Options_ClampedAccessor = { new = function(o) return o end }
        EEex_Options_DisplayEntry = { new = function(o) return o end }
        function EEex_Options_Register(i, o) return _py_optRegister(i, o) end
        function EEex_Options_Get(i) return _py_optGet(i) end
        function EEex_Options_AddTab(l, f) return _py_optAddTab(l, f) end
        function EEex_GameState_AddInitializedListener(f) return _py_addInit(f) end
        function EEex_GameState_AddDestroyedListener(f) return _py_addDestroy(f) end
        function EEex_Action_AddSpriteStartedActionListener(f) return _py_addAction(f) end
        function EEex_Opcode_AddDeferredListsResolvedListener(f) return _py_addTick(f) end
        function EEex_Menu_AddTranslationLoadedListener(f) return _py_addTrans(f) end
        function EEex_Menu_AddAfterMainFileLoadedListener(f) return _py_addMenuLoaded(f) end
        function EEex_Menu_AddAfterMainFileReloadedListener(f) return _py_addMenuReloaded(f) end
        CBRCAP = {
            isEet = true,
            hasBg2Content = true,
            hasToBBalthazar = true,
            hasSodBridge = true,
            hasBaeloth = true,
            hasStaticStrictPotions330 = false,
            hasDragonsHook = true,
            hasEmotionHook = true,
            hasStrictPotionsHook = true,
            hasBackTravelHook = true,
            hasBaelothHook = true,
            hasXpCapsConfig = true,
            hasXpCapsPolicy = true,
        }
        CBREMOEX = function() end
        CBRDVGO = function() end
        CBRPGUNQ = function() end
        CBRARN = { SetConfig = function() return true end }
        CBMEWP = { SyncBackTravel = function() return true end }
        CBMBAE = {}
        CZSTL = { SetEnabled = function(v, fromSync) _py_sync("czstl", v, fromSync) end }
        CZCombatQuickLoot = { SetEnabled = function(v) _py_sync("czql", v) end }
        CZSpellLearnXP = { SetEnabled = function(v) _py_sync("czsxp", v) end }
        CBRPhysRes = { SetEnabled = function(v) _py_sync("phys", v) end }
        function CBMBank_OnCapToggleChanged(v) _py_sync("xpcap", v) end
        """)
        irn_files2 = {}
        irn_dirs2 = set()
        g["_py_irn2_write"] = lambda p, d: (irn_files2.__setitem__(p, d), True)[-1]
        g["_py_irn2_read"] = lambda p: irn_files2.get(p)
        g["_py_irn2_mkdir"] = lambda p: (irn_dirs2.add(p), True)[-1]
        g["_py_irn2_dirExists"] = lambda p: p in irn_dirs2
        g["_py_irn2_copyDir"] = lambda s, d: (irn_dirs2.add(d), True)[-1]
        lua.execute("""
        CBRIRN = {
            _profileRootOverride = "C:\\\\FakeTestDocs\\\\EET",
            _writeOverride = function(p, d) return _py_irn2_write(p, d) end,
            _readOverride = function(p) return _py_irn2_read(p) end,
            _mkdirOverride = function(p) return _py_irn2_mkdir(p) end,
            _dirExistsOverride = function(p) return _py_irn2_dirExists(p) end,
            _copyDirOverride = function(s, d) return _py_irn2_copyDir(s, d) end,
        }
        """)
        lua.execute((LUA_DIR / "M_CBRCHM.lua").read_text(encoding="utf-8"))
        for fn in listeners["init"]:
            fn()
        cbrchm = g["CBRCHM"]
        cols = tabs[0][1]()
        self.assertEqual(12, len(cols[1]))
        self.assertEqual(11, len(cols[2]))
        self.assertEqual(22, len(cbrchm._OPTION_IDS))
        self.assertEqual(18, len(cbrchm.CORE_PURITY_KEYS))
        cbrchm.OnTick()
        self.assertEqual(1, globals_store["CEBG_CHALLENGE_PURE"])
        self.assertEqual(0, globals_store.get("CEBG_CHALLENGE_TAINTED", 0))
        self.assertEqual((1, True), sync_log["czstl"][-1])
        self.assertEqual((1, None), sync_log["czql"][-1])
        self.assertEqual((1, None), sync_log["czsxp"][-1])
        self.assertEqual((True, None), sync_log["xpcap"][-1])
        self.assertEqual((True, None), sync_log["phys"][-1])

        # Turning off optional non-downgrading toggle skips confirmation prompt.
        self.assertFalse(cbrchm.ShouldConfirmTaint("BlockWands", 1))
        self.assertFalse(cbrchm.ShouldConfirmTaint("TimeStopNoHostile", 1))
        self.assertFalse(cbrchm.ShouldConfirmTaint("DungeonPursuit", 1))
        self.assertFalse(cbrchm.ShouldConfirmTaint("BugEmergencyConsole", 1))

        # Turning off any baseline or brutal rule on Gold triggers confirmation prompt.
        for key in (
            "NoCombatQuickLoot", "OncePerSpellLearnXP", "ChapterXpCaps",
            "PhysicalResCap", "StoreVigilance",
            "EmotionNoStack", "LethalDragonMelee", "BridgeSequencers",
            "StrictPotions", "BackTravelClosed", "BaelothSpellbook",
        ):
            self.assertTrue(cbrchm.ShouldConfirmTaint(key, 1), key)
            self.assertFalse(cbrchm.ShouldConfirmTaint(key, 0), key)

        # Title screen (no active portrait) never triggers prompt.
        portraits.clear()
        self.assertFalse(cbrchm.ShouldConfirmTaint("ChapterXpCaps", 1))
        portraits[0] = _Sprite(1, "Charname", ea=2)

        # Cancel keeps PURE=1 and toggle=1.
        g["_py_onToggle"] = lambda: (toggled.append("yes"), cbrchm.SetOption("ChapterXpCaps", 0))
        toggled = []
        warning = cbrchm.MakePurityToggleWarning("ChapterXpCaps", lua.eval("function() return 1 end"))
        do_toggle = lua.eval("function() _py_onToggle() end")
        self.assertTrue(warning(do_toggle))
        self.assertEqual(["CBRCHM_TAINT_CONFIRM"], pushed)
        self.assertEqual(1, len(evals))
        cbrchm.OnConfirmTaintNo()
        self.assertEqual(["CBRCHM_TAINT_CONFIRM"], popped)
        self.assertEqual([], toggled)
        self.assertEqual(1, cbrchm.GetOption("ChapterXpCaps"))
        self.assertEqual(1, globals_store["CEBG_CHALLENGE_PURE"])

        # Confirm executes toggle, syncs companion OFF, and stamps TAINTED=1 permanently.
        self.assertTrue(warning(do_toggle))
        cbrchm.OnConfirmTaintYes()
        self.assertEqual(["yes"], toggled)
        self.assertEqual(0, cbrchm.GetOption("ChapterXpCaps"))
        self.assertEqual((False, None), sync_log["xpcap"][-1])
        self.assertFalse(g["CBMBank_ChallengeCapActive"])
        self.assertEqual(0, globals_store["CEBG_CHALLENGE_PURE"])
        self.assertEqual(1, globals_store["CEBG_CHALLENGE_TAINTED"])
        self.assertEqual(3, globals_store["CEBG_RUN_TIER"])
        self.assertNotIn("tainted", cbrchm.GetTaintConfirmBodyText().lower())
        self.assertNotIn("dreckig", cbrchm.GetTaintConfirmBodyText().lower())

        # Already-tainted save does not prompt again.
        self.assertFalse(cbrchm.ShouldConfirmTaint("StoreVigilance", 1))
        cbrchm.SetOption("StoreVigilance", 0)
        self.assertEqual((0, True), sync_log["czstl"][-1])
        cbrchm.SetOption("NoCombatQuickLoot", 0)
        self.assertEqual((0, None), sync_log["czql"][-1])
        cbrchm.SetOption("OncePerSpellLearnXP", 0)
        self.assertEqual((0, None), sync_log["czsxp"][-1])
        cbrchm.SetOption("PhysicalResCap", 0)
        self.assertEqual((False, None), sync_log["phys"][-1])

        # Reload/destroy resets taintConfirmedInSession.
        for fn in listeners["destroy"]:
            fn()
        self.assertFalse(cbrchm._state.taintConfirmedInSession)
        self.assertIsNone(cbrchm._state.pendingToggleFn)

    def test_370_survives_corrupt_sc_ar6200_and_emits_cbrcap(self):
        with tempfile.TemporaryDirectory(prefix="cbr-370-r16-") as raw:
            corrupt_bcs = b"SC\nNOT_A_VALID_COMPILED_BLOCK\n"
            game = Game(Path(raw), {"M___EEex.lua": b"-- eeex marker\n", "AR6200.BCS": corrupt_bcs}, public=True)
            code, output = run_public(game, 370)
            self.assertEqual(0, code, output)
            self.assertEqual(corrupt_bcs, (game.override / "ar6200.bcs").read_bytes())
            cap_path = game.override / "m_cbrcap.lua"
            self.assertTrue(cap_path.is_file())
            cap_text = cap_path.read_text(encoding="utf-8")
            self.assertIn("CBRCAP", cap_text)
            self.assertIn("isEet", cap_text)
            self.assertIn("hasBg2Content", cap_text)
            self.assertIn("hasXpCapsConfig", cap_text)
            self.assertIn("hasXpCapsPolicy", cap_text)
            self.assertIn("hasXpCapsPolicy = (0 == 1)", cap_text)

    def test_370_cbrcap_checks_bridge_cre_attachment_and_xp_caps_policy(self):
        # P2-09: compiled BCS files without CRE 0x248 attachment and CBMBKCFG without chapter_caps stay false.
        cre_unattached = bytearray(0x2D4); cre_unattached[:8] = b"CRE V1.0"; cre_unattached[0x248:0x250] = b"WTASIGHT"
        cre_fm = bytearray(0x2D4); cre_fm[:8] = b"CRE V1.0"; cre_fm[0x248:0x250] = b"CSR26FMX"
        cre_cm = bytearray(0x2D4); cre_cm[:8] = b"CRE V1.0"; cre_cm[0x248:0x250] = b"CSR26CMX"
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap0-") as raw0:
            g0 = Game(Path(raw0), {
                "M___EEex.lua": b"-- eeex\n",
                "CSR26FMX.BCS": b"SC\n", "CSR26CMX.BCS": b"SC\n",
                "CSR26FMI.CRE": bytes(cre_unattached), "CSR26CMI.CRE": bytes(cre_unattached),
                "CBMBKCFG.lua": b"return { banking = true }\n",
            }, public=True)
            rc0, out0 = run_public(g0, 370)
            self.assertEqual(0, rc0, out0)
            t0 = (g0.override / "m_cbrcap.lua").read_text(encoding="utf-8")
            self.assertIn("hasSodBridge = (0 == 1)", t0)
            self.assertIn("hasXpCapsConfig = (1 == 1)", t0)
            self.assertIn("hasXpCapsPolicy = (0 == 1)", t0)
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap1-") as raw1:
            g1 = Game(Path(raw1), {
                "M___EEex.lua": b"-- eeex\n",
                "CSR26FMX.BCS": b"SC\n", "CSR26CMX.BCS": b"SC\n",
                "CSR26FMI.CRE": bytes(cre_fm), "CSR26CMI.CRE": bytes(cre_cm),
                "CBMBKCFG.lua": b'CBMBank_Config={schema=1,policy="chapter_caps"}\n',
            }, public=True)
            rc1, out1 = run_public(g1, 370)
            self.assertEqual(0, rc1, out1)
            t1 = (g1.override / "m_cbrcap.lua").read_text(encoding="utf-8")
            self.assertIn("hasXpCapsPolicy = (1 == 1)", t1)
            self.assertIn("isSod = (", t1)
        # P2-06: block/line comments mentioning chapter_caps and policy="bg1_sod" must stay false.
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap2-") as raw2:
            g2 = Game(Path(raw2), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'--[[ chapter_caps ]] CBMBank_Config={schema=1,policy="bg1_sod"} --[[ policy="chapter_caps" ]]\n',
            }, public=True)
            rc2, out2 = run_public(g2, 370)
            self.assertEqual(0, rc2, out2)
            t2 = (g2.override / "m_cbrcap.lua").read_text(encoding="utf-8")
            self.assertIn("hasXpCapsPolicy = (0 == 1)", t2)
        # Round 18 P2: oldpolicy="chapter_caps" and --[==[ ... ]==] comments must stay false.
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap3-") as raw3:
            g3 = Game(Path(raw3), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'CBMBank_Config={schema=1,policy="bg1_sod_soa",oldpolicy="chapter_caps"}\n--[==[\npolicy="chapter_caps"\n]==]\n',
            }, public=True)
            rc3, out3 = run_public(g3, 370)
            self.assertEqual(0, rc3, out3)
            t3 = (g3.override / "m_cbrcap.lua").read_text(encoding="utf-8")
            self.assertIn("hasXpCapsPolicy = (0 == 1)", t3)
        # Round 19 P2 #3/#4: truthy `and` override, CBMBank_Config.policy override, other.policy ignored, corrupt BALTH.DLG unavailable.
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap4-") as raw4:
            g4 = Game(Path(raw4), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'CBMBank_Config={schema=1,policy="chapter_caps" and "bg1_sod"}\nother.policy="chapter_caps"\n',
                "BALTH.DLG": b"NOT_A_VALID_DLG_FILE",
            }, public=True)
            rc4, out4 = run_public(g4, 370)
            self.assertEqual(0, rc4, out4)
            t4 = (g4.override / "m_cbrcap.lua").read_text(encoding="utf-8")
            self.assertIn("hasXpCapsPolicy = (0 == 1)", t4)
            self.assertIn("hasToBBalthazar = (1 == 1)", t4)
            self.assertIn("hasBalthazarGate = (0 == 1)", t4)
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap5-") as raw5:
            g5 = Game(Path(raw5), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'CBMBank_Config={schema=1,policy="chapter_caps"}\nCBMBank_Config.policy="bg1_sod"\n',
            }, public=True)
            rc5, out5 = run_public(g5, 370)
            self.assertEqual(0, rc5, out5)
            t5 = (g5.override / "m_cbrcap.lua").read_text(encoding="utf-8")
            self.assertIn("hasXpCapsPolicy = (0 == 1)", t5)
        # Round 20 P2 #5: unrelated local table and dynamic bracket reassignment must stay false.
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap6-") as raw6:
            g6 = Game(Path(raw6), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'CBMBank_Config={policy="bg1_sod"}\nlocal unrelated={policy="chapter_caps"}\n',
            }, public=True)
            rc6, out6 = run_public(g6, 370)
            self.assertEqual(0, rc6, out6)
            t6 = (g6.override / "m_cbrcap.lua").read_text(encoding="utf-8")
            self.assertIn("hasXpCapsPolicy = (0 == 1)", t6)
        # Round 21 P2 #5: nested CBMBank_Config inside unrelated table stays false; ["policy"] inside CBMBank_Config matches.
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap8-") as raw8:
            g8 = Game(Path(raw8), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'CBMBank_Config={policy="bg1_sod"}\nlocal unrelated={CBMBank_Config={policy="chapter_caps"}}\n',
            }, public=True)
            rc8, out8 = run_public(g8, 370)
            self.assertEqual(0, rc8, out8)
            self.assertIn("hasXpCapsPolicy = (0 == 1)", (g8.override / "m_cbrcap.lua").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap9-") as raw9:
            g9 = Game(Path(raw9), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'CBMBank_Config={["policy"]="chapter_caps"}\n',
            }, public=True)
            rc9, out9 = run_public(g9, 370)
            self.assertEqual(0, rc9, out9)
            self.assertIn("hasXpCapsPolicy = (1 == 1)", (g9.override / "m_cbrcap.lua").read_text(encoding="utf-8"))
        # Hardening: local CBMBank_Config and RHS arr["policy"] inside CBMBank_Config must stay false.
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap10-") as raw10:
            g10 = Game(Path(raw10), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'CBMBank_Config={policy="bg1_sod"}\nlocal CBMBank_Config={policy="chapter_caps"}\n',
            }, public=True)
            rc10, out10 = run_public(g10, 370)
            self.assertEqual(0, rc10, out10)
            self.assertIn("hasXpCapsPolicy = (0 == 1)", (g10.override / "m_cbrcap.lua").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap11-") as raw11:
            g11 = Game(Path(raw11), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'CBMBank_Config={policy="bg1_sod",other=arr["policy"]}\n',
            }, public=True)
            rc11, out11 = run_public(g11, 370)
            self.assertEqual(0, rc11, out11)
            self.assertIn("hasXpCapsPolicy = (0 == 1)", (g11.override / "m_cbrcap.lua").read_text(encoding="utf-8"))
        # Round 22 P2 #7: do ... local CBMBank_Config = {}; CBMBank_Config.policy = "chapter_caps" end stays false.
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap12-") as raw12:
            g12 = Game(Path(raw12), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'CBMBank_Config={policy="bg1_sod"}\ndo\n  local CBMBank_Config={}\n  CBMBank_Config.policy="chapter_caps"\nend\n',
            }, public=True)
            rc12, out12 = run_public(g12, 370)
            self.assertEqual(0, rc12, out12)
            self.assertIn("hasXpCapsPolicy = (0 == 1)", (g12.override / "m_cbrcap.lua").read_text(encoding="utf-8"))
        # Verify global CBMBank_Config.policy after do...end block still counts.
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap13-") as raw13:
            g13 = Game(Path(raw13), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'CBMBank_Config={policy="bg1_sod"}\ndo\n  local CBMBank_Config={}\n  CBMBank_Config.policy="bg1_sod"\nend\nCBMBank_Config.policy="chapter_caps"\n',
            }, public=True)
            rc13, out13 = run_public(g13, 370)
            self.assertEqual(0, rc13, out13)
            self.assertIn("hasXpCapsPolicy = (1 == 1)", (g13.override / "m_cbrcap.lua").read_text(encoding="utf-8"))


        # Round 23 P2 #7: receiver-qualified backup.CBMBank_Config and uncalled function must stay false.
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap14-") as raw14:
            g14 = Game(Path(raw14), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'CBMBank_Config={policy="bg1_sod"}\nbackup.CBMBank_Config={policy="chapter_caps"}\nfunction unused() CBMBank_Config={policy="chapter_caps"} end\n',
            }, public=True)
            rc14, out14 = run_public(g14, 370)
            self.assertEqual(0, rc14, out14)
            self.assertIn("hasXpCapsPolicy = (0 == 1)", (g14.override / "m_cbrcap.lua").read_text(encoding="utf-8"))

        # Round 24 P2 #2: uncalled function inside CBMBank_Config table and shadowed local _G must stay false.
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap15-") as raw15:
            g15 = Game(Path(raw15), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'CBMBank_Config = {\n  policy = "bg1_sod",\n  f = function() local x = 0; policy = "chapter_caps" end\n}\n',
            }, public=True)
            rc15, out15 = run_public(g15, 370)
            self.assertEqual(0, rc15, out15)
            self.assertIn("hasXpCapsPolicy = (0 == 1)", (g15.override / "m_cbrcap.lua").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="cbr-370-cap16-") as raw16:
            g16 = Game(Path(raw16), {
                "M___EEex.lua": b"-- eeex\n",
                "CBMBKCFG.lua": b'CBMBank_Config = { policy = "bg1_sod" }\nlocal _G = {}\n_G.CBMBank_Config = { policy = "chapter_caps" }\n',
            }, public=True)
            rc16, out16 = run_public(g16, 370)
            self.assertEqual(0, rc16, out16)
            self.assertIn("hasXpCapsPolicy = (0 == 1)", (g16.override / "m_cbrcap.lua").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
