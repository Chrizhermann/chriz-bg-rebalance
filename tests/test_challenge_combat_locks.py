"""Offline ARE audit, lupa runtime, and real WeiDU tests for Component 372 (Rule #24)."""
from __future__ import annotations

import os
import struct
import tempfile
import unittest
from pathlib import Path

from lupa import LuaRuntime

from tests.test_cloud_forms import Game, ROOT
from tests.test_release_components import run_public


LUA_DIR = ROOT / "chriz-bg-rebalance/lua"
REF_GAME = Path(os.environ.get("BG_GAME_DIR", r"C:\Games\Baldur's Gate II Enhanced Edition modded"))


class _ResField:
    def __init__(self, v):
        self._v = v

    def get(self):
        return self._v


class _PtrList:
    def __init__(self, items):
        self.items = list(items)

    @property
    def m_nCount(self):
        return len(self.items)


class _Action:
    def __init__(self, action_id, target_obj=None, target_id=None):
        self.m_actionID = action_id
        self.m_targetObject = target_obj
        self.m_targetID = target_id
        self.m_specificID = 0
        self.m_string1 = None


class _Trigger:
    def __init__(self, name, ttype=2, flags=0, dest="", left=10, top=20, ptr=1000):
        self.m_objectType = 0x41
        self.m_triggerType = ttype
        self.m_scriptName = _ResField(name)
        self.m_rBounding = type("Box", (), {"left": left, "top": top})()
        self.m_newEntryPoint = type("EP", (), {"_ptr": ptr})()
        self._destArea = dest
        self._ptr = ptr
        self._init_flags = flags
        self.draw_poly_calls = []

    def SetDrawPoly(self, val):
        self.draw_poly_calls.append(int(val))


class _Sprite:
    def __init__(self, sid, ea=2, hp=40, state=0, area=None, active=1):
        self.m_id = sid
        self.m_active = active
        self.m_objectType = 0x31
        self.m_typeAI = type("AI", (), {"m_EnemyAlly": ea, "m_Class": 1})()
        self.m_liveTypeAI = self.m_typeAI
        self.m_baseStats = type("BS", (), {"m_generalState": state, "m_hitPoints": hp})()
        self.m_derivedStats = type("DS", (), {"m_nPuppetMasterId": 0})()
        self.m_pArea = area
        self.m_curAction = None
        self.cleared = 0

    def virtual_ClearActions(self, flag):
        self.cleared += 1
        self.m_curAction = None


class _Area:
    def __init__(self, resref, triggers=None, hostiles=None, combat_counter=0):
        self.m_resref = _ResField(resref)
        self.m_combatCounter = combat_counter
        self._triggers = list(triggers or [])
        self._hostiles = list(hostiles or [])
        self.m_lVertSortBack = _PtrList([100 + i for i in range(len(self._triggers))])
        self.m_lVertSort = _PtrList([200 + i for i in range(len(self._hostiles))])
        self.m_lVertSortUnder = _PtrList([])
        self.vars = {}


def _boot_combat_locks(*, with_chm=False, load_arn_first=False, init_ini=None, bgee_only=False):
    lua = LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    ini = {"Challenge Mode": dict(init_ini or {})}
    globals_store = {}
    displays = []
    options_store = {}
    tabs = []
    portraits = {}
    listeners = {"init": [], "destroy": [], "action": [], "tick": [], "trans": [], "menu_loaded": [], "menu_reloaded": []}
    proj_mutators = []
    mem_u32 = {}
    live_objects = {}
    state = {"area": None, "combat_trigger": False, "see_hostile": False, "in_cutscene": False}

    world = type("World", (), {"m_gameTime": 100})()
    obj_game = type("Game", (), {"m_worldTime": world, "m_nCombatCounter": 0, "m_nTimeStopCaster": 0, "m_characters": None})()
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
    CGameObjectType = { TRIGGER = 0x41, SPRITE = 0x31 }
    EEex_Projectile_DecodeSource = {
        CGameSprite_Spell = 1,
        CGameSprite_SpellPoint = 2,
        CGameSprite_Swing = 3,
        CGameSprite_UseItem = 4,
        CGameSprite_UseItemPoint = 5,
        CGameAIBase_ForceSpell = 6,
        CGameAIBase_ForceSpellPoint = 7,
        CGameAIBase_FireSpell = 8,
        CGameAIBase_FireSpellPoint = 9,
        CGameAIBase_FireItem = 10,
        CGameAIBase_FireItemPoint = 11,
        CGameEffect_FireSpell = 12,
        CGameEffectCastingGlow_ApplyEffect = 99,
    }
    EEex_Projectile_Type = {
        CProjectile = 0x2,
        CProjectileAmbiant = 0x4,
        CProjectileArea = 0x8,
        CProjectileBAM = 0x10,
        CProjectileInstant = 0x400,
        CProjectileSpellHit = 0x40000,
        CProjectileTravelDoor = 0x80000,
    }
    """)

    g["EEex_Active"] = True
    g["uiStrings"] = lua.table()

    def do_file(name):
        if name == "CBRCHM" and not with_chm:
            raise FileNotFoundError("CBRCHM not installed")
        src = (LUA_DIR / f"{name}.lua").read_text(encoding="utf-8")
        if name == "CBRARD" and bgee_only:
            src = src.replace("CBRARD.BGEE_ONLY = CBRARD.BGEE_ONLY or false", "CBRARD.BGEE_ONLY = true")
        lua.execute(src)

    g["_py_doFile"] = do_file
    g["_py_getIni"] = lambda sec, key, default: ini.get(sec, {}).get(key, default)
    g["_py_setIni"] = lambda sec, key, val: ini.setdefault(sec, {}).__setitem__(key, val)
    g["_py_display"] = lambda s: displays.append(s)
    g["_py_inCutscene"] = lambda: state["in_cutscene"]
    g["_py_band"] = lambda a, b: int(a) & int(b)
    g["_py_getGlobal"] = lambda k: globals_store.get(k, 0)
    g["_py_setGlobal"] = lambda k, v: globals_store.__setitem__(k, v)
    g["_py_getPortrait"] = lambda idx: portraits.get(int(idx))
    g["_py_getEA"] = lambda s: s.m_typeAI.m_EnemyAlly
    g["_py_getState"] = lambda s: s.m_baseStats.m_generalState
    g["_py_udToPtr"] = lambda o: getattr(o, "_ptr", id(o)) if o is not None else 0
    g["_py_readU32"] = lambda addr: mem_u32.get(int(addr))
    g["_py_writeU32"] = lambda addr, val: mem_u32.__setitem__(int(addr), int(val))
    g["_py_getVisibleArea"] = lambda: state["area"]
    g["_py_getAreaVar"] = lambda a, k: a.vars.get(k, 0)
    g["_py_setAreaVar"] = lambda a, k, v: a.vars.__setitem__(k, int(v))

    def get_obj(oid):
        oid = int(oid)
        if oid in live_objects:
            return live_objects[oid]
        a = state["area"]
        if a is not None:
            if 100 <= oid < 100 + len(a._triggers):
                return a._triggers[oid - 100]
            if 200 <= oid < 200 + len(a._hostiles):
                return a._hostiles[oid - 200]
        return None

    g["_py_getObj"] = get_obj
    g["_py_isSprite"] = lambda obj, allow_dead=False: isinstance(obj, _Sprite) and (allow_dead or (obj.m_baseStats.m_generalState & 0xFC0) == 0)
    g["_py_projType"] = lambda p: getattr(p, "_ptype", 0x10)

    def eval_trigger(expr, sp):
        if "CombatCounterGT" in expr:
            return state["combat_trigger"]
        if "See([EVILCUTOFF])" in expr:
            return state["see_hostile"]
        return False

    g["_py_evalTrigger"] = eval_trigger

    def iterate_list(lst, fn):
        if lst is None:
            return
        items = lst.items if hasattr(lst, "items") else list(lst.values())
        for el in items:
            if fn(el) is True:
                break

    g["_py_iterate"] = iterate_list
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
    g["_py_regProjMut"] = lambda name: proj_mutators.append(name)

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
    function EEex_Sprite_GetState(s) return _py_getState(s) end
    function EEex_UDToPtr(o) return _py_udToPtr(o) end
    function EEex_ReadU32(a) return _py_readU32(a) end
    function EEex_Write32(a, v) return _py_writeU32(a, v) end
    function EEex_Area_GetVisible() return _py_getVisibleArea() end
    function EEex_Area_GetVariableInt(a, k) return _py_getAreaVar(a, k) end
    function EEex_Area_SetVariableInt(a, k, v) return _py_setAreaVar(a, k, v) end
    function EEex_GameObject_Get(id) return _py_getObj(id) end
    function EEex_GameObject_IsSprite(o, ad) return _py_isSprite(o, ad) end
    function EEex_Projectile_GetType(p) return _py_projType(p) end
    function EEex_Trigger_EvalConditionalStringAsAIBase(e, s) return _py_evalTrigger(e, s) end
    function EEex_Utility_IterateCPtrList(l, fn) return _py_iterate(l, fn) end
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
    function EEex_Projectile_RegisterGlobalMutator(n) return _py_regProjMut(n) end

    EEex_Options_Private_Storage = {}
    EEex_Options_Private_Storage.__index = EEex_Options_Private_Storage
    function EEex_Options_Private_Storage:canReadEarly() return false end
    EEex_Options_Option = {}
    EEex_Options_Option.__index = EEex_Options_Option
    function EEex_Options_Option.new(o) o = o or {}; setmetatable(o, EEex_Options_Option); return o end
    function EEex_Options_Option:_getDefault() return self.default end
    function EEex_Options_Option:_read() return self.storage:read(self) end
    function EEex_Options_Option:_set(val, _) self._workingValue = val; self.storage:write(self, val) end
    EEex_Options_ToggleType = { new = function() return {} end }
    EEex_Options_ToggleWidget = { new = function() return {} end }
    EEex_Options_ClampedAccessor = { new = function(o) return o end }
    EEex_Options_DisplayEntry = { new = function(o) return o end }
    """)

    bgse_calls = []
    g["_py_bgseSet"] = lambda v: bgse_calls.append(bool(v))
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
    _bgseArenaApi = { setEnabled = function(_, v) _py_bgseSet(v) end }
    """)

    order = ["M_CBRARN", "M_CBRCHM"] if load_arn_first else ["M_CBRCHM", "M_CBRARN"]
    for boot in order:
        if boot == "M_CBRCHM" and not with_chm:
            continue
        lua.execute((LUA_DIR / f"{boot}.lua").read_text(encoding="utf-8"))
    for fn in listeners["init"]:
        fn()

    def set_area(area):
        state["area"] = area
        for tr in area._triggers:
            mem_u32[tr._ptr + 0x20] = tr._init_flags
        for p in portraits.values():
            p.m_pArea = area

    def tick(t=None):
        if t is not None:
            world.m_gameTime = t
        for fn in listeners["tick"]:
            fn()

    def fire_action(sprite, action):
        for fn in listeners["action"]:
            fn(sprite, action)

    return {
        "lua": lua,
        "g": g,
        "world": world,
        "game": obj_game,
        "ini": ini,
        "globals": globals_store,
        "displays": displays,
        "options": options_store,
        "tabs": tabs,
        "portraits": portraits,
        "listeners": listeners,
        "proj_mutators": proj_mutators,
        "mem": mem_u32,
        "live_objects": live_objects,
        "state": state,
        "bgse_calls": bgse_calls,
        "set_area": set_area,
        "tick": tick,
        "fire_action": fire_action,
    }


class CombatLocksTests(unittest.TestCase):
    def test_are_reference_integrity_against_eet_install(self):
        if not (REF_GAME / "chitin.key").is_file():
            self.skipTest("Read-only EET reference game not present")

        key_bytes = (REF_GAME / "chitin.key").read_bytes()
        nbif, nres, obif, ores = struct.unpack_from("<IIII", key_bytes, 8)
        bifs = []
        for i in range(nbif):
            _, off, nl, _ = struct.unpack_from("<IIHH", key_bytes, obif + i * 12)
            bifs.append(key_bytes[off : off + nl].rstrip(b"\x00").decode("latin-1", "replace"))
        are_locs = {}
        for i in range(nres):
            at = ores + i * 14
            rtype, loc = struct.unpack_from("<HI", key_bytes, at + 8)
            if rtype == 0x3F2:
                name = key_bytes[at : at + 8].split(b"\x00")[0].decode("latin-1", "replace").upper()
                are_locs[name] = loc
        bif_cache = {}

        def read_are(area_res):
            ov = REF_GAME / "override" / f"{area_res}.ARE"
            if ov.is_file():
                return ov.read_bytes()
            loc = are_locs.get(area_res.upper())
            if loc is None:
                return None
            bidx = (loc >> 20) & 0xFFF
            fidx = loc & 0x3FFF
            bb = bif_cache.get(bidx)
            if bb is None:
                bb = (REF_GAME / bifs[bidx]).read_bytes()
                bif_cache[bidx] = bb
            _, _, foff = struct.unpack_from("<III", bb, 8)
            _, roff, rsz, _ = struct.unpack_from("<IIII", bb, foff + fidx * 16)
            return bb[roff : roff + rsz]

        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.execute((LUA_DIR / "CBRARD.lua").read_text(encoding="utf-8"))
        tables = lua.globals().CBRARD.BuildTables(False)

        def parse_regions(area_res):
            raw = read_are(area_res)
            self.assertIsNotNone(raw, f"Missing ARE {area_res}")
            _, _, reg_cnt, reg_off = struct.unpack_from("<IHHI", raw, 0x54)
            out = {}
            for i in range(reg_cnt):
                at = reg_off + 0xC4 * i
                name = raw[at : at + 32].split(b"\0")[0].rstrip(b" ").decode("latin-1", "replace").upper()
                rtype = struct.unpack_from("<H", raw, at + 0x20)[0]
                dest = raw[at + 0x38 : at + 0x40].split(b"\0")[0].rstrip(b" ").decode("latin-1", "replace").upper()
                out.setdefault(name, []).append((rtype, dest))
            return out

        never = set(tables.neverTouch.keys())
        hubs = set(tables.hubs.keys())

        # Boss arenas: every area & trigger matches exact EET type (1 or 2).
        for area_key, spec in tables.boss.items():
            self.assertNotIn(area_key, never, f"Boss area {area_key} is in NEVER_TOUCH")
            regs = parse_regions(area_key)
            for tname in spec.type2.keys():
                self.assertIn(tname, regs, f"{area_key} missing type-2 trigger {tname}")
                self.assertTrue(any(rt == 2 for rt, _ in regs[tname]), f"{area_key}:{tname} is not type 2")
            for tname in spec.type1.keys():
                self.assertIn(tname, regs, f"{area_key} missing type-1 portal {tname}")
                self.assertTrue(any(rt == 1 for rt, _ in regs[tname]), f"{area_key}:{tname} is not type 1")

        # Core dungeons: every area & explicit type-1 portal exists.
        for area_key, spec in tables.dungeons.items():
            self.assertNotIn(area_key, never, f"Dungeon area {area_key} is in NEVER_TOUCH")
            self.assertNotIn(area_key, tables.boss, f"Overlap between boss and dungeon: {area_key}")
            regs = parse_regions(area_key)
            for tname in spec.type1.keys():
                self.assertIn(tname, regs, f"{area_key} missing dungeon type-1 portal {tname}")
                self.assertTrue(any(rt == 1 for rt, _ in regs[tname]), f"{area_key}:{tname} is not type 1")

        # Curated dungeon pursuit pairs: must be type 2 and never target a peaceful hub or excluded area.
        for area_key, trigs in tables.pursuit.items():
            self.assertNotIn(area_key, never, f"Pursuit area {area_key} is in NEVER_TOUCH")
            regs = parse_regions(area_key)
            for tname in trigs.keys():
                self.assertIn(tname, regs, f"Pursuit {area_key} missing {tname}")
                t2 = [dest for rt, dest in regs[tname] if rt == 2]
                self.assertTrue(t2, f"Pursuit {area_key}:{tname} is not type 2")
                for dest in t2:
                    self.assertNotIn(dest, hubs, f"Pursuit {area_key}:{tname} targets peaceful hub {dest}")
                    self.assertNotIn(dest, never, f"Pursuit {area_key}:{tname} targets excluded {dest}")

        # Verify BGEE-only aliasing avoids BG2 AR* collisions.
        bgee_tables = lua.globals().CBRARD.BuildTables(True)
        self.assertIn("AR5405", bgee_tables.boss)
        self.assertIn("AR1002", bgee_tables.boss)
        self.assertIn("DOOR1003", bgee_tables.boss["AR1002"].type2)
        self.assertNotIn("AR1203", bgee_tables.boss)  # BG2 Firkraag absent on standalone BG:EE

    def test_boss_arena_type2_type1_preexisting_0x100_and_anti_spam(self):
        env = _boot_combat_locks(with_chm=False)
        pc = _Sprite(1, ea=2, hp=50)
        env["portraits"][0] = pc
        boss = _Sprite(2, ea=255, hp=200)
        # AR3020 Demogorgon: TRAN3019 (type 1 active), TRAN3000 (type 1 pre-disabled 0x100), INFO_OTHER (ignored)
        t_portal = _Trigger("TRAN3019", ttype=1, flags=0x400, ptr=1000)
        t_pre = _Trigger("TRAN3000", ttype=1, flags=0x504, ptr=2000)
        t_info = _Trigger("Bell Info", ttype=1, flags=0x0, ptr=3000)
        area = _Area("AR3020", triggers=[t_portal, t_pre, t_info], hostiles=[boss])
        env["set_area"](area)

        # Out of combat: nothing locked.
        env["tick"](101)
        self.assertEqual(0x400, env["mem"][1000 + 0x20])
        self.assertEqual(0x504, env["mem"][2000 + 0x20])

        # Combat starts: TRAN3019 locked (0x500), TRAN3000 stays state=2 (pre-deactivated), Bell Info untouched.
        env["state"]["combat_trigger"] = True
        env["tick"](102)
        self.assertEqual(0x500, env["mem"][1000 + 0x20])
        self.assertEqual(0x504, env["mem"][2000 + 0x20])
        self.assertEqual(0x0, env["mem"][3000 + 0x20])
        self.assertEqual(1, len(env["displays"]))

        # Sight drops / invisibility while boss still lives: MUST STAY LOCKED (no timer escape loophole!).
        env["state"]["combat_trigger"] = False
        env["state"]["see_hostile"] = False
        env["tick"](400)
        self.assertEqual(0x500, env["mem"][1000 + 0x20])

        # Boss dies: TRAN3019 unlocks back to 0x400, pre-disabled TRAN3000 remains 0x504!
        boss.m_baseStats.m_hitPoints = 0
        env["tick"](401)
        self.assertEqual(0x400, env["mem"][1000 + 0x20])
        self.assertEqual(0x504, env["mem"][2000 + 0x20])

        # Anti-spam cooldown: re-locking within 225 ticks (e.g. tick 410 vs 102 -> >225 so fires once, then 420 muted)
        boss.m_baseStats.m_hitPoints = 100
        env["state"]["combat_trigger"] = True
        env["tick"](410)
        self.assertEqual(2, len(env["displays"]))
        boss.m_baseStats.m_hitPoints = 0
        env["tick"](415)
        boss.m_baseStats.m_hitPoints = 100
        env["tick"](420)
        self.assertEqual(0x500, env["mem"][1000 + 0x20])
        self.assertEqual(2, len(env["displays"]))  # still muted within 225-tick cooldown

    def test_core_dungeon_1_round_lock_and_no_unseen_softlock(self):
        env = _boot_combat_locks(with_chm=False)
        pc = _Sprite(1, ea=2, hp=50)
        env["portraits"][0] = pc
        unseen_goblin = _Sprite(2, ea=255, hp=20)
        t_up = _Trigger("TRAN1303", ttype=2, flags=0x4, dest="AR1303", ptr=1000)
        area = _Area("AR1302", triggers=[t_up], hostiles=[unseen_goblin])
        env["set_area"](area)

        # Enemy spotted at tick 100 -> locked for 90 ticks (until 190).
        env["state"]["see_hostile"] = True
        env["tick"](100)
        self.assertTrue(env["mem"][1000 + 0x20] & 0x100)

        # Enemy contact breaks at tick 105: stays locked through tick 189 even without sight!
        env["state"]["see_hostile"] = False
        env["tick"](189)
        self.assertTrue(env["mem"][1000 + 0x20] & 0x100)

        # At tick 190 (full 1 round of calm): unlocks EVEN THOUGH unseen_goblin is still alive in another wing!
        env["tick"](190)
        self.assertFalse(env["mem"][1000 + 0x20] & 0x100)

        # Offensive party action also locks dungeon exit for 1 round.
        env["fire_action"](pc, _Action(3, target_obj=unseen_goblin))
        self.assertTrue(env["mem"][1000 + 0x20] & 0x100)
        env["tick"](279)
        self.assertTrue(env["mem"][1000 + 0x20] & 0x100)
        env["tick"](280)
        self.assertFalse(env["mem"][1000 + 0x20] & 0x100)

    def test_open_exit_level1_flee_allowed_attack_bind_and_projectile_gate(self):
        env = _boot_combat_locks(with_chm=False)
        pc = _Sprite(1, ea=2, hp=20)
        ally = _Sprite(3, ea=2, hp=20)
        foe = _Sprite(2, ea=255, hp=30)
        env["portraits"][0] = pc
        area = _Area("BG2800", triggers=[], hostiles=[foe])  # open wilderness
        env["set_area"](area)
        foe.m_pArea = area
        env["state"]["see_hostile"] = True
        env["tick"](100)

        # Level-1 retreat without attacking: LeaveArea (91) & LeaveAreaName (93) NOT cancelled!
        env["fire_action"](pc, _Action(91))
        env["fire_action"](pc, _Action(93))
        self.assertEqual(0, pc.cleared)

        # Self-buff / ally heal does NOT bind open exits.
        env["fire_action"](pc, _Action(31, target_obj=pc))
        env["fire_action"](pc, _Action(31, target_obj=ally))
        env["fire_action"](pc, _Action(91))
        self.assertEqual(0, pc.cleared)

        # Attacking enemy binds open exits for 1 round (90 ticks, no combat reset).
        env["fire_action"](pc, _Action(3, target_obj=foe))
        env["fire_action"](pc, _Action(91))
        self.assertEqual(1, pc.cleared)
        env["fire_action"](pc, _Action(93))
        self.assertEqual(2, pc.cleared)

        # After 90 ticks (tick 190), exit is free again.
        env["tick"](190)
        env["fire_action"](pc, _Action(91))
        self.assertEqual(2, pc.cleared)

        # Incoming hostile travelling projectile holds open exit until impact!
        proj = type("Proj", (), {"m_id": 777, "_ptype": 0x10})()
        env["live_objects"][777] = proj
        mut = env["g"].CBRARN_ProjObserver
        mut.projectileMutator(env["lua"].table_from({
            "originatingSprite": foe,
            "decodeSource": 1,  # CGameSprite_Spell
            "projectile": proj,
        }))
        env["fire_action"](pc, _Action(91))
        self.assertEqual(3, pc.cleared)

        # Projectile impacts (object disappears) -> exit clears immediately!
        del env["live_objects"][777]
        env["tick"](192)
        env["fire_action"](pc, _Action(91))
        self.assertEqual(3, pc.cleared)

        # Passive / instant / melee-base CProjectile (0x2) and player projectiles NEVER block.
        for ptype in (0x2, 0x400):
            non_trav = type("Proj", (), {"m_id": 778, "_ptype": ptype})()
            env["live_objects"][778] = non_trav
            mut.projectileMutator(env["lua"].table_from({
                "originatingSprite": foe,
                "decodeSource": 1,
                "projectile": non_trav,
            }))
        mut.projectileMutator(env["lua"].table_from({
            "originatingSprite": pc,
            "decodeSource": 3,
            "projectile": type("Proj", (), {"m_id": 779, "_ptype": 0x10})(),
        }))
        env["fire_action"](pc, _Action(91))
        self.assertEqual(3, pc.cleared)

        # Live-engine m_id == -1 projectile tracked by pointer in m_lVertSortFlight prunes immediately on impact!
        flight_proj = type("Proj", (), {"m_id": -1, "_ptr": 9001, "_ptype": 0x10})()
        area.m_lVertSortFlight = _PtrList([888])
        env["live_objects"][888] = flight_proj
        mut.projectileMutator(env["lua"].table_from({
            "originatingSprite": foe,
            "decodeSource": 1,
            "projectile": flight_proj,
        }))
        env["tick"](193)  # seenInArea becomes true while airborne in m_lVertSortFlight
        env["fire_action"](pc, _Action(91))
        self.assertEqual(4, pc.cleared)
        # Projectile impacts and leaves m_lVertSortFlight -> unlocks IMMEDIATELY on next tick (long before 36-tick ceiling!)
        area.m_lVertSortFlight = _PtrList([])
        del env["live_objects"][888]
        env["tick"](194)
        env["fire_action"](pc, _Action(91))
        self.assertEqual(4, pc.cleared)

    def test_native_0x200_pursuit_hub_protection_and_restore(self):
        env = _boot_combat_locks(with_chm=True, load_arn_first=True)
        # Only ONE Challenge Mode tab registered even when M_CBRARN loaded before M_CBRCHM!
        self.assertEqual(1, len(env["tabs"]))
        self.assertEqual("CBRARN", env["g"]._cebgArenaLockOwner)
        self.assertIn(False, env["bgse_calls"])

        pc = _Sprite(1, ea=2, hp=50)
        env["portraits"][0] = pc
        # AR1201 Windspear L1: TRAN1202 (pursuit pair, starts 0xa04 = 0x200 set) & TRAN1200 (hub/outside)
        t_dgn = _Trigger("TRAN1202", ttype=2, flags=0xA04, dest="AR1202", ptr=1000)
        t_hub = _Trigger("TRAN0300", ttype=2, flags=0x4, dest="AR0300", ptr=2000)  # peaceful hub dest
        area = _Area("AR1201", triggers=[t_dgn, t_hub], hostiles=[])
        env["set_area"](area)
        env["tick"](101)

        # Curated dungeon pair has 0x200 cleared; hub exit has 0x200 forced ON!
        self.assertEqual(0x804, env["mem"][1000 + 0x20])
        self.assertEqual(0x204, env["mem"][2000 + 0x20])

        # Disabling DungeonPursuit restores TRAN1202 back to 0xa04 WITHOUT tainting CEBG_CHALLENGE_PURE!
        env["g"].CBRCHM.SetOption("DungeonPursuit", 0)
        self.assertEqual(0xA04, env["mem"][1000 + 0x20])
        self.assertEqual(0x204, env["mem"][2000 + 0x20])  # hub protection stays active while SyncArenaLocks=1
        self.assertEqual(1, env["globals"].get("CEBG_CHALLENGE_PURE", 0))
        self.assertEqual(0, env["globals"].get("CEBG_CHALLENGE_TAINTED", 0))

        # Disabling Master Enabled restores hub bit too AND taints purity.
        env["g"].CBRCHM.SetOption("Enabled", 0)
        self.assertEqual(0x4, env["mem"][2000 + 0x20])
        self.assertEqual(0, env["globals"].get("CEBG_CHALLENGE_PURE", 1))
        self.assertEqual(1, env["globals"].get("CEBG_CHALLENGE_TAINTED", 0))

        # AR0028 (Spellhold dream) is never touched even when re-enabled.
        env["g"].CBRCHM.SetOption("Enabled", 1)
        t_dream = _Trigger("DEMONDOOR", ttype=2, flags=0x0, dest="AR0012", ptr=3000)
        env["set_area"](_Area("AR0028", triggers=[t_dream], hostiles=[_Sprite(9, ea=255, hp=10)]))
        env["state"]["combat_trigger"] = True
        env["tick"](200)
        self.assertEqual(0x0, env["mem"][3000 + 0x20])

    def test_game_destroyed_unlocks_and_restores(self):
        env = _boot_combat_locks(with_chm=False)
        pc = _Sprite(1, ea=2, hp=50)
        env["portraits"][0] = pc
        foe = _Sprite(2, ea=255, hp=50)
        t_exit = _Trigger("TRAN1202", ttype=2, flags=0x204, dest="AR1202", ptr=1000)
        env["set_area"](_Area("AR1203", triggers=[t_exit], hostiles=[foe]))
        env["state"]["combat_trigger"] = True
        env["tick"](101)
        self.assertEqual(0x304, env["mem"][1000 + 0x20])
        for fn in env["listeners"]["destroy"]:
            fn()
        self.assertEqual(0x204, env["mem"][1000 + 0x20])
        self.assertIsNone(env["g"]._cebgArenaLockOwner)

    def test_weidu_install_uninstall_standalone_and_with_370(self):
        # 1. Refuses without EEex
        with tempfile.TemporaryDirectory(prefix="cbr-372-no-eeex-") as td:
            g = Game(Path(td), {"SPELL.IDS": b"IDS V1.0\n"}, public=True)
            code, out = run_public(g, 372)
            self.assertNotIn("SUCCESSFULLY INSTALLED", out)

        # 2. BG2:EE / EET standalone 372 install + exact uninstall (BGEE_ONLY stays false)
        with tempfile.TemporaryDirectory(prefix="cbr-372-eet-") as td:
            g = Game(Path(td), {"M___EEex.lua": b"-- eeex\n", "SPELL.IDS": b"IDS V1.0\n"}, public=True)
            code, out = run_public(g, 372)
            self.assertEqual(0, code, out)
            self.assertIn("SUCCESSFULLY INSTALLED", out)
            self.assertTrue((g.override / "CBRARD.lua").is_file())
            self.assertTrue((g.override / "CBRARN.lua").is_file())
            self.assertTrue((g.override / "M_CBRARN.lua").is_file())
            self.assertIn("CBRARD.BGEE_ONLY = CBRARD.BGEE_ONLY or false", (g.override / "CBRARD.lua").read_text(encoding="utf-8"))
            # Coexist with 370
            code370, out370 = run_public(g, 370)
            self.assertEqual(0, code370, out370)
            self.assertIn("SUCCESSFULLY INSTALLED", out370)
            code_u1, out_u1 = run_public(g, 370, uninstall=True)
            self.assertEqual(0, code_u1, out_u1)
            code_u2, out_u2 = run_public(g, 372, uninstall=True)
            self.assertEqual(0, code_u2, out_u2)
            self.assertEqual(g.original, g.snapshot())


if __name__ == "__main__":
    unittest.main()
