"""Comprehensive offline tests for Packages 2 & 3 (Rebalance 110, 301, 331, 370).

Covers CBRIRN, CBRRUN, CBRCRT, CBRCHM extensions, M_CBRDVG/M_CBREMO/M_CBRPGU
live-toggle hooks, Codex review regressions, and a portable WeiDU scan against
CIR v1.1.2's flir_campaign_runtime_scan_ui rules.
"""
from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path


def _make_valid_gam(wt: int = 0, extra: bytes = b"", sig: bytes = b"GAMEV2.0", n_vars: int = 0) -> bytes:
    cre_off = 0xB4 + 0x160
    cre_size = 0x2D4
    vars_off = cre_off + cre_size
    buf = bytearray(vars_off + n_vars * 84)
    buf[0:8] = sig
    struct.pack_into("<I", buf, 0x08, wt)
    struct.pack_into("<II", buf, 0x20, 0xB4, 1)
    struct.pack_into("<II", buf, 0x30, 0, 0)
    struct.pack_into("<II", buf, 0x38, vars_off, n_vars)
    struct.pack_into("<III", buf, 0x4C, 0, vars_off + n_vars * 84, 100)
    if sig in (b"GAMEV2.0", b"GAMEV2.1"):
        struct.pack_into("<II", buf, 0x6C, vars_off + n_vars * 84, 0)
        struct.pack_into("<II", buf, 0x78, vars_off + n_vars * 84, 0)
    struct.pack_into("<II", buf, 0xB4 + 0x04, cre_off, cre_size)
    buf[cre_off:cre_off + 8] = b"CRE V1.0"
    if extra:
        buf.extend(extra)
    return bytes(buf)


def _make_sav(payload: bytes = b"testpayload", level: int = -1) -> bytes:
    comp = zlib.compress(payload, level)
    name = b"BALDUR.ARE\x00"
    return (
        b"SAV V1.0"
        + struct.pack("<I", len(name))
        + name
        + struct.pack("<II", len(payload), len(comp))
        + comp
    )

from lupa import LuaRuntime

from tests.test_cloud_forms import Game, ROOT
from tests.test_release_components import run_public


LUA_DIR = ROOT / "chriz-bg-rebalance/lua"
REF_WEIDU = ROOT / "weidu.exe"


# Exact copy of flir_campaign_runtime_mask/comments/calls/mask_method/scan_ui from
# CIR v1.1.2 lib/campaign_runtime.tpa so CI stays 100% portable without skipping.
_EMBEDDED_CIR_SCAN_TPA = r"""
DEFINE_PATCH_MACRO flir_campaign_runtime_mask BEGIN
  INNER_PATCH_SAVE flir_rt_mask ~%MATCH0%~ BEGIN
    REPLACE_TEXTUALLY CASE_SENSITIVE ~[^%LNL%%MNL%]~ ~#~
  END
END

DEFINE_PATCH_MACRO flir_campaign_runtime_mask_comments BEGIN
  SET flir_rt_open = INDEX_BUFFER (~--\[=*\[~)
  WHILE flir_rt_open >= 0 BEGIN
    SET flir_rt_level = 0
    WHILE (BYTE_AT (flir_rt_open + 3 + flir_rt_level)) = 0x3d BEGIN
      SET flir_rt_level += 1
    END
    SPRINT flir_rt_close ~]~
    FOR (flir_rt_i = 0; flir_rt_i < flir_rt_level; ++flir_rt_i) BEGIN
      SPRINT flir_rt_close ~%flir_rt_close%=~
    END
    SPRINT flir_rt_close ~%flir_rt_close%]~
    SET flir_rt_end = INDEX_BUFFER (EXACT_MATCH ~%flir_rt_close%~ (flir_rt_open + 4 + flir_rt_level))
    SET flir_rt_stop = (flir_rt_end < 0) ? BUFFER_LENGTH : (flir_rt_end + 2 + flir_rt_level)
    FOR (flir_rt_i = flir_rt_open; flir_rt_i < flir_rt_stop; ++flir_rt_i) BEGIN
      PATCH_IF (BYTE_AT flir_rt_i) != 10 AND (BYTE_AT flir_rt_i) != 13 BEGIN
        WRITE_BYTE flir_rt_i 0x23
      END
    END
    SET flir_rt_open = (flir_rt_stop >= BUFFER_LENGTH) ? (0 - 1) : INDEX_BUFFER (~--\[=*\[~ flir_rt_stop)
  END
  REPLACE_EVALUATE ~--[^%LNL%%MNL%]*~ BEGIN
    LPM flir_campaign_runtime_mask
  END ~%flir_rt_mask%~
END

DEFINE_PATCH_FUNCTION flir_campaign_runtime_calls
  INT_VAR
    hook = 0
  STR_VAR
    receiver = ~~
    method = ~~
    adapter = ~~
  RET
    flir_rt_calls
BEGIN
  SET flir_rt_calls = 0
  REPLACE_EVALUATE CASE_SENSITIVE
    ~\(function[ %TAB%%LNL%%MNL%]+\|\)\b%receiver%[ %TAB%]*:[ %TAB%]*%method%[ %TAB%]*(~ BEGIN
    SPRINT flir_rt_with ~%MATCH0%~
    PATCH_IF ~%MATCH1%~ STRING_EQUAL ~~ BEGIN
      SET flir_rt_calls += 1
      PATCH_IF hook BEGIN
        SPRINT flir_rt_with ~%adapter%(~
      END
    END
    PATCH_IF !hook BEGIN
      LPM flir_campaign_runtime_mask
      SPRINT flir_rt_with ~%flir_rt_mask%~
    END
  END ~%flir_rt_with%~
END

DEFINE_PATCH_FUNCTION flir_campaign_runtime_mask_method
  STR_VAR
    object = ~~
    name = ~~
  RET
    flir_rt_calls
BEGIN
  LPF flir_campaign_runtime_calls STR_VAR receiver = EVAL ~%object%~ method = EVAL ~%name%~ RET flir_rt_calls END
  REPLACE_EVALUATE CASE_SENSITIVE
    ~function[ %TAB%%LNL%%MNL%]+%object%[ %TAB%]*\.[ %TAB%]*%name%\b\|\b%object%[ %TAB%]*\.[ %TAB%]*%name%[ %TAB%]*=[^=]~
  BEGIN
    LPM flir_campaign_runtime_mask
  END ~%flir_rt_mask%~
  REPLACE_EVALUATE CASE_SENSITIVE ~'%object%:%name%'\|"%object%:%name%"~ BEGIN
    LPM flir_campaign_runtime_mask
  END ~%flir_rt_mask%~
END

DEFINE_PATCH_FUNCTION flir_campaign_runtime_scan_ui
  RET
    flir_rt_new_games
    flir_rt_create_parties
    flir_rt_imports
    flir_rt_accepts
    flir_rt_party_dones
    flir_rt_mp_new_games
    flir_rt_mp_dones
    flir_rt_problem
    flir_rt_line
    flir_rt_form
BEGIN
  SET flir_rt_new_games = 0
  SET flir_rt_create_parties = 0
  SET flir_rt_imports = 0
  SET flir_rt_accepts = 0
  SET flir_rt_party_dones = 0
  SET flir_rt_mp_new_games = 0
  SET flir_rt_mp_dones = 0
  SET flir_rt_problem = 0
  SET flir_rt_line = 0
  SPRINT flir_rt_form ~FLPRUI_~
  LPM flir_campaign_runtime_mask_comments
  SET flir_rt_at = INDEX_BUFFER (CASE_SENSITIVE EXACT_MATCH ~FLPRUI_~)
  PATCH_IF flir_rt_at >= 0 BEGIN
    SET flir_rt_problem = 1
  END ELSE BEGIN
    LPF flir_campaign_runtime_mask_method STR_VAR object = ~startEngine~ name = ~OnNewGameButtonClick~
      RET flir_rt_new_games = flir_rt_calls END
    LPF flir_campaign_runtime_mask_method STR_VAR object = ~startEngine~ name = ~OnCreatePartyButtonClick~
      RET flir_rt_create_parties = flir_rt_calls END
    LPF flir_campaign_runtime_mask_method STR_VAR object = ~startEngine~ name = ~OnImportCharacterButtonClick~
      RET flir_rt_imports = flir_rt_calls END
    LPF flir_campaign_runtime_mask_method STR_VAR object = ~createCharScreen~ name = ~AcceptCharacter~
      RET flir_rt_accepts = flir_rt_calls END
    LPF flir_campaign_runtime_mask_method STR_VAR object = ~createPartyScreen~ name = ~OnDoneButtonClick~
      RET flir_rt_party_dones = flir_rt_calls END
    LPF flir_campaign_runtime_mask_method STR_VAR object = ~connectionScreen~ name = ~OnNewGameButtonClick~
      RET flir_rt_mp_new_games = flir_rt_calls END
    LPF flir_campaign_runtime_mask_method STR_VAR object = ~multiplayerScreen~ name = ~OnMainDoneButtonClick~
      RET flir_rt_mp_dones = flir_rt_calls END
    REPLACE_EVALUATE CASE_SENSITIVE
      ~\bcreateCharScreen[ %TAB%]*[:.][ %TAB%]*OnImportCharacterButtonClick\b~
    BEGIN
      LPM flir_campaign_runtime_mask
    END ~%flir_rt_mask%~
    SPRINT flir_rt_reference
      ~[A-Za-z0-9_]*[ %TAB%]*[:.][ %TAB%]*\(OnNewGameButtonClick\|OnCreatePartyButtonClick\|OnImportCharacterButtonClick\|AcceptCharacter\)\b\|\bcreatePartyScreen[ %TAB%]*[:.][ %TAB%]*OnDoneButtonClick\b\|\bmultiplayerScreen[ %TAB%]*[:.][ %TAB%]*OnMainDoneButtonClick\b~
    SET flir_rt_at = INDEX_BUFFER (CASE_SENSITIVE ~%flir_rt_reference%~)
    PATCH_IF flir_rt_at >= 0 BEGIN
      SET flir_rt_problem = 2
      SPRINT flir_rt_form ~~
      REPLACE_EVALUATE CASE_SENSITIVE ~%flir_rt_reference%~ BEGIN
        PATCH_IF ~%flir_rt_form%~ STRING_EQUAL ~~ BEGIN
          SPRINT flir_rt_form ~%MATCH0%~
        END
      END ~%MATCH0%~
    END
  END
  PATCH_IF flir_rt_problem BEGIN
    SET flir_rt_breaks = 0
    PATCH_IF flir_rt_at > 0 BEGIN
      READ_ASCII 0 flir_rt_before (flir_rt_at)
      INNER_PATCH ~%flir_rt_before%~ BEGIN
        COUNT_REGEXP_INSTANCES CASE_SENSITIVE EXACT_MATCH ~%LNL%~ flir_rt_breaks
      END
    END
    SET flir_rt_line = flir_rt_breaks + 1
  END
END
"""


def _resolve_cir_tpa(temp_root: Path) -> Path:
    env_path = os.environ.get("CIR_CAMPAIGN_RUNTIME_TPA")
    if env_path:
        p = Path(env_path)
        if not p.is_file():
            raise FileNotFoundError(f"Explicit CIR_CAMPAIGN_RUNTIME_TPA not found: {p}")
        return p
    candidates = [
        Path(r"C:\Temp\cebg-runmodes-lab-20261228\cir\extracted\cir\lib\campaign_runtime.tpa"),
        Path(r"C:\src\private\chriz-item-randomiser\lib\campaign_runtime.tpa"),
        Path(r"C:\src\private\bgee-itemrandomiser-fix\lib\campaign_runtime.tpa"),
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    fallback = temp_root / "embedded_cir_scan.tpa"
    fallback.write_text(_EMBEDDED_CIR_SCAN_TPA, encoding="utf-8")
    return fallback


class _SpriteObj:
    def __init__(self, sprite_id: int, name: str, state: int = 0, area_res: str = "BG2600", enemies_near: int = 0):
        self.m_id = sprite_id
        self._name = name
        self.m_baseStats = type("BS", (), {"m_generalState": state})()
        self.m_typeAI = type("AI", (), {"m_EnemyAlly": 2, "m_Class": 1})()
        self.m_memorizedSpellsMage = None
        self.m_memorizedSpellsLevelMage = None
        self._enemies_near = enemies_near
        self.m_pArea = type("Area", (), {
            "m_combatCounter": 0,
            "m_resref": type("Res", (), {"get": lambda self_r: area_res})(),
        })()

    def getName(self):
        return self._name

    def countAllOfTypeStringInRange(self, kind, radius):
        return self._enemies_near


def _safe_getattr(obj, name):
    return getattr(obj, name, None)


def _make_runtime():
    lua = LuaRuntime(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
    g = lua.globals()
    files: dict[str, str] = {}
    dirs: set[str] = set()
    copies: list[tuple[str, str]] = []
    mkdirs: list[str] = []
    writes: list[str] = []
    copy_should_fail = [False]
    write_should_fail = [False]
    ini = {"Challenge Mode": {}, "Language": {"Text": "en_US"}}
    globals_store: dict[str, int] = {}
    opts = {12: 4, 55: 0, 64: 1, 65: 0}  # readOpt12: 4 = Insane
    pushed: list[str] = []
    popped: list[str] = []
    evals: list[str] = []
    menu_stack: set[str] = set()
    loaded_menus: list[str] = []
    display_log: list[str] = []
    marshal_handlers: dict[str, tuple] = {}
    clock = [1000]
    world_tick = [100]
    sprites_by_id: dict[int, _SpriteObj] = {}
    characters_order: list[int] = [42]
    p0 = _SpriteObj(42, "Aerie <Hero>", state=0, area_res="BG2600")
    sprites_by_id[42] = p0
    portraits: dict[int, _SpriteObj] = {0: p0}
    save_calls: list[tuple] = []
    save_dir = "C:\\FakeDocs\\Baldur's Gate - Enhanced Edition Trilogy\\save\\000000001-Quick-Save"
    dirs.add(save_dir)

    g["EEex_Active"] = True
    g["uiStrings"] = lua.table()
    g["currentDifficulty"] = 3
    g["fromSinglePlayer"] = True
    g["fromMultiPlayer"] = False
    g["_py_doFile"] = lambda name: lua.execute((LUA_DIR / f"{name}.lua").read_text(encoding="utf-8"))
    g["_py_getIni"] = lambda s, k, d: ini.get(s, {}).get(k, d)
    g["_py_getIniStr"] = lambda s, k, d: ini.get(s, {}).get(k, d)
    g["_py_setIni"] = lambda s, k, v: ini.setdefault(s, {}).__setitem__(k, v)
    g["_py_getOpt"] = lambda oid, pid: opts.get(int(oid), 0)
    g["_py_chgOpt"] = lambda oid, val, pid: opts.__setitem__(int(oid), int(val))
    g["_py_getGlobal"] = lambda k: globals_store.get(k, 0)
    g["_py_setGlobal"] = lambda k, v: globals_store.__setitem__(k, int(v))
    g["_py_getPortrait"] = lambda i: portraits.get(int(i))
    g["_py_getCharId"] = lambda i: characters_order[int(i)] if 0 <= int(i) < len(characters_order) else -1
    g["_py_getObjById"] = lambda oid: sprites_by_id.get(int(oid))
    g["_py_band"] = lambda a, b: int(a) & int(b)
    g["_py_pushMenu"] = lambda n: (pushed.append(n), menu_stack.add(n), True)[-1]
    g["_py_popMenu"] = lambda n=None: (popped.append(n), menu_stack.discard(n))[1]
    g["_py_onStack"] = lambda n: n in menu_stack
    g["_py_loadFile"] = lambda n: (loaded_menus.append(n), True)[1]
    g["_py_evalMenu"] = lambda s: (evals.append(s), True)[1]
    g["_py_display"] = lambda s: display_log.append(s)
    g["_py_addMarshal"] = lambda name, exp, imp: marshal_handlers.__setitem__(name, (exp, imp))
    g["_py_clock"] = lambda: clock[0]
    g["_py_worldTick"] = lambda: world_tick[0]

    def _py_write(path, data):
        writes.append(path)
        if write_should_fail[0]:
            return False
        files[path] = data
        return True

    def _py_copy(s, d):
        copies.append((s, d))
        if copy_should_fail[0]:
            return False
        dirs.add(d)
        # Copy marker and save payload files so ownership & completeness verification mirrors disk.
        for fname in ("cebg_run_id.txt", "BALDUR.GAM", "BALDUR.SAV"):
            f_src = s + "\\" + fname
            if f_src in files:
                files[d + "\\" + fname] = files[f_src]
        return True

    def _py_req_save(profile, reason, chapter, area_res, pending_seq, token=None):
        save_calls.append((profile["runId"], reason, int(chapter or 0), area_res, int(pending_seq)))
        raw_tok = str(token).encode("ascii") if token else b""
        files[save_dir + "\\BALDUR.GAM"] = _make_valid_gam(int(pending_seq), raw_tok)
        files[save_dir + "\\BALDUR.SAV"] = _make_sav(f"seq={pending_seq}".encode("ascii"))
        dirs.add(save_dir)
        return save_dir

    def _py_remove_dir(d):
        dirs.discard(d)
        prefix = d + "\\"
        for k in [k for k in list(files.keys()) if k.startswith(prefix)]:
            del files[k]
        return True

    g["_py_write"] = _py_write
    g["_py_read"] = lambda path: files.get(path)
    g["_py_mkdir"] = lambda path: (mkdirs.append(path), dirs.add(path), True)[-1]
    g["_py_dirExists"] = lambda path: path in dirs
    g["_py_copyDir"] = _py_copy
    g["_py_removeDir"] = _py_remove_dir
    g["_py_removeFile"] = lambda path: (files.pop(str(path), None) is not None)
    g["_py_reqSave"] = _py_req_save

    lua.execute("""
    EngineGlobals = {
        g_pBaldurChitin = {
            m_pObjectGame = {
                m_worldTime = setmetatable({}, { __index = function(_, k) if k == "m_gameTime" then return _py_worldTick() end end }),
                m_nCombatCounter = 0,
                m_nTimeStopCaster = 0,
                m_characters = { get = function(self, i) return _py_getCharId(i) end },
            }
        }
    }
    function EEex_GameObject_Get(id) return _py_getObjById(id) end
    function Infinity_DoFile(n) return _py_doFile(n) end
    function Infinity_GetINIValue(s, k, d) return _py_getIni(s, k, d) end
    function Infinity_GetINIString(s, k, d) return _py_getIniStr(s, k, d) end
    function Infinity_SetINIValue(s, k, v) return _py_setIni(s, k, v) end
    function Infinity_GetOption(o, p) return _py_getOpt(o, p) end
    function Infinity_ChangeOption(o, v, p) return _py_chgOpt(o, v, p) end
    function Infinity_DisplayString(s) return _py_display(s) end
    function Infinity_GetInCutsceneMode() return false end
    function Infinity_PushMenu(n) return _py_pushMenu(n) end
    function Infinity_PopMenu(n) return _py_popMenu(n) end
    function Infinity_IsMenuOnStack(n) return _py_onStack(n) end
    function Infinity_LuaConsoleInput(cmd) return "executed:" .. tostring(cmd) end
    function EEex_Menu_LoadFile(n) return _py_loadFile(n) end
    function EEex_Menu_Eval(s) return _py_evalMenu(s) end
    function EEex_BAnd(a, b) return _py_band(a, b) end
    function EEex_GameState_GetGlobalInt(k) return _py_getGlobal(k) end
    function EEex_GameState_SetGlobalInt(k, v) return _py_setGlobal(k, v) end
    function EEex_Sprite_GetInPortrait(i) return _py_getPortrait(i) end
    function EEex_Sprite_AddMarshalHandlers(name, exp, imp) return _py_addMarshal(name, exp, imp) end
    EEex = { IsMarshallingCopy = function() return false end }
    """)
    for mod in ("CBRIRN", "CBRCRT", "CBRRUN", "CBRCHM"):
        lua.execute((LUA_DIR / f"{mod}.lua").read_text(encoding="utf-8"))

    irn = g["CBRIRN"]
    irn["_profileRootOverride"] = "C:\\FakeDocs\\Baldur's Gate - Enhanced Edition Trilogy"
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
    CBRARN = { SetConfig = function() end }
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
    CBRIRN._clockOverride = function() return _py_clock() end
    CBRIRN._writeOverride = function(p, d) return _py_write(p, d) end
    CBRIRN._readOverride = function(p) return _py_read(p) end
    CBRIRN._mkdirOverride = function(p) return _py_mkdir(p) end
    CBRIRN._dirExistsOverride = function(p) return _py_dirExists(p) end
    CBRIRN._copyDirOverride = function(s, d) return _py_copyDir(s, d) end
    CBRIRN._removeDirOverride = function(d) return _py_removeDir(d) end
    CBRIRN._removeFileOverride = function(p) return _py_removeFile(p) end
    CBRIRN._requestSaveOverride = function(prof, reason, ch, ar, seq, tok) return _py_reqSave(prof, reason, ch, ar, seq, tok) end
    """)

    chm = g["CBRCHM"]
    chm["_RegisterMarshalHandler"]()
    chm["_InstallOptionGuard"]()
    chm["_InstallConsoleHook"]()
    irn.InstallMenuGuards()

    return {
        "lua": lua, "g": g, "chm": chm, "irn": irn, "run": g["CBRRUN"], "crt": g["CBRCRT"],
        "files": files, "dirs": dirs, "copies": copies, "mkdirs": mkdirs, "writes": writes,
        "copy_should_fail": copy_should_fail, "write_should_fail": write_should_fail,
        "save_calls": save_calls, "save_dir": save_dir,
        "ini": ini, "globals": globals_store,
        "opts": opts, "pushed": pushed, "popped": popped, "menu_stack": menu_stack,
        "display": display_log, "marshal": marshal_handlers, "clock": clock,
        "world_tick": world_tick, "p0": p0, "portraits": portraits,
        "sprites_by_id": sprites_by_id, "characters_order": characters_order,
    }


def _official_cir_fixture(env, *, items="boss-loot", targets="extended", kangaxx=False):
    rev = "a" * 64
    fit = "b" * 64
    official_choices = {"items": items, "targets": targets}
    official_options = {"kangaxx": kangaxx, "flail_heads": False, "cursed_disguises": False}
    manifest = {
        "revision": rev,
        "original_template_id": "eet-original",
        "original_choices": dict(official_choices),
        "original_options": dict(official_options),
        "original_fit_sha256": fit,
    }
    receipt = {
        "template_id": "eet-original",
        "original_choices": dict(official_choices),
        "original_options": dict(official_options),
        "original_fit_sha256": fit,
    }
    lua_files = {
        "randomiser-campaigns/next.lua": {"schema": "flir-next-v2", "main": "BG1", "starts": {"BG1": rev}},
        f"randomiser-campaigns/campaign-store/revisions/{rev}.lua": manifest,
    }
    lua, g = env["lua"], env["g"]
    env["run"]["_campaignOverride"] = "BG1"

    def _to_lua(val):
        if isinstance(val, dict):
            return lua.table_from({k: _to_lua(v) for k, v in val.items()})
        if isinstance(val, list):
            return lua.table_from([_to_lua(v) for v in val])
        return val

    receipt_holder = [json.dumps(receipt)]
    g["_py_loadLua"] = lambda p: _to_lua(lua_files[p]) if p in lua_files else None
    g["_py_readFile"] = lambda p: receipt_holder[0] if p.endswith("cebg-official-default.json") else None
    lua.execute("""
    CBRRUN._loadLuaOverride = function(p) return _py_loadLua(p) end
    CBRRUN._readFileOverride = function(p) return _py_readFile(p) end
    """)
    return manifest, receipt_holder, rev, fit


class RunModesAndCertificatesTests(unittest.TestCase):
    def test_cbrirn_run_isolated_backups_rollback_and_clean_reloads(self):
        env = _make_runtime()
        irn, lua, files, copies, clock = env["irn"], env["lua"], env["files"], env["copies"], env["clock"]
        profile = lua.table_from({
            "runId": "run-A", "ironman": 1, "deaths": 0, "emergencyReloads": 0,
            "consoleInterventions": 0, "activeSnapshotSeq": 0,
        })
        # Initial non-combat tick creates the Chapter 1 Ironman baseline backup once (seq=1).
        irn.OnTick(profile, False, False, 1, "BG2600")
        self.assertEqual(0, profile["emergencyReloads"])
        self.assertEqual(1, profile["activeSnapshotSeq"])
        self.assertTrue(any("Ironman\\Backups\\run-A\\chapter-01" in dst for _, dst in copies))

        # Loading that same clean snapshot twice MUST keep emergencyReloads == 0 & seq == 1.
        irn.ResetSession()
        irn.SyncOnLoad(profile)
        self.assertEqual(0, profile["emergencyReloads"])
        self.assertEqual(1, profile["activeSnapshotSeq"])
        irn.ResetSession()
        irn.SyncOnLoad(profile)
        self.assertEqual(0, profile["emergencyReloads"])
        self.assertEqual(1, profile["activeSnapshotSeq"])

        # Chapter change triggers real engine save + run-isolated backup under Ironman/Backups/run-A/.
        irn.OnTick(profile, False, False, 2, "BG2600")
        self.assertEqual(2, len(env["save_calls"]))
        self.assertEqual(2, profile["activeSnapshotSeq"])
        self.assertTrue(any("Ironman\\Backups\\run-A\\chapter-02" in dst for _, dst in copies))
        self.assertTrue(any("Ironman\\Backups\\run-A\\interval-cur" in dst for _, dst in copies))
        self.assertEqual("run-A", files[env["save_dir"] + "\\cebg_run_id.txt"])

        # Failed copy leaves activeSnapshotSeq unchanged (no phantom advance).
        env["copy_should_fail"][0] = True
        seq_before_fail = profile["activeSnapshotSeq"]
        self.assertFalse(irn.RequestCheckpoint(profile, "area", 2, "BG2700"))
        self.assertEqual(seq_before_fail, profile["activeSnapshotSeq"])
        env["copy_should_fail"][0] = False

        # Separate run-B writes to its own isolated backup root without touching run-A.
        irn.ResetSession()
        profile_b = lua.table_from({
            "runId": "run-B", "ironman": 1, "deaths": 0, "emergencyReloads": 0,
            "consoleInterventions": 0, "activeSnapshotSeq": 0,
        })
        irn.OnTick(profile_b, False, False, 1, "BG2600")
        irn.OnTick(profile_b, False, False, 2, "BG2700")
        self.assertTrue(any("Ironman\\Backups\\run-B\\chapter-02" in dst for _, dst in copies))
        self.assertTrue(any("Ironman\\Backups\\run-A\\chapter-02" in dst for _, dst in copies))

        # Back to run-A: simulate combat crash -> reload increments emergencyReloads by 1.
        irn.ResetSession()
        irn.OnTick(profile, True, False, 2, "BG2600")
        irn.ResetSession()
        irn.SyncOnLoad(profile)
        self.assertEqual(1, profile["emergencyReloads"])

        # Player1 death increments once per death episode.
        irn.OnTick(profile, True, True, 2, "BG2600")
        irn.OnTick(profile, True, True, 2, "BG2600")
        self.assertEqual(1, profile["deaths"])
        irn.OnTick(profile, False, False, 2, "BG2600")
        irn.OnTick(profile, True, True, 2, "BG2600")
        self.assertEqual(2, profile["deaths"])

        # Interval backup rotates after 15 minutes (900s).
        clock[0] += 905
        irn.OnTick(profile, False, False, 2, "BG2600")
        self.assertTrue(any("Ironman\\Backups\\run-A\\interval-prev" in dst for _, dst in copies))

        parsed = json.loads(files[irn.GetJournalPath("run-A")])
        self.assertEqual(2, parsed["deaths"])
        self.assertEqual(1, parsed["emergencyReloads"])

    def test_non_ironman_idle_zero_writes_and_combat_sample_caching(self):
        env = _make_runtime()
        irn, chm, lua = env["irn"], env["chm"], env["lua"]
        p_norm = lua.table_from({
            "runId": "run-normal", "ironman": 0, "deaths": 0, "emergencyReloads": 0,
            "consoleInterventions": 0, "activeSnapshotSeq": 0,
        })
        irn.SyncOnLoad(p_norm)
        env["writes"].clear()
        env["mkdirs"].clear()
        for t in range(100, 200):
            irn.OnTick(p_norm, False, False, 1, f"BG{t}")
        self.assertEqual(0, len(env["writes"]))
        self.assertEqual(0, len(env["mkdirs"]))

        # Combat fallback stays cached across the 15-tick sample window (no 1,0,0 oscillation).
        p_im = lua.table_from({
            "runId": "run-im-cache", "ironman": 1, "deaths": 0, "emergencyReloads": 0,
            "consoleInterventions": 0, "activeSnapshotSeq": 0,
        })
        env["p0"]._enemies_near = 1
        chm["_state"]["profile"] = p_im
        samples = []
        lua.execute("""
        _origIrnTick = CBRIRN.OnTick
        _cbrSamples = {}
        CBRIRN.OnTick = function(p, inC, dead, ch, ar)
            _cbrSamples[#_cbrSamples + 1] = inC and 1 or 0
            return _origIrnTick(p, inC, dead, ch, ar)
        end
        """)
        for t in range(200, 232):
            env["world_tick"][0] = t
            chm.OnTick()
        samples = list(env["g"]["_cbrSamples"].values())
        self.assertTrue(len(samples) >= 30)
        self.assertTrue(all(v == 1 for v in samples), samples)

    def _start_menus(self, layout):
        env = _make_runtime()
        env["lua"].execute("""
            uiItemType = { ITEM_BUTTON = 1 }
            menus, calls = {}, {}
            function EEex_Menu_Find(n) return menus[n] end
            function EEex_Menu_GetItemFunction(r) return r.fn end
            function EEex_Menu_SetItemFunction(r, f) r.fn = f end
            function EEex_Menu_GetItemVariant(v) return v.value end
            function button(label, name, enabled, action)
                return { type = 1, name = {get = function() return name end},
                    text = {text = {value = label}},
                    reference_enabled = enabled and {fn = enabled},
                    reference_action = {fn = action or function(...)
                        table.insert(calls, {name = name, diff = currentDifficulty,
                            argc = select("#", ...), last = select(3, ...)})
                        return name
                    end} }
            end
            function menu(name, ...)
                local items = {...}
                for i, item in ipairs(items) do item.next = items[i+1] end
                menus[name] = {items = items[1], list = items,
                    reference_onOpen = {fn = function()
                        if name == "CHARGEN_DIFFICULTY" then currentDifficulty = 3 end
                    end}}
            end
            function open(name)
                Infinity_PushMenu(name)
                menus[name].reference_onOpen.fn()
            end
            function click(name, i)
                return menus[name].list[i].reference_action.fn(1, nil, 3)
            end
            function difficulty(leui)
                local sp = function() return fromSinglePlayer end
                if leui then sp = function() return not fromMultiPlayer end end
                menu("CHARGEN_DIFFICULTY", button(15416, "Back"),
                     button("VENTURE_FORTH", "SP", sp), button(11973, "MP",
                     function() return fromMultiPlayer end))
            end
        """ + layout + """
            assert(CBRRUN.InstallMenuHooks())
            assert(CBRRUN.InstallMenuHooks())
        """)
        return env

    def test_stock_and_sod_style_submenu_and_abandoned_launches(self):
        env = self._start_menus("""
            menu("START", button("SINGLEPLAYER_BUTTON", "sub", nil, function() open("START_SP") end),
                button("NEW_GAME_BUTTON", "alternate-sub"))
            menu("START_SP", button("NEW_GAME_BUTTON", "launch"), button("IMPORT_GAME_BUTTON", "import"))
        """)
        g, run = env["g"], env["run"]
        g.click("START", 1)
        self.assertEqual({"START_SP"}, env["menu_stack"])
        self.assertEqual("alternate-sub", g.click("START", 2))
        for idx, name in enumerate(("launch", "import"), 1):
            g.click("START_SP", idx)
            self.assertIn("CBRRUN_MENU", env["menu_stack"])
            self.assertEqual(idx, len(g.calls))
            run.SelectPreset(2, 2)
            event = g.calls[idx + 1]
            self.assertEqual((name, 3, 3), (event.name, event.argc, event.last))
            for menu in ("START", "START_SP"):
                g.open(menu)
                self.assertEqual("starting", run._state.pendingLaunchPhase)
                self.assertIsNotNone(run.PeekPendingSelection())
            run.OnGameDestroyed()
            self.assertEqual("in_chargen", run._state.pendingLaunchPhase)
            g.open(("START", "START_SP")[idx-1])
            self.assertIsNone(run.PeekPendingSelection())
            self.assertFalse(run._state.classicBypass)
        for menu in ("START", "START_SP"):
            run._state.pendingSelection = env["lua"].table()
            run._state.pendingLaunchPhase = None
            g.open(menu)
            self.assertIsNone(run.PeekPendingSelection())

    def test_eet_engine_resolves_static_tokens_before_the_hook_runs(self):
        env = self._start_menus("""
            local labels = {NEW_GAME_BUTTON = "NEUES SPIEL", IMPORT_GAME_BUTTON = "IMPORT",
                LOAD_GAME_BUTTON = "SPIEL LADEN", PREGENERATE_BUTTON = "CHARAKTER ERSTELLEN",
                CONTINUE_BUTTON = "WEITER", LOAD_BUTTON = "LADEN"}
            function getUiString(k) return labels[k] end
            menu("START", button("EINZELSPIELER", "sub"), button("WEITER", "continue"))
            menu("START_SP", button("NEUES SPIEL", "new"), button("IMPORT", "import"),
                button("SPIEL LADEN", "load"), button("CHARAKTER ERSTELLEN", "pregen"))
            menu("CONNECTION_NEWORSAVED", button("NEUES SPIEL", "mp"), button("LADEN", "load"))
        """)
        g, run = env["g"], env["run"]
        self.assertTrue(run._state.hasSpLaunch)
        self.assertEqual("sub", g.click("START", 1))
        for host, i in (("START_SP", 1), ("START_SP", 2), ("CONNECTION_NEWORSAVED", 1)):
            g.click(host, i)
            self.assertIn("CBRRUN_MENU", env["menu_stack"])
            run.CancelRunSelection()
        for host, i in (("START", 2), ("START_SP", 3), ("START_SP", 4), ("CONNECTION_NEWORSAVED", 2)):
            run._state.pendingSelection = env["lua"].table()
            g.click(host, i)
            self.assertIsNone(run.PeekPendingSelection())
            self.assertNotIn("CBRRUN_MENU", env["menu_stack"])

    def test_abandon_chargen_even_without_game_destruction(self):
        for destination in ("START", "START_SP"):
            env = self._start_menus("""
                menu("START")
                menu("START_SP", button("NEW_GAME_BUTTON", "new", nil, function()
                    open("START")
                    assert(CBRRUN._state.pendingSelection)
                    open("CHARGEN")
                end))
                menu("CHARGEN")
            """)
            g, run = env["g"], env["run"]
            g.click("START_SP", 1)
            run.SelectPreset(2, 2)
            self.assertEqual("in_chargen", run._state.pendingLaunchPhase)
            g.open(destination)
            self.assertIsNone(run.PeekPendingSelection())
            self.assertIsNone(run._state.pendingLaunchPhase)
            self.assertFalse(run._state.classicBypass)

    def test_leui_intermediate_start_main_only_clears_on_continue(self):
        env = self._start_menus("""
            menu("START_MAIN", button("NEW_GAME_BUTTON", "sub"), button("CONTINUE_BUTTON", "resume"))
        """)
        g, run = env["g"], env["run"]
        self.assertEqual("sub", g.click("START_MAIN", 1))
        self.assertNotIn("CBRRUN_MENU", env["menu_stack"])
        run._state.pendingSelection = env["lua"].table()
        self.assertEqual("resume", g.click("START_MAIN", 2))
        self.assertIsNone(run.PeekPendingSelection())

    def test_first_eet_skin_frame_and_import_sound_order(self):
        env = self._start_menus("""
            function rgString(key) return key end
            rgGameEngine = 4
            function Infinity_GetINIValue(section, key, default)
                assert(section == "Game Options" and key == "RgUISkin" and default == 0)
                return 2
            end
            menu("START", button("NEW_GAME_BUTTON", "rgmainmenubutton2"))
            function compareCustomSound(a,b)
                if a.sound == "DEFAULT" then return b.sound ~= "DEFAULT" end
                return a.sound < b.sound
            end
        """)
        env["lua"].execute("""
            open("START")
            assert(RgUISkin == 2)
            RgUISkin = 3
            open("START")
            assert(RgUISkin == 3)
            local voices = {{sound="BGFeml1"}, {sound="DEFAULT"}, {sound="BGFeml2"}, {sound="DEFAULT"}}
            assert(not compareCustomSound(voices[1], voices[2]))
            assert(not compareCustomSound(voices[2], voices[4]))
            table.sort(voices, compareCustomSound)
            assert(voices[1].sound == "DEFAULT" and voices[2].sound == "DEFAULT")
            assert(voices[3].sound == "BGFeml1" and voices[4].sound == "BGFeml2")
        """)

    def test_infinity_ui_function_labels_and_submenu_exclusion(self):
        env = self._start_menus("""
            function rgString(key) return "^$" .. key .. " localized" end
            function label(key) return function() return rgString(key) end end
            menu("START", button(label("NEW_GAME_BUTTON"), "rgmainmenubutton2", nil,
                function() open("START_SP") end), button(nil, "rgmainmenubutton1"),
                button(nil, "rgmainmenubutton3"))
            menu("START_SP", button(label("NEW_GAME_BUTTON"), "rgmainmenubuttonnew3"),
                button(label("IMPORT_GAME_BUTTON"), "rgmainmenubuttonnew2"),
                button(label("New solo game"), "rgmainmenubuttonnew1x"),
                button(label("New solo game"), "unnamed"), button(label("TUTORIAL_BUTTON"), "tutorial"))
            menu("CONNECTION_NEWORSAVED", button(label("NEW_GAME_BUTTON"), "host"),
                button(label("LOAD_BUTTON"), "load"))
        """)
        g, run = env["g"], env["run"]
        g.click("START", 1)
        self.assertEqual({"START_SP"}, env["menu_stack"])
        for menu, idx, expected in [
            ("START_SP", 1, "rgmainmenubuttonnew3"), ("START_SP", 2, "rgmainmenubuttonnew2"),
            ("START_SP", 3, "rgmainmenubuttonnew1x"), ("START_SP", 4, "unnamed"),
            ("CONNECTION_NEWORSAVED", 1, "host"),
        ]:
            before = len(g.calls)
            g.click(menu, idx)
            self.assertIn("CBRRUN_MENU", env["menu_stack"])
            self.assertEqual(before, len(g.calls))
            run.SelectPreset(1, 2)
            self.assertEqual(expected, g.calls[before + 1].name)
            run.ClearPendingForLoad()
        self.assertEqual("tutorial", g.click("START_SP", 5))
        for menu, idx in (("START", 2), ("START", 3), ("CONNECTION_NEWORSAVED", 2)):
            run._state.pendingSelection = env["lua"].table()
            g.click(menu, idx)
            self.assertIsNone(run.PeekPendingSelection())
        # Even if the submenu isn't loaded yet, the transition must stay untouched.
        g.menus["START_SP"] = None
        run.ResetHooks()
        run.InstallMenuHooks()
        self.assertIsNone(run._state.pendingLaunchFn)
        env["lua"].execute('menu("START_SP"); click("START", 1)')
        self.assertNotIn("CBRRUN_MENU", env["menu_stack"])

    def test_dragonspear_actionless_stub_and_non_launch_buttons(self):
        env = self._start_menus("""
            local stub = button("NEW_GAME_BUTTON", "MenuButton2SP")
            stub.reference_action.fn = nil
            local missing = button("NEW_GAME_BUTTON", "missing")
            missing.reference_action = nil
            menu("START_SP", stub, missing, button("IMPORT_GAME_BUTTON", "unused"),
                 button("PREGENERATE_BUTTON", "pregen"), button("LOAD_BUTTON", "load"),
                 button("LOAD_GAME_BUTTON", "loadgame"), button("CONTINUE_BUTTON", "continue"))
            menu("START", button("NEW_GAME_BUTTON", "MenuButton2"), button(nil, "MenuButton4x"),
                button(nil, "MenuButton3"), button(nil, "MenuButton1"),
                button("PREGENERATE_BUTTON", "pregen"), button("LOAD_BUTTON", "load"))
        """)
        run, g = env["run"], env["g"]
        for idx, name in ((1, "MenuButton2"), (2, "MenuButton4x")):
            g.click("START", idx)
            self.assertIn("CBRRUN_MENU", env["menu_stack"])
            run.SelectPreset(2, 2)
            self.assertEqual(name, g.calls[idx].name)
        for menu, start in (("START", 3), ("START_SP", 4)):
            for i in range(start, start + 4):
                run._state.pendingSelection = env["lua"].table()
                run._state.pendingLaunchPhase = "starting"
                self.assertTrue(g.click(menu, i))
                self.assertIsNone(run.PeekPendingSelection())
                self.assertIsNone(run._state.pendingLaunchPhase)
                self.assertNotIn("CBRRUN_MENU", env["menu_stack"])

    def test_localized_roles_handle_missing_and_throwing_callbacks(self):
        env = self._start_menus("""
            function rgString() error("unavailable") end
            function getUiString(key) if key == "NEW_GAME_BUTTON" then return "Neues Spiel" end end
            function t(key) if key == "IMPORT_GAME_BUTTON" then return "Importieren" end end
            uiStrings.LOAD_BUTTON = 123
            function Infinity_FetchString(n) if n == 123 then return "Laden" end end
            menu("CONNECTION", button(function() return "Neues Spiel" end, "mp"),
                button(function() return "Laden" end, "load"),
                button(function() error("not ready") end, "error"), button(function() end, "empty"))
            menu("START_SP", button(function() return "Importieren" end, "import"))
        """)
        g, run = env["g"], env["run"]
        for menu in ("CONNECTION", "START_SP"):
            g.click(menu, 1)
            self.assertIn("CBRRUN_MENU", env["menu_stack"])
            run.CancelRunSelection()
        run._state.pendingSelection = env["lua"].table()
        self.assertEqual("load", g.click("CONNECTION", 2))
        self.assertIsNone(run.PeekPendingSelection())
        self.assertEqual("error", g.click("CONNECTION", 3))
        self.assertEqual("empty", g.click("CONNECTION", 4))
        self.assertNotIn("CBRRUN_MENU", env["menu_stack"])

    def test_auto_venture_sp_mp_leui_and_difficulty_fallback(self):
        for leui in (False, True):
            for mp in (False, True):
                for custom in (False, True):
                    with self.subTest(leui=leui, mp=mp, custom=custom):
                        env = self._start_menus("""
                            menu("START_SP", button("NEW_GAME_BUTTON", "new"))
                            menu("CONNECTION_NEWORSAVED", button("NEW_GAME_BUTTON", "host"),
                                button("LOAD_BUTTON", "load"))
                            difficulty(%s)
                        """ % str(leui).lower())
                        run, g = env["run"], env["g"]
                        g.fromMultiPlayer = mp
                        g.fromSinglePlayer = None if leui else not mp
                        g.click("CONNECTION_NEWORSAVED" if mp else "START_SP", 1)
                        if custom:
                            run.OpenCustomMenu()
                            run._state.customDraft.difficulty = 4
                            run.ConfirmCustomRun()
                        else:
                            run.SelectPreset(2 if mp else 1, 2)
                        g.open("CHARGEN_DIFFICULTY")
                        self.assertEqual(2, len(g.calls))
                        self.assertEqual("MP" if mp else "SP", g.calls[2].name)
                        self.assertEqual(5 if custom else (4 if mp else 6), g.calls[2].diff)
                        self.assertEqual("entering_world", run._state.pendingLaunchPhase)
                        self.assertNotIn("CBRRUN_MENU", env["menu_stack"])
                        run.ClearPendingForLoad()
                        g.open("CHARGEN_DIFFICULTY")
                        self.assertTrue(run._state.openedFromDiffFallback)
                        self.assertIn("CBRRUN_MENU", env["menu_stack"])
                        self.assertEqual(2, len(g.calls))
                        run.SelectPreset(2, 2)
                        self.assertEqual(3, len(g.calls))
                        self.assertEqual(4, g.calls[3].diff)
                        self.assertEqual("MP" if mp else "SP", g.calls[3].name)
                        run.ResetHooks()
                        self.assertIsNone(run._state.spVentureFn)
                        self.assertIsNone(run._state.mpVentureFn)

    def test_run_source_contains_no_cir_hook_names_even_in_comments(self):
        source = (LUA_DIR / "CBRRUN.lua").read_text(encoding="utf-8")
        for token in ("FLPRUI_", "OnNewGameButtonClick", "OnCreatePartyButtonClick",
                      "OnImportCharacterButtonClick", "AcceptCharacter",
                      "OnDoneButtonClick", "OnMainDoneButtonClick"):
            self.assertNotIn(token, source)


    def test_menu_linked_list_hooks_classic_bypass_and_userdata_guards(self):
        env = _make_runtime()
        run, irn, lua, g = env["run"], env["irn"], env["lua"], env["g"]
        # Build EEex-style linked-list menus (.next) + uiItemType.ITEM_BUTTON + reference_enabled.
        events = []
        g["_py_ev"] = lambda tag: events.append(tag)
        lua.execute("""
        uiItemType = { ITEM_BUTTON = 1 }
        _fnTable = {}
        _fnId = 0
        local function regFn(fn)
            _fnId = _fnId + 1
            _fnTable[_fnId] = fn
            return _fnId
        end
        function EEex_Menu_GetItemFunction(ref) return _fnTable[ref] end
        function EEex_Menu_SetItemFunction(ref, fn) _fnTable[ref] = fn end
        function EEex_Menu_GetItemVariant(v) return v.val end

        local function makeBtn(text, name, enabledFn, actionFn)
            return {
                type = 1,
                name = { get = function(self) return name end },
                text = { text = { val = text } },
                reference_enabled = enabledFn and regFn(enabledFn) or nil,
                reference_action = regFn(actionFn),
                next = nil,
            }
        end
        local spNew = makeBtn("NEW_GAME_BUTTON", "", nil, function() _py_ev("sp_new"); FLPR.NewGame() end)
        local spLoad = makeBtn("LOAD_GAME_BUTTON", "", nil, function() _py_ev("sp_load") end)
        spNew.next = spLoad
        local connNew = makeBtn("NEW_GAME_BUTTON", "", nil, function() _py_ev("conn_new"); FLPR.MultiplayerNewGame() end)
        local diffSP = makeBtn("VENTURE_FORTH", "", function() return fromSinglePlayer end, function() _py_ev("venture_sp"); FLPR.AcceptCharacter(currentDifficulty) end)
        local diffMP = makeBtn("11973", "", function() return fromMultiPlayer end, function() _py_ev("venture_mp") end)
        diffSP.next = diffMP

        _menus = {
            START_SP = { items = spNew, reference_onOpen = regFn(function() end) },
            CONNECTION_NEWORSAVED = { items = connNew, reference_onOpen = regFn(function() end) },
            CHARGEN_DIFFICULTY = { items = diffSP, reference_onOpen = regFn(function() end) },
            PARTY_CREATION = { items = makeBtn("PLAY_IMPORT_BUTTON", "DONE_BTN", nil, function() _py_ev("party_done") end) },
            MULTIPLAYER = { items = makeBtn("START_GAME_BUTTON", "DONE_BTN", nil, function() _py_ev("mp_done"); FLPR.MultiplayerDone() end) },
            START = { reference_onOpen = regFn(function() _py_ev("start_open") end) },
        }
        function EEex_Menu_Find(n) return _menus[n] end

        _sgArmed = 0
        FLPR = {
            NewGameIntent = { kind = "stale" },
            SourceGate = { ensure = function() _sgArmed = _sgArmed + 1 end, reset = function() _py_ev("sg_reset") end },
            Host = { destroy = function() _py_ev("host_destroy") end },
            NewGame = function()
                if FLPR.SourceGate then FLPR.SourceGate.ensure() end
                FLPR.NewGameIntent = { kind = "sp" }
            end,
            MultiplayerNewGame = function()
                if FLPR.SourceGate then FLPR.SourceGate.ensure() end
                FLPR.NewGameIntent = { kind = "mp", awaiting_game = true }
            end,
            ["Accept" .. "Character"] = function(d)
                _py_ev(FLPR.NewGameIntent and "cir_captured_sp" or "classic_sp")
            end,
            MultiplayerDone = function()
                _py_ev(FLPR.NewGameIntent and "cir_captured_mp" or "classic_mp")
            end,
        }
        """)
        self.assertTrue(run.InstallMenuHooks())
        self.assertIsNotNone(run["_state"]["spVentureFn"])
        self.assertIsNotNone(run["_state"]["mpVentureFn"])
        self.assertTrue(run["_state"]["hookedMenus"]["CONNECTION_NEWORSAVED"])

        # Pre-capture Classic SP run: SourceGate never armed, NewGameIntent nil.
        sp_new_ref = g["_menus"]["START_SP"]["items"]["reference_action"]
        g["EEex_Menu_GetItemFunction"](sp_new_ref)()
        self.assertIn("CBRRUN_MENU", env["pushed"])
        sel_c = run.SelectPreset(1, 2)  # Gold Classic
        self.assertEqual(5, sel_c["difficulty"])
        self.assertEqual(6, sel_c["chargenDifficulty"])  # EET row 6 = Insane
        self.assertEqual(0, g["_sgArmed"])
        self.assertIsNone(g["FLPR"]["NewGameIntent"])
        g["EEex_Menu_GetItemFunction"](g["_menus"]["CHARGEN_DIFFICULTY"]["items"]["reference_action"])()
        self.assertIn("classic_sp", events)
        self.assertNotIn("cir_captured_sp", events)

        # Next Uncharted MP run re-arms CIR normally after pending selection is consumed.
        run.ConsumePendingSelection()
        conn_ref = g["_menus"]["CONNECTION_NEWORSAVED"]["items"]["reference_action"]
        g["EEex_Menu_GetItemFunction"](conn_ref)()
        run.SelectPreset(2, 1)  # Silver Uncharted
        self.assertEqual(1, g["_sgArmed"])
        self.assertIsNotNone(g["FLPR"]["NewGameIntent"])
        g["EEex_Menu_GetItemFunction"](g["_menus"]["MULTIPLAYER"]["items"]["reference_action"])()
        self.assertIn("cir_captured_mp", events)

        # Verify userdata-like screen metatable wrapping in CBRIRN (optionsScreen/worldScreen).
        lua.execute("""
        _optCalls = {}
        local mt = { __index = { SaveGame = function(self, s) _optCalls[#_optCalls+1] = "save:" .. tostring(s) end,
                                 LoadGame = function(self) _optCalls[#_optCalls+1] = "load" end } }
        optionsScreen = setmetatable({}, mt)
        """)
        irn["_state"]["saveGuardWrapped"] = False
        irn.InstallMenuGuards()
        env["chm"]["_state"]["profile"] = lua.table_from({"runId": "r-im", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
        env["chm"]["_inCombatOverride"] = True
        g["optionsScreen"].LoadGame(g["optionsScreen"])
        self.assertEqual(0, len(list(g["_optCalls"].values())))

    def test_abandoned_new_game_cannot_overwrite_existing_save_profile(self):
        env = _make_runtime()
        run, chm, lua = env["run"], env["chm"], env["lua"]
        # Start a New Game selection, then cancel/abandon back to menu.
        run["_state"]["pendingLaunchFn"] = lua.eval("function() return true end")
        run.SelectPreset(1, 2)
        self.assertIsNotNone(run.PeekPendingSelection())
        run.CancelRunSelection()
        self.assertIsNone(run.PeekPendingSelection())

        # Load an existing Custom Ironman save with 2 deaths.
        exp, imp = env["marshal"]["CEBG_RunProfile"]
        imported = lua.table_from({
            "v": 2, "runId": "existing-custom", "tier": 3, "world": 2, "ironman": 1,
            "ddEligible": 0, "deaths": 2, "emergencyReloads": 0, "consoleInterventions": 0,
            "activeSnapshotSeq": 5, "r_Enabled": 1, "r_LethalDragonMelee": 0,
        })
        imp(env["p0"], imported)
        env["world_tick"][0] = 500
        chm.OnTick()
        self.assertEqual("existing-custom", chm.GetRunProfile()["runId"])
        self.assertEqual(3, chm.GetRunProfile()["tier"])
        self.assertEqual(2, chm.GetRunProfile()["deaths"])

    def test_difficulty_mapping_and_custom_dd_reset_and_cir_receipt_strictness(self):
        env = _make_runtime()
        run = env["run"]
        # Custom Double Damage -> Back -> Gold must clear Double Damage!
        run.OpenCustomMenu()
        run.ToggleDoubleDamage()
        run.CycleCustomDifficulty()  # 3 -> 4
        run.CycleCustomDifficulty()  # 4 -> 5
        run.CycleCustomDifficulty()  # 5 -> 1 (Easy)
        self.assertEqual(1, run.GameplayDiffToChargenRow(0) if False else run["_state"]["customDraft"]["difficulty"])
        self.assertEqual(2, run.GameplayDiffToChargenRow(1))  # Easy -> row 2
        self.assertEqual(4, run.GameplayDiffToChargenRow(3))  # Core -> row 4
        self.assertEqual(6, run.GameplayDiffToChargenRow(5))  # Insane -> row 6
        run.CloseCustomMenu()
        sel_gold = run.SelectPreset(1, 2)
        self.assertEqual(5, sel_gold["difficulty"])
        self.assertEqual(6, sel_gold["chargenDifficulty"])
        self.assertEqual(0, sel_gold["doubleDamage"])
        self.assertEqual(0, sel_gold["ddEligible"])
        sel_silver = run.SelectPreset(2, 2)
        self.assertEqual(3, sel_silver["difficulty"])
        self.assertEqual(4, sel_silver["chargenDifficulty"])

        # Strict CIR receipt validation: missing/empty receipt rejected; items+targets required.
        manifest, receipt_holder, _, _ = _official_cir_fixture(env)
        st_ok = run.InspectCirStatus("BG1")
        self.assertTrue(st_ok["isOfficialDefault"])
        manifest["original_choices"] = {"mode": "extended"}  # legacy shape without items/targets
        self.assertFalse(run.InspectCirStatus("BG1")["isOfficialDefault"])
        manifest["original_choices"] = {"items": "boss-loot", "targets": "extended"}
        receipt_holder[0] = ""
        st_missing = run.InspectCirStatus("BG1")
        self.assertFalse(st_missing["isOfficialDefault"])
        self.assertEqual("official_receipt_missing", st_missing["reason"])
        # Also accept real CIR v1.1.2 manifests where original_fit_sha256 is absent (nil).
        receipt_nf = {
            "template_id": "eet-original",
            "original_choices": {"items": "boss-loot", "targets": "extended"},
            "original_options": dict(manifest["original_options"]),
        }
        receipt_holder[0] = json.dumps(receipt_nf)
        manifest.pop("original_fit_sha256", None)
        self.assertTrue(run.InspectCirStatus("BG1")["isOfficialDefault"])

    def test_silver_reseed_player1_reorder_master_disable_and_batched_options(self):
        env = _make_runtime()
        chm, run, lua, g = env["chm"], env["run"], env["lua"], env["g"]
        # Seed EEex options mock to simulate hiding Options flushing cached _workingValue.
        opt_store = {}
        g["_py_optReg"] = lambda oid, opt: opt_store.__setitem__(oid, opt)
        g["_py_optGet"] = lambda oid: opt_store.get(oid)
        lua.execute("""
        function EEex_Options_Get(id) return _py_optGet(id) end
        """)
        for oid in list(chm["_OPTION_IDS"].values()):
            key = oid.replace("CBRCHM_", "")
            opt_store[oid] = lua.table_from({
                "_workingValue": 1,
                "_read": lambda self, k=key: chm.GetOption(k),
                "_set": lambda self, v, _fr=False: self.__setitem__("_workingValue", v),
                "_setWorkingValue": lambda self, v: self.__setitem__("_workingValue", v),
            })
        sel_s = run.SelectPreset(2, 2)
        p = chm.ApplyPendingRunSelection(sel_s)
        self.assertEqual(2, p["tier"])
        # All 6 brutal options' cached working values MUST be 0 after Silver selection!
        for bk in ("LethalDragonMelee", "ChapterXpCaps", "BridgeSequencers", "StrictPotions", "BackTravelClosed", "BaelothSpellbook"):
            self.assertEqual(0, opt_store[f"CBRCHM_{bk}"]["_workingValue"], bk)

        # Disabling master Enabled in Silver downgrades to Custom and cert shows 0 active rules.
        chm.SetOption("Enabled", 0)
        self.assertEqual(3, chm.GetRunProfile()["tier"])
        data_off = env["crt"].BuildCertificateData("BG1", chm.GetRunProfile())
        self.assertEqual(0, len(data_off["rulesOn"]))

        # Reordered portraits: real Player1 (id=42) is in portrait slot 2, companion (id=99) in slot 0.
        comp = _SpriteObj(99, "Minsc")
        env["sprites_by_id"][99] = comp
        env["portraits"][0] = comp
        env["portraits"][2] = env["p0"]
        env["characters_order"][:] = [42, 99]
        self.assertEqual(42, chm._getPlayer1().m_id)
        data_p1 = env["crt"].BuildCertificateData("BG1", chm.GetRunProfile())
        self.assertEqual("Aerie <Hero>", data_p1["hero"])
        exp, imp = env["marshal"]["CEBG_RunProfile"]
        self.assertEqual(0, len(exp(comp)))
        self.assertEqual(3, exp(env["p0"])["tier"])

        # Batched OPTIONS_GAMEPLAY Done collects multiple downgrades into one modal after panel closes.
        p2 = chm.ApplyPendingRunSelection(run.SelectPreset(1, 2))
        env["pushed"].clear()
        env["menu_stack"].add("OPTIONS_GAMEPLAY")
        g["Infinity_ChangeOption"](12, 3, 8)
        g["Infinity_ChangeOption"](55, 1, 8)
        self.assertEqual([], env["pushed"])  # deferred until panel pops!
        env["menu_stack"].discard("OPTIONS_GAMEPLAY")
        chm.OnTick()
        self.assertEqual(["CBRCHM_TAINT_CONFIRM"], env["pushed"])
        chm.OnConfirmTaintYes()
        self.assertEqual(3, chm.GetRunProfile()["tier"])
        self.assertEqual(3, env["opts"][12])
        self.assertEqual(1, env["opts"][55])

    def test_cbrcrt_skipped_campaigns_write_failure_and_tob_start_flush(self):
        env = _make_runtime()
        crt, chm, files, gl = env["crt"], env["chm"], env["files"], env["globals"]
        # Direct SoD start (ENDOFBG1=1, BD0100) skips BG1 cert!
        gl["ENDOFBG1"] = 1
        gl["CHAPTER"] = 8
        p_sod = chm.ApplyPendingRunSelection(env["run"].SelectPreset(1, 2))
        self.assertTrue(p_sod["skippedCampaigns"]["BG1"])
        crt.CheckMilestones(p_sod)
        self.assertFalse(any("-BG1.html" in k for k in files))

        # Write failure MUST NOT mark emitted or notify success, allowing retry.
        env["write_should_fail"][0] = True
        res_fail, err_fail = crt.EmitCampaign("SOD", p_sod, True)
        self.assertIsNone(res_fail)
        self.assertEqual("write_failed", err_fail)
        self.assertNotIn(f"{p_sod['runId']}:SOD", crt["_state"]["emitted"])
        env["write_should_fail"][0] = False
        res_ok = crt.EmitCampaign("SOD", p_sod, True)
        self.assertIsNotNone(res_ok)
        self.assertIn(f"{p_sod['runId']}:SOD", crt["_state"]["emitted"])
        html = files[res_ok["htmlPath"]]
        self.assertIn("Aerie &lt;Hero&gt;", html)

        # ToB deferred modal clears pendingModal only when ShowCertificateModal returns true.
        env["pushed"].clear()
        crt.EmitCampaign("TOB", p_sod, True)
        self.assertEqual([], env["pushed"])
        env["g"]["_py_pushMenu"] = lambda n: False
        self.assertFalse(crt.FlushPendingModal())
        self.assertIsNotNone(crt["_state"]["pendingModal"])
        env["g"]["_py_pushMenu"] = lambda n: (env["pushed"].append(n), True)[-1]
        self.assertTrue(crt.FlushPendingModal())
        self.assertIsNone(crt["_state"]["pendingModal"])
        self.assertEqual(["CBRCRT_MENU"], env["pushed"])

    def test_live_toggle_wrappers_110_301_331_and_emotion_docs(self):
        # Verify Emotion descriptions document exact non-EEex wording (@3012/@3014) and live-toggleable EEex wording (@3017/@3018) (#32).
        setup_tra = (ROOT / "chriz-bg-rebalance/languages/english/setup.tra").read_text(encoding="utf-8")
        self.assertEqual(2, setup_tra.count("A creature can be affected by only one of Emotion, Courage and Emotion, Hope at a time. Applying either spell removes the other."))
        self.assertEqual(2, setup_tra.count("While Challenge Mode's Emotion exclusivity rule is active"))

        # 110 M_CBRDVG.lua
        lua = LuaRuntime(unpack_returned_tuples=True)
        g = lua.globals()
        applied = []
        active = {"LethalDragonMelee": False}
        g["EEex_Active"] = True
        g["_py_getStat"] = lambda t, s: 0
        g["_py_apply"] = lambda t, args: applied.append(dict(args))
        g["_py_active"] = lambda k: active.get(k, False)
        lua.execute("""
        function EEex_Sprite_GetStat(t, s) return _py_getStat(t, s) end
        function EEex_GameObject_ApplyEffect(t, a) return _py_apply(t, a) end
        CBRCHM = { IsRuleActive = function(k) return _py_active(k) end }
        """)
        lua.execute((LUA_DIR / "M_CBRDVG.lua").read_text(encoding="utf-8"))
        eff = lua.table_from({"m_sourceId": 1, "m_sourceTarget": 2, "m_sourceType": 1, "m_sourceFlags": 0, "m_sourceRes": lua.table_from({"get": lambda self: "DRAG"})})
        g["CBRDVGO"](eff, object())
        self.assertEqual([], applied)
        active["LethalDragonMelee"] = True
        g["CBRDVGO"](eff, object())
        self.assertEqual(1, len(applied))
        self.assertEqual(13, applied[0]["effectID"])

        # 301 M_CBREMO.lua
        lua_em = LuaRuntime(unpack_returned_tuples=True)
        ge = lua_em.globals()
        em_applied = []
        em_active = {"EmotionNoStack": False}
        ge["_py_apply"] = lambda t, args: em_applied.append(dict(args))
        ge["_py_active"] = lambda k: em_active.get(k, False)
        lua_em.execute("""
        function EEex_GameObject_ApplyEffect(t, a) return _py_apply(t, a) end
        CBRCHM = { IsRuleActive = function(k) return _py_active(k) end }
        """)
        em_tpa = (ROOT / "chriz-bg-rebalance/lib/emotion_hope_courage.tpa").read_text(encoding="utf-8")
        em_chunk = em_tpa.split("<<<<<<<< .../cbr-emotion-live.lua\n", 1)[1].split("\n>>>>>>>>", 1)[0]
        em_chunk = em_chunk.replace("%courage_resref%", "CBRCRG").replace("%hope_resref%", "CBRHOP").replace("%cbr_em_live_active%", "1")
        lua_em.execute(em_chunk)
        em_eff = lua_em.table_from({"m_effectAmount": 1, "m_sourceRes": lua_em.table_from({"get": lambda self: "CBRCRG"})})
        ge["CBREMOEX"](em_eff, object())
        self.assertEqual([], em_applied)
        em_active["EmotionNoStack"] = True
        ge["CBREMOEX"](em_eff, object())
        self.assertEqual([("CBRHOP", 321)], [(x["res"], x["effectID"]) for x in em_applied])

        # 331 M_CBRPGU.lua (includes linked SPL source)
        pu_tpa = (ROOT / "chriz-bg-rebalance/lib/potion_uniqueness.tpa").read_text(encoding="utf-8")
        genius_branch = pu_tpa.split("ACTION_IF (genius_exempt AND pu_genius) BEGIN", 1)[1]
        self.assertIn("cbr_pu_links", genius_branch[:3000])
        self.assertIn("pu_cur_refs", genius_branch[:3000])
        self.assertIn("cbr_pu_genius_spls", genius_branch[:3000])
        self.assertIn("has_drink", genius_branch)
        self.assertIn("first_actor_ab", genius_branch)
        pu_chunk = pu_tpa.split("<<<<<<<< .../cbr-potion-genius-live.lua\n", 1)[1].split("\n>>>>>>>>", 1)[0]
        pu_chunk = pu_chunk.replace("%pu_genius_hook_ok%", "1").replace("%pu_genius_lua_list%", '  "POTN29",\n  "SPWI_GEN",\n').replace("%pu_genius_clone_list%", '  "CBRPG000",\n')
        lua_pu = LuaRuntime(unpack_returned_tuples=True)
        gp = lua_pu.globals()
        pu_applied = []
        pu_active = {"StrictPotions": False}
        gp["_py_apply"] = lambda t, args: pu_applied.append(dict(args))
        gp["_py_active"] = lambda k: pu_active.get(k, False)
        lua_pu.execute("function EEex_GameObject_ApplyEffect(t, a) return _py_apply(t, a) end")
        lua_pu.execute(pu_chunk)
        gp["CBRPGUNQ"](None, object())
        self.assertEqual([], pu_applied)
        lua_pu.execute("CBRCHM = { IsRuleActive = function(k) return _py_active(k) end }")
        pu_active["StrictPotions"] = True
        gp["CBRPGUNQ"](None, object())
        self.assertEqual([("POTN29", 321), ("SPWI_GEN", 321)], [(x["res"], x["effectID"]) for x in pu_applied])

    def test_challenge_runtime_replaces_ar6200_even_with_existing_readonly_ref(self):
        # Verify challenge_mode_runtime.tpa no longer bails on read-only CEBG_TOB_COMPLETE reference.
        tpa = (ROOT / "chriz-bg-rebalance/lib/challenge_mode_runtime.tpa").read_text(encoding="utf-8")
        self.assertIn('SetGlobal("CEBG_TOB_COMPLETE","GLOBAL",1)', tpa)
        self.assertIn("DELETE_BYTES cbr_p cbr_l", tpa)
        self.assertIn("AR6200.BCS is absent", tpa)

    def test_301_and_331_eeex_live_hooks_and_cir_scanner_clean(self):
        self.assertTrue(REF_WEIDU.is_file(), f"Missing tracked WeiDU at {REF_WEIDU}")
        with tempfile.TemporaryDirectory(prefix="cbr-cir-scan-") as raw:
            root = Path(raw)
            (root / "override").mkdir()
            (root / "WeiDU.log").write_text("", encoding="ascii")
            scan_dir = root / "scan_inputs"
            scan_dir.mkdir()
            expected_files = []
            for p in sorted(LUA_DIR.iterdir()):
                if p.suffix.lower() in (".lua", ".menu"):
                    (scan_dir / p.name).write_bytes(p.read_bytes())
                    expected_files.append(p.name)
            # Also scan generated Lua templates from 301 and 331.
            em_tpa = (ROOT / "chriz-bg-rebalance/lib/emotion_hope_courage.tpa").read_text(encoding="utf-8")
            em_chunk = em_tpa.split("<<<<<<<< .../cbr-emotion-live.lua\n", 1)[1].split("\n>>>>>>>>", 1)[0]
            (scan_dir / "M_CBREMO.lua").write_text(em_chunk.replace("%courage_resref%", "CBRCRG").replace("%hope_resref%", "CBRHOP"), encoding="utf-8")
            expected_files.append("M_CBREMO.lua")
            pu_tpa = (ROOT / "chriz-bg-rebalance/lib/potion_uniqueness.tpa").read_text(encoding="utf-8")
            pu_chunk = pu_tpa.split("<<<<<<<< .../cbr-potion-genius-live.lua\n", 1)[1].split("\n>>>>>>>>", 1)[0]
            (scan_dir / "M_CBRPGU.lua").write_text(pu_chunk.replace("%pu_genius_lua_list%", '  "POTN29",\n'), encoding="utf-8")
            expected_files.append("M_CBRPGU.lua")
            # Also scan generated Modpack 235 and 680 templates when the sibling worktree/repo is present.
            mp_candidates = []
            env_mp = os.environ.get("CHRIZ_BG_MODPACK_DIR")
            if env_mp:
                mp_candidates.append(Path(env_mp))
            else:
                mp_candidates.extend([Path(r"C:\Temp\wt-modpack-runmodes"), ROOT.parent / "chriz-bg-modpack"])
            found_mp = False
            for mp_root in mp_candidates:
                bae_tpa = mp_root / "chriz-bg-modpack/lib/cbm_baeloth_spellbook.tpa"
                ewp_tpa = mp_root / "chriz-bg-modpack/lib/cbm_eet_world_progression.tpa"
                if bae_tpa.is_file() and ewp_tpa.is_file():
                    bae_chunk = bae_tpa.read_text(encoding="utf-8").split("<<<<<<<< .../cbm-baeloth-runtime.lua\n", 1)[1].split("\n>>>>>>>>", 1)[0]
                    (scan_dir / "M_CBMBAE.lua").write_text(bae_chunk.replace("%cbmb_lua_choices%", "").replace("%cbmb_lua_allow%", ""), encoding="utf-8")
                    expected_files.append("M_CBMBAE.lua")
                    ewp_chunk = ewp_tpa.read_text(encoding="utf-8").split("<<<<<<<< .../cbm-ewp-live.lua\n", 1)[1].split("\n>>>>>>>>", 1)[0]
                    (scan_dir / "M_CBMEWP.lua").write_text(
                        ewp_chunk.replace("%cbme_r_sod_bg1%", "1").replace("%cbme_r_soa_bg1%", "1").replace("%cbme_r_tob_soa%", "1").replace("%cbme_lua_rows%", ""),
                        encoding="utf-8",
                    )
                    expected_files.append("M_CBMEWP.lua")
                    found_mp = True
                    break
            if (os.environ.get("CHRIZ_REQUIRE_MODPACK_SCAN") == "1" or env_mp) and not found_mp:
                self.fail(f"Required Modpack checkout not found in {mp_candidates}")

            cir_tpa = _resolve_cir_tpa(root).as_posix()
            tp2 = root / "scan.tp2"
            tp2.write_text(
                "\nBACKUP ~weidu_external/backup/scan~\n"
                "AUTHOR ~test~\n"
                "BEGIN ~Scan CBR Lua/Menu against CIR~ DESIGNATED 0\n"
                f"INCLUDE ~{cir_tpa}~\n"
                "OUTER_SET scanned = 0\n"
                f"ACTION_BASH_FOR ~{scan_dir.as_posix()}~ ~^.*\\.\\(lua\\|menu\\)$~ BEGIN\n"
                "  COPY - ~%BASH_FOR_FILESPEC%~ ~override/%BASH_FOR_FILE%~\n"
                "    LPF flir_campaign_runtime_scan_ui\n"
                "      RET flir_rt_problem flir_rt_line flir_rt_form\n"
                "    END\n"
                "    PATCH_IF flir_rt_problem != 0 BEGIN\n"
                "      PATCH_FAIL ~CIR scanner rejected %BASH_FOR_FILE% (problem=%flir_rt_problem% line=%flir_rt_line% form=%flir_rt_form%)~\n"
                "    END\n"
                "    SET scanned += 1\n"
                "END\n"
                "PRINT ~SCANNED_CLEAN=%scanned%~\n",
                encoding="utf-8",
            )
            res = subprocess.run(
                [str(REF_WEIDU), "--no-exit-pause", "--noautoupdate", "--nogame",
                 str(tp2), "--force-install-list", "0"],
                cwd=root, capture_output=True, text=True, timeout=60, check=False,
            )
            out = res.stdout + res.stderr
            self.assertEqual(0, res.returncode, out)
            self.assertIn("SUCCESSFULLY INSTALLED", out)
            self.assertNotIn("CIR scanner rejected", out)
            self.assertIn(f"SCANNED_CLEAN={len(expected_files)}", out)
            self.assertGreaterEqual(len(expected_files), 10)

    def test_multi_destroy_in_chargen_retains_silver_and_start_menu_clears(self):
        env = _make_runtime()
        run, chm, lua, g = env["run"], env["chm"], env["lua"], env["g"]
        run["_state"]["pendingLaunchFn"] = lua.eval("function() return true end")
        sel = run.SelectPreset(2, 2)  # Silver Classic
        self.assertEqual("starting", run["_state"]["pendingLaunchPhase"])
        # Simulate multiple GameState_Destroyed transitions during chargen/import/prologue.
        run.OnGameDestroyed()
        self.assertEqual("in_chargen", run["_state"]["pendingLaunchPhase"])
        run.OnGameDestroyed()
        self.assertEqual("in_chargen", run["_state"]["pendingLaunchPhase"])
        self.assertIsNotNone(run.PeekPendingSelection())
        # World init arrives at Candlekeep gameTime=31539 (> 30 ticks) and must still apply Silver.
        env["world_tick"][0] = 31539
        chm._state["profile"] = None
        chm._state["marshalledProfile"] = None
        chm._syncSaveGlobals(True)
        self.assertEqual(2, chm.GetRunProfile()["tier"])
        for bk in ("LethalDragonMelee", "ChapterXpCaps", "BridgeSequencers", "StrictPotions", "BackTravelClosed", "BaelothSpellbook"):
            self.assertEqual(0, chm.GetOption(bk), bk)

        # Backing out to START menu clears any abandoned pending selection.
        run["_state"]["pendingLaunchFn"] = lua.eval("function() return true end")
        run.SelectPreset(1, 2)
        self.assertIsNotNone(run.PeekPendingSelection())
        g["__start_open_called"] = False
        lua.execute("""
        local fnStore = {}
        local nextRef = 1
        function EEex_Menu_GetItemFunction(ref) return fnStore[ref] end
        function EEex_Menu_SetItemFunction(ref, fn) fnStore[ref] = fn end
        function EEex_Menu_Find(name)
            if name == "START" then
                local r = nextRef; nextRef = nextRef + 1
                fnStore[r] = function() __start_open_called = true end
                return { reference_onOpen = r, items = nil }
            end
            return nil
        end
        __fire_start_open = function() fnStore[1]() end
        """)
        run.ResetHooks()
        run.InstallMenuHooks()
        self.assertTrue(run["_state"]["hookedMenus"]["START"])
        g["__fire_start_open"]()
        self.assertIsNotNone(run.PeekPendingSelection())
        run.OnGameDestroyed()  # The engine has now entered character generation.
        g["__fire_start_open"]()
        self.assertTrue(g["__start_open_called"])
        self.assertIsNone(run.PeekPendingSelection())

    def test_eet_double_dash_quicksave_detection_and_ownership(self):
        env = _make_runtime()
        irn, files, dirs = env["irn"], env["files"], env["dirs"]
        root = irn.GetProfileRoot()
        dd_qs = f"{root}\\save\\000000001--Quick-Save"
        dirs.add(dd_qs)
        files[f"{dd_qs}\\BALDUR.GAM"] = "sig-v1"
        sigs = {"v": 1}
        irn["_requestSaveOverride"] = None
        env["g"]["_py_dd_sig"] = lambda d: f"{d}:{sigs['v']}" if d == dd_qs else None
        env["g"]["_py_dd_exists"] = lambda d: d in dirs
        env["g"]["_py_dd_copy"] = lambda src, dst: (dirs.add(dst), True)[-1]
        env["g"]["_py_dd_qs"] = lambda _q: (sigs.__setitem__("v", 2), True)[-1]
        env["lua"].execute("""
        CBRIRN._saveSignatureOverride = function(d) return _py_dd_sig(d) end
        CBRIRN._dirExistsOverride = function(d) return _py_dd_exists(d) end
        CBRIRN._copyDirOverride = function(s, d) return _py_dd_copy(s, d) end
        worldScreen = { OnQuickSaveButtonClick = function(self, q) return _py_dd_qs(q) end }
        """)
        p = env["lua"].table_from({
            "runId": "run-dd-1", "ironman": 1, "deaths": 0, "emergencyReloads": 0,
            "consoleInterventions": 0, "activeSnapshotSeq": 0,
        })
        self.assertTrue(irn.RequestCheckpoint(p, "lab_dd", 1, "BG2600"))
        irn._pollPendingCheckpoint(p)
        self.assertEqual(1, p["activeSnapshotSeq"])
        self.assertEqual("run-dd-1", files[f"{dd_qs}\\cebg_run_id.txt"])
        self.assertEqual(dd_qs, irn.GetOwnedActiveSaveDir("run-dd-1"))
        self.assertIn(f"{root}\\Ironman\\Backups\\run-dd-1\\chapter-01", dirs)
        self.assertIn(f"{root}\\Ironman\\Backups\\run-dd-1\\interval-cur", dirs)

    def test_windows_copydirstaged_real_filesystem(self):
        import sys
        if sys.platform != "win32":
            self.skipTest("Windows-only cmd/robocopy test")
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.execute((LUA_DIR / "CBRIRN.lua").read_text(encoding="utf-8"))
        irn = lua.globals()["CBRIRN"]
        with tempfile.TemporaryDirectory(prefix="Baldur's Gate (Test) ") as raw:
            root = Path(raw)
            src = root / "save" / "000000001--Quick-Save"
            dst = root / "Ironman" / "Backups" / "run-fs-1" / "chapter-01"
            src.mkdir(parents=True)
            gam_v1 = bytearray(_make_valid_gam(1, n_vars=1))
            gam_v2 = bytearray(gam_v1)
            gam_v2[-1] = 2
            (src / "BALDUR.GAM").write_bytes(bytes(gam_v1))
            (src / "BALDUR.SAV").write_bytes(_make_sav(b"bytes"))
            (src / "cebg_run_id.txt").write_text("run-fs-1", encoding="utf-8")
            self.assertTrue(irn._ensureDir(str(dst.parent)))
            self.assertTrue(irn._copyDirStaged(str(src), str(dst)))
            self.assertTrue((dst / "BALDUR.GAM").is_file())
            self.assertEqual("run-fs-1", (dst / "cebg_run_id.txt").read_text(encoding="utf-8"))
            self.assertFalse(Path(str(dst) + ".staging").exists())
            # Overwriting an existing backup swaps cleanly and removes .old.
            (src / "BALDUR.GAM").write_bytes(bytes(gam_v2))
            self.assertTrue(irn._copyDirStaged(str(src), str(dst)))
            self.assertEqual(bytes(gam_v2), (dst / "BALDUR.GAM").read_bytes())
            self.assertFalse(Path(str(dst) + ".old").exists())
            # Missing source returns False without touching existing backup.
            self.assertFalse(irn._copyDirStaged(str(root / "missing"), str(dst)))
            self.assertEqual(bytes(gam_v2), (dst / "BALDUR.GAM").read_bytes())

    def test_isironmanlocked_does_not_clobber_pending_silver_new_game(self):
        env = _make_runtime()
        irn, run, chm = env["irn"], env["run"], env["chm"]
        run["_state"]["pendingLaunchFn"] = env["lua"].eval("function() return true end")
        run.SelectPreset(2, 2)  # Silver Classic (non-Ironman)
        chm._state["profile"] = None
        chm._state["marshalledProfile"] = None
        # Engine calling saveScreen/optionsScreen guards before first tick must NOT create a Gold profile!
        self.assertFalse(irn.IsIronmanLocked())
        self.assertIsNone(chm._state["profile"])
        self.assertIsNotNone(run.PeekPendingSelection())
        # First world tick applies Silver cleanly with all 6 brutal rules OFF.
        env["world_tick"][0] = 31540
        chm._syncSaveGlobals(True)
        self.assertEqual(2, chm.GetRunProfile()["tier"])
        for bk in ("LethalDragonMelee", "ChapterXpCaps", "BridgeSequencers", "StrictPotions", "BackTravelClosed", "BaelothSpellbook"):
            self.assertEqual(0, chm.GetOption(bk), bk)

    def test_ontick_applies_pending_silver_even_when_companion_module_reads_profile(self):
        env = _make_runtime()
        chm, run, lua, g = env["chm"], env["run"], env["lua"], env["g"]
        run["_state"]["pendingLaunchFn"] = lua.eval("function() return true end")
        run.SelectPreset(2, 2)  # Silver Classic
        run.OnGameDestroyed()   # in_chargen
        run["_state"]["pendingLaunchPhase"] = "entering_world"
        chm._state["profile"] = None
        chm._state["marshalledProfile"] = None
        # Simulate CBMEWP calling GetRunProfile() inside _syncCompanionModules().
        lua.execute("""
        CBMEWP = {
            SyncBackTravel = function(_open)
                local p = CBRCHM.GetRunProfile()
                return p ~= nil
            end
        }
        """)
        env["world_tick"][0] = 31540
        chm.OnTick()
        self.assertEqual(2, chm.GetRunProfile()["tier"])
        for bk in ("LethalDragonMelee", "ChapterXpCaps", "BridgeSequencers", "StrictPotions", "BackTravelClosed", "BaelothSpellbook"):
            self.assertEqual(0, chm.GetOption(bk), bk)

    def test_remediation_ironman_transactional_and_storage_guard(self):
        env = _make_runtime()
        irn, lua, g = env["irn"], env["lua"], env["g"]
        saved_overrides = (irn["_writeOverride"], irn["_readOverride"], irn["_mkdirOverride"], irn["_copyDirOverride"], irn["_clockOverride"])
        lua.execute("""
        _saved_io, _saved_os = io, os
        io = nil
        os = nil
        CBRIRN._writeOverride = nil
        CBRIRN._readOverride = nil
        CBRIRN._mkdirOverride = nil
        CBRIRN._copyDirOverride = nil
        CBRIRN._clockOverride = nil
        """)
        self.assertFalse(irn.IsStorageAvailable())
        self.assertFalse(irn.IsIronmanLocked())
        p_no = lua.table_from({"runId": "run-ns", "ironman": 1, "activeSnapshotSeq": 0})
        self.assertFalse(irn.RequestCheckpoint(p_no, "chapter", 1, "BG2600"))
        lua.execute("io, os = _saved_io, _saved_os")
        irn["_writeOverride"], irn["_readOverride"], irn["_mkdirOverride"], irn["_copyDirOverride"], irn["_clockOverride"] = saved_overrides
        self.assertTrue(irn.IsStorageAvailable())

        save_calls = [0]
        g["_py_fail_save"] = lambda p, reason, ch, ar, seq: (save_calls.__setitem__(0, save_calls[0] + 1), "/nonexistent/save")[1]
        lua.execute("""
        CBRIRN._requestSaveOverride = function(p, r, c, a, s) return _py_fail_save(p, r, c, a, s) end
        CBRIRN._dirExistsOverride = function(_d) return false end
        """)
        p = lua.table_from({"runId": "run-backoff", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
        irn.OnTick(p, False, False, 1, "BG2600")
        for t in range(1, 21):
            env["world_tick"][0] = 100 + t
            irn.OnTick(p, False, False, 1, "BG2700")
        self.assertEqual(1, save_calls[0])
        self.assertEqual(0, p["activeSnapshotSeq"])
        self.assertIsNone(p["stagedSnapshotSeq"])

        dirs = env["dirs"]
        root = irn.GetProfileRoot()
        src = f"{root}\\save\\000000001--Quick-Save"
        dirs.add(src)
        g["_py_ok_save"] = lambda p_, r, c, a, s: src
        g["_py_ok_dir"] = lambda d: d in dirs
        g["_py_ok_copy"] = lambda s, d: (dirs.add(d), True)[-1]
        fail_j = [True]
        orig_write = irn["_writeOverride"]
        g["_py_orig_write"] = orig_write
        g["_py_jwrite"] = lambda path, content: False if (fail_j[0] and str(path).endswith("run-jf.json")) else orig_write(path, content)
        lua.execute("""
        CBRIRN._requestSaveOverride = function(p, r, c, a, s) return _py_ok_save(p, r, c, a, s) end
        CBRIRN._dirExistsOverride = function(d) return _py_ok_dir(d) end
        CBRIRN._copyDirOverride = function(s, d) return _py_ok_copy(s, d) end
        CBRIRN._writeOverride = function(path, content) return _py_jwrite(path, content) end
        """)
        irn.ResetSession()
        p_jf = lua.table_from({"runId": "run-jf", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
        self.assertFalse(irn.RequestCheckpoint(p_jf, "area", 1, "BG2700"))
        self.assertEqual(0, p_jf["activeSnapshotSeq"])
        self.assertIsNone(p_jf["stagedSnapshotSeq"])
        irn["_writeOverride"] = orig_write

        irn.ResetSession()
        p_aborted = lua.table_from({"runId": "run-stg", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "stagedSnapshotSeq": 1})
        j_stg = irn.SyncOnLoad(p_aborted)
        self.assertEqual(0, j_stg["activeSnapshotSeq"])
        self.assertEqual(0, j_stg["emergencyReloads"])
        self.assertIsNone(p_aborted["stagedSnapshotSeq"])

        j_stg["activeSnapshotSeq"] = 1
        self.assertTrue(irn.SaveJournal(j_stg))
        irn.ResetSession()
        p_ok = lua.table_from({"runId": "run-stg", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "stagedSnapshotSeq": 1})
        j_ok = irn.SyncOnLoad(p_ok)
        self.assertEqual(0, j_ok["emergencyReloads"])
        self.assertEqual(1, p_ok["activeSnapshotSeq"])

    def test_remediation_3phase_interval_rollback_and_mpsave_full_sig(self):
        lua = LuaRuntime(unpack_returned_tuples=True)
        g = lua.globals()
        lua.execute((LUA_DIR / "CBRIRN.lua").read_text(encoding="utf-8"))
        irn = lua.globals()["CBRIRN"]
        with tempfile.TemporaryDirectory(prefix="cbr-irn-3p-") as raw:
            root = Path(raw)
            irn["_profileRootOverride"] = str(root)
            g["_py_mp_clk"] = lambda: 1000
            lua.execute("CBRIRN._clockOverride = function() return _py_mp_clk() end")
            mp_qs = root / "mpsave" / "000000001--Quick-Save-3"
            mp_qs.mkdir(parents=True)
            gam1 = _make_valid_gam(10)
            gam2_base = _make_valid_gam(20)
            (mp_qs / "BALDUR.GAM").write_bytes(gam1)
            (mp_qs / "BALDUR.SAV").write_bytes(_make_sav(b"v1"))
            (mp_qs / "cebg_run_id.txt").write_text("run-mp", encoding="utf-8")

            p_mp = lua.table_from({"runId": "run-mp", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            g["_py_list"] = lambda d: lua.table_from(["000000001--Quick-Save-3"]) if str(d).endswith("mpsave") else lua.table_from([])
            g["_py_mp_exists"] = lambda p: Path(str(p)).is_file()
            g["_py_qs_write"] = lambda _q: (
                (mp_qs / "BALDUR.GAM").write_bytes(gam2_base + str(p_mp["stagedCheckpointToken"] or "").encode("ascii")),
                (mp_qs / "BALDUR.SAV").write_bytes(_make_sav(b"v2")),
                True,
            )[-1]
            def _atomic_write(path, content):
                p = Path(str(path))
                p.parent.mkdir(parents=True, exist_ok=True)
                tmp = p.with_name(p.name + ".tmp")
                data = content.encode("utf-8") if isinstance(content, str) else bytes(content)
                tmp.write_bytes(data)
                os.replace(tmp, p)
                return True
            g["_py_atomic_write"] = _atomic_write
            lua.execute("""
            e = { IsMultiplayer = function() return true end }
            CBRIRN._listDirOverride = function(d) return _py_list(d) end
            CBRIRN._fileExistsOverride = function(p) return _py_mp_exists(p) end
            CBRIRN._writeOverride = function(p, c) return _py_atomic_write(p, c) end
            worldScreen = { OnQuickSaveButtonClick = function(self, q) return _py_qs_write(q) end }
            """)
            self.assertTrue(irn.RequestCheckpoint(p_mp, "mp_test", 1, "BG2600"))
            irn._pollPendingCheckpoint(p_mp, True)
            self.assertEqual(1, p_mp["activeSnapshotSeq"])

            broot = root / "Ironman" / "Backups" / "run-mp"
            prev_dir = broot / "interval-prev"
            cur_dir = broot / "interval-cur"
            prev_dir.mkdir(parents=True, exist_ok=True)
            prev_gam = _make_valid_gam(1, b"-prev")
            cur_gam = _make_valid_gam(2, b"-cur")
            (prev_dir / "BALDUR.GAM").write_bytes(prev_gam)
            (prev_dir / "BALDUR.SAV").write_bytes(_make_sav(b"prev"))
            (cur_dir / "BALDUR.GAM").write_bytes(cur_gam)
            (cur_dir / "BALDUR.SAV").write_bytes(_make_sav(b"cur"))
            import shutil
            def _move(src_s, dst_s):
                s_p, d_p = Path(src_s), Path(dst_s)
                if s_p.name.startswith("interval-cur.") and s_p.name.endswith(".staging") and d_p.name == "interval-cur":
                    return False
                if d_p.exists():
                    shutil.rmtree(d_p)
                shutil.move(str(s_p), str(d_p))
                return True
            g["_py_move"] = _move
            lua.execute("CBRIRN._moveDirOverride = function(s, d) return _py_move(s, d) end")
            self.assertFalse(irn.RotateIntervalBackup("run-mp", str(mp_qs)))
            self.assertEqual(prev_gam, (prev_dir / "BALDUR.GAM").read_bytes())
            self.assertEqual(cur_gam, (cur_dir / "BALDUR.GAM").read_bytes())

    def test_remediation_deferred_guards_cir_verify_sod_skip_and_rules(self):
        env = _make_runtime()
        irn, chm, crt, run, lua, g = env["irn"], env["chm"], env["crt"], env["run"], env["lua"], env["g"]
        irn.InstallMenuGuards()
        called = []
        g["_py_called"] = lambda tag: called.append(tag)
        lua.execute("""
        optionsScreen = { SaveGame = function() _py_called("opt_save") end, QuitGame = function() _py_called("opt_quit") end }
        saveScreen = { SaveGame = function() _py_called("ss_save") end }
        storeScreen = { OnRentRoomButtonClick = function() _py_called("rent") end }
        startEngine = { OnContinueGame = function() _py_called("cont") end }
        """)
        irn.InstallMenuGuards()
        self.assertTrue(irn["_state"]["saveGuardWrapped"])
        self.assertTrue(irn["_state"]["wrappedGuards"]["optionsScreen.QuitGame"])
        self.assertTrue(irn["_state"]["wrappedGuards"]["storeScreen.OnRentRoomButtonClick"])
        self.assertTrue(irn["_state"]["wrappedGuards"]["startEngine.OnContinueGame"])

        self.assertIn("DungeonPursuit", list(chm["OPTIONAL_KEYS"].values()))
        self.assertEqual(1, chm["OPTION_DEFAULTS"]["DungeonPursuit"])
        run["_state"]["pendingLaunchFn"] = lua.eval("function() return true end")
        run.SelectPreset(2, 2)
        env["world_tick"][0] = 31540
        chm._syncSaveGlobals(True)
        self.assertEqual(2, chm.GetRunProfile()["tier"])
        chm.SetOption("DungeonPursuit", 0)
        self.assertEqual(2, chm.GetRunProfile()["tier"])

        chm._state["profile"]["activeSnapshotSeq"] = 7
        chm._syncSaveGlobals(False)
        self.assertEqual(7, env["globals"].get("CEBG_RUN_SNAP_SEQ"))

        chm._state["profile"] = None
        chm._state["marshalledProfile"] = None
        chm._state["cirWaitTicks"] = 0
        env["globals"]["flpr_state"] = 0
        env["globals"]["CEBG_RUN_PROFILE_V"] = 0
        env["globals"]["CEBG_CHALLENGE_PURE"] = 0
        env["globals"]["CEBG_CHALLENGE_TAINTED"] = 0
        env["world_tick"][0] = 31540
        chm.ApplyPendingRunSelection(lua.table_from({
            "tier": 1, "requestedTier": 1, "world": 1, "requestedWorld": 1,
            "ironman": 0, "ddEligible": 0, "capturedRevision": "a" * 64, "rules": chm["OPTION_DEFAULTS"],
        }))
        # Frozen world clock over 46 sync calls must NOT downgrade prematurely;
        # after 45 real world ticks without flpr_state=2, it downgrades to Custom.
        for _ in range(46):
            chm._syncSaveGlobals(True)
        self.assertEqual(1, chm.GetRunProfile()["tier"])
        self.assertFalse(chm.GetRunProfile()["_sessionCirVerified"])
        env["world_tick"][0] += 46
        chm._syncSaveGlobals(True)
        self.assertEqual(3, chm.GetRunProfile()["tier"])
        self.assertTrue(chm.GetRunProfile()["_sessionCirVerified"])

        on_stack = [1]
        g["_py_onstack"] = lambda name: on_stack[0] if name == "OPTIONS_GAMEPLAY" else 0
        lua.execute("function Infinity_IsMenuOnStack(n) return _py_onstack(n) end")
        chm._state["profile"]["tier"] = 2
        chm._state["optionBatchScheduled"] = True
        chm._state["pendingOptionBatch"] = lua.table_from([lua.table_from({"optId": 12, "oid": 12, "val": 1, "panelId": 8, "extra": lua.table_from([])})])
        env["world_tick"][0] = 31550
        chm.OnTick()
        self.assertTrue(chm._state["optionBatchScheduled"])

        env["globals"]["CHAPTER"] = 14
        env["globals"]["CSR_SOD_SKIPPED"] = 1
        env["globals"]["CBM_EWP_SOA"] = 0
        env["globals"]["CBM_EWP_TOB"] = 0
        p_skip = lua.table_from({"runId": "run-skip", "tier": 1, "world": 2, "ironman": 0, "ddEligible": 0, "skippedCampaigns": lua.table_from({}), "emittedCampaigns": lua.table_from({}), "rules": chm["OPTION_DEFAULTS"]})
        crt.CheckMilestones(p_skip)
        self.assertTrue(p_skip["skippedCampaigns"]["SOD"])
        self.assertIsNone(p_skip["emittedCampaigns"]["SOD"])

        attempts = [0]
        g["_py_fail_mkdir"] = lambda _d: (attempts.__setitem__(0, attempts[0] + 1), False)[-1]
        lua.execute("CBRIRN._mkdirOverride = function(d) return _py_fail_mkdir(d) end")
        env["globals"]["ENDOFBG1"] = 1
        for i in range(100):
            env["world_tick"][0] = 40000 + i
            crt.CheckMilestones(p_skip)
        self.assertEqual(1, attempts[0])

    def test_weidu_ar6200_preserves_mixed_block_and_331_strips_op321(self):
        self.assertTrue(REF_WEIDU.is_file(), f"Missing tracked WeiDU at {REF_WEIDU}")
        with tempfile.TemporaryDirectory(prefix="cbr-ar6200-331-") as raw:
            root = Path(raw)
            game = Game(root, {}, public=True)
            ov = game.root / "override"
            (ov / "M___EEex.lua").write_text("-- eeex\n", encoding="ascii")
            (ov / "action.ids").write_text(
                "IDS V1.0\n30 SetGlobal(S:Name*,S:Area*,I:Value*)\n36 Continue()\n121 StartCutScene(S:CutScene*)\n",
                encoding="ascii",
            )
            (ov / "trigger.ids").write_text(
                "IDS V1.0\n0x400F Global(S:Name*,S:Area*,I:Value*)\n",
                encoding="ascii",
            )
            mixed_baf = root / "ar6200.baf"
            mixed_baf.write_text(
                'IF\n  Global("StartEndBios","AR6200",1)\n  Global("CEBG_TOB_COMPLETE","GLOBAL",0)\n  Global("OTHER_END","GLOBAL",0)\n'
                'THEN\n  RESPONSE #100\n    SetGlobal("CEBG_TOB_COMPLETE","GLOBAL",1)\n'
                '    StartCutScene("ENDCRED")\nEND\n'
                'IF\n  Global("StartEndBios","AR6200",1)\n  Global("CONSEC_MIX","GLOBAL",0)\n'
                'THEN\n  RESPONSE #30\n    SetGlobal("CEBG_TOB_COMPLETE","GLOBAL",1)\n'
                '  RESPONSE #30\n    SetGlobal("CEBG_TOB_COMPLETE","GLOBAL",1)\n'
                '  RESPONSE #40\n    StartCutScene("ENDCRED")\nEND\n'
                'IF\n  Global("StartEndBios","AR6200",1)\n  Global("CEBG_TOB_COMPLETE","GLOBAL",0)\n'
                'THEN\n  RESPONSE #100\n    Continue()\nEND\n',
                encoding="utf-8",
            )
            res_c = subprocess.run(
                [str(REF_WEIDU), "--no-auto-tp2", "--noautoupdate", "--no-exit-pause", "--game", str(game.root),
                 "--use-lang", "en_us", str(mixed_baf), "--out", str(ov)],
                cwd=game.root, capture_output=True, text=True, timeout=60, check=False,
            )
            self.assertEqual(0, res_c.returncode, res_c.stdout + res_c.stderr)
            hdr = bytearray(0x72)
            hdr[0:8] = b"ITM V1  "
            struct.pack_into("<H", hdr, 0x1C, 9)
            struct.pack_into("<I", hdr, 0x64, 0x72)
            struct.pack_into("<H", hdr, 0x68, 1)
            struct.pack_into("<I", hdr, 0x6A, 0x72 + 0x38)
            ab = bytearray(0x38)
            ab[0] = 3
            ab[0x0C] = 1
            struct.pack_into("<HH", ab, 0x1E, 2, 0)
            # Include op=148 link to CBRHLPG (in addition to op=146) to confirm both redirect to CBRPG001.
            fx1 = bytearray(0x30)
            struct.pack_into("<H", fx1, 0, 148)
            fx1[0x02] = 1; fx1[0x0C] = 1; fx1[0x12] = 100
            fx1[0x14:0x1C] = b"CBRHLPG\0"
            fx2 = bytearray(0x30)
            struct.pack_into("<H", fx2, 0, 321)
            fx2[0x02] = 1; fx2[0x0C] = 1; fx2[0x12] = 100
            fx2[0x14:0x1C] = b"POTN29\0\0"
            fx3 = bytearray(0x30)
            struct.pack_into("<H", fx3, 0, 321)
            fx3[0x02] = 1; fx3[0x0C] = 1; fx3[0x12] = 100
            fx3[0x14:0x1C] = b"POTN02\0\0"
            struct.pack_into("<HH", ab, 0x1E, 3, 0)
            (ov / "potn29.itm").write_bytes(bytes(hdr + ab + fx1 + fx2 + fx3))
            # Preceding POTN02 group ensures ACTION_CLEAR_ARRAY backing-variable bug cannot leak POTN02 into Genius.
            ab02 = bytearray(0x38); ab02[0] = 3; ab02[0x0C] = 5; struct.pack_into("<HH", ab02, 0x1E, 1, 0)
            fx02 = bytearray(0x30); struct.pack_into("<H", fx02, 0, 84); fx02[0x02] = 1; fx02[0x0C] = 0; struct.pack_into("<I", fx02, 0x0E, 600); fx02[0x12] = 100
            (ov / "potn02.itm").write_bytes(bytes(hdr + ab02 + fx02))
            # target=4 grenade POTN13 with timed op25 must NEVER receive a synthetic target=5 drink ability.
            ab13 = bytearray(0x38); ab13[0] = 3; ab13[0x0C] = 4; struct.pack_into("<HH", ab13, 0x1E, 1, 0)
            fx13 = bytearray(0x30); struct.pack_into("<H", fx13, 0, 25); fx13[0x02] = 2; fx13[0x0C] = 0; struct.pack_into("<I", fx13, 0x0E, 6); fx13[0x12] = 100
            (ov / "potn13.itm").write_bytes(bytes(hdr + ab13 + fx13))
            # Mixed [target=4 poison, target=1 timed INT] item must synthesize drink from target=1, NOT target=4!
            hdr_m = bytearray(hdr); struct.pack_into("<H", hdr_m, 0x68, 2); struct.pack_into("<I", hdr_m, 0x6A, 0x72 + 0x70)
            ab_m4 = bytearray(0x38); ab_m4[0] = 3; ab_m4[0x0C] = 4; struct.pack_into("<HH", ab_m4, 0x1E, 1, 0)
            ab_m1 = bytearray(0x38); ab_m1[0] = 3; ab_m1[0x0C] = 1; struct.pack_into("<HH", ab_m1, 0x1E, 1, 1)
            fx_m4 = bytearray(fx13)
            fx_m1 = bytearray(0x30); struct.pack_into("<H", fx_m1, 0, 19); struct.pack_into("<I", fx_m1, 0x04, 4); fx_m1[0x02] = 1; fx_m1[0x0C] = 0; struct.pack_into("<I", fx_m1, 0x0E, 300); fx_m1[0x12] = 100
            (ov / "potn03.itm").write_bytes(bytes(hdr_m + ab_m4 + ab_m1 + fx_m4 + fx_m1))
            # Linked helper SPL has self-op321 in BOTH casting-effect slice (0x6e/0x70) AND ability slice,
            # plus transitive op=333 to casting-only helper CBRHLP2 (sp_nab=0, sp_ab=0).
            spl = bytearray(0x72 + 0x28 + 0xC0)
            spl[0:8] = b"SPL V1  "
            struct.pack_into("<I", spl, 0x64, 0x72)
            struct.pack_into("<H", spl, 0x68, 1)
            struct.pack_into("<I", spl, 0x6A, 0x72 + 0x28)
            struct.pack_into("<HH", spl, 0x6E, 0, 1)
            spl[0x72] = 1; spl[0x72 + 0x0C] = 5
            struct.pack_into("<HH", spl, 0x72 + 0x1E, 3, 1)
            fx_cast = 0x72 + 0x28
            struct.pack_into("<H", spl, fx_cast, 321)
            spl[fx_cast + 0x02] = 1; spl[fx_cast + 0x0C] = 1; spl[fx_cast + 0x12] = 100
            spl[fx_cast + 0x14 : fx_cast + 0x1C] = b"CBRHLPG\0"
            fx_ab0 = fx_cast + 0x30
            struct.pack_into("<H", spl, fx_ab0, 19)
            struct.pack_into("<I", spl, fx_ab0 + 0x04, 4)
            spl[fx_ab0 + 0x0C] = 0
            struct.pack_into("<I", spl, fx_ab0 + 0x0E, 900)
            spl[fx_ab0 + 0x12] = 100
            fx_ab1 = fx_ab0 + 0x30
            struct.pack_into("<H", spl, fx_ab1, 321)
            spl[fx_ab1 + 0x02] = 1; spl[fx_ab1 + 0x0C] = 1; spl[fx_ab1 + 0x12] = 100
            spl[fx_ab1 + 0x14 : fx_ab1 + 0x1C] = b"CBRHLPG\0"
            fx_ab2 = fx_ab1 + 0x30
            struct.pack_into("<H", spl, fx_ab2, 333)
            spl[fx_ab2 + 0x02] = 1; spl[fx_ab2 + 0x0C] = 1; spl[fx_ab2 + 0x12] = 100
            spl[fx_ab2 + 0x14 : fx_ab2 + 0x1C] = b"CBRHLP2\0"
            orig_cbrhlpg_bytes = bytes(spl)
            (ov / "cbrhlpg.spl").write_bytes(orig_cbrhlpg_bytes)
            # Casting-only transitive helper: sp_ab=0, sp_nab=0, casting-effect self-op321 + op19.
            spl2 = bytearray(0x72 + 0x60)
            spl2[0:8] = b"SPL V1  "
            struct.pack_into("<I", spl2, 0x64, 0)
            struct.pack_into("<H", spl2, 0x68, 0)
            struct.pack_into("<I", spl2, 0x6A, 0x72)
            struct.pack_into("<HH", spl2, 0x6E, 0, 2)
            struct.pack_into("<H", spl2, 0x72, 321)
            spl2[0x72 + 0x02] = 1; spl2[0x72 + 0x0C] = 1; spl2[0x72 + 0x12] = 100
            spl2[0x72 + 0x14 : 0x72 + 0x1C] = b"CBRHLP2\0"
            struct.pack_into("<H", spl2, 0x72 + 0x30, 19)
            struct.pack_into("<I", spl2, 0x72 + 0x30 + 0x04, 2)
            spl2[0x72 + 0x30 + 0x0C] = 0; struct.pack_into("<I", spl2, 0x72 + 0x30 + 0x0E, 600); spl2[0x72 + 0x30 + 0x12] = 100
            orig_cbrhlp2_bytes = bytes(spl2)
            (ov / "cbrhlp2.spl").write_bytes(orig_cbrhlp2_bytes)

            rc_331, out_331 = run_public(game, 331)
            self.assertEqual(0, rc_331, out_331)
            self.assertIn("SUCCESSFULLY INSTALLED", out_331)
            rc_370, out_370 = run_public(game, 370)
            self.assertEqual(0, rc_370, out_370)
            self.assertIn("SUCCESSFULLY INSTALLED", out_370)
            m_pgu = (ov / "m_cbrpgu.lua").read_text(encoding="utf-8")
            self.assertIn('"POTN29"', m_pgu)
            self.assertIn('"CBRPG000"', m_pgu)
            self.assertIn('"CBRPG001"', m_pgu)
            self.assertNotIn('"CBRHLPG"', m_pgu)
            self.assertNotIn('"CBRHLP2"', m_pgu)
            pot = (ov / "potn29.itm").read_bytes()
            ao, na, fo = struct.unpack_from("<IHI", pot, 0x64)[0], struct.unpack_from("<H", pot, 0x68)[0], struct.unpack_from("<I", pot, 0x6A)[0]
            drink_ops = []
            for i in range(na):
                ab_off = ao + i * 0x38
                if pot[ab_off + 0x0C] in (5, 7):
                    cnt, first = struct.unpack_from("<HH", pot, ab_off + 0x1E)
                    for j in range(cnt):
                        eo = fo + (first + j) * 0x30
                        op = struct.unpack_from("<H", pot, eo)[0]
                        rs = pot[eo + 0x14 : eo + 0x1C].split(b"\x00", 1)[0].decode("ascii").upper()
                        drink_ops.append((op, rs))
            # Sorted lexicographically: CBRHLP2 -> CBRPG000, CBRHLPG -> CBRPG001!
            self.assertIn((402, "CBRPGUNQ"), drink_ops)
            self.assertIn((148, "CBRPG001"), drink_ops)
            self.assertNotIn((148, "CBRHLPG"), drink_ops)
            self.assertNotIn((321, "POTN29"), drink_ops)
            self.assertIn((321, "POTN02"), drink_ops)
            # target=4 grenade POTN13 must NOT get a synthetic drink ability.
            pot13 = (ov / "potn13.itm").read_bytes()
            ao13, na13 = struct.unpack_from("<IH", pot13, 0x64)
            targets13 = [pot13[ao13 + i * 0x38 + 0x0C] for i in range(na13)]
            self.assertEqual([4], targets13)
            # Mixed [target=4 poison, target=1 INT] POTN03 synthesizes drink from target=1 (op19), NOT poison (op25).
            pot03 = (ov / "potn03.itm").read_bytes()
            ao03, na03, fo03 = struct.unpack_from("<IHI", pot03, 0x64)
            p03_drink_ops = []
            for i in range(na03):
                ab_off = ao03 + i * 0x38
                if pot03[ab_off + 0x0C] in (5, 7):
                    cnt, first = struct.unpack_from("<HH", pot03, ab_off + 0x1E)
                    for j in range(cnt):
                        p03_drink_ops.append(struct.unpack_from("<H", pot03, fo03 + (first + j) * 0x30)[0])
            self.assertIn(19, p03_drink_ops)
            self.assertNotIn(25, p03_drink_ops)
            # Shared helper SPLs stay byte-for-byte untouched on disk!
            self.assertEqual(orig_cbrhlpg_bytes, (ov / "cbrhlpg.spl").read_bytes())
            self.assertEqual(orig_cbrhlp2_bytes, (ov / "cbrhlp2.spl").read_bytes())
            # Private clone CBRPG000 (from casting-only CBRHLP2) strips casting self-op321 while keeping op19.
            spl1_out = (ov / "cbrpg000.spl").read_bytes()
            _, sna1, sfo1, seq_first1, seq_cnt1 = struct.unpack_from("<IHIHH", spl1_out, 0x64)
            self.assertEqual(0, sna1)
            cast1_ops = [
                (struct.unpack_from("<H", spl1_out, sfo1 + (seq_first1 + j) * 0x30)[0],
                 spl1_out[sfo1 + (seq_first1 + j) * 0x30 + 0x14 : sfo1 + (seq_first1 + j) * 0x30 + 0x1C].split(b"\x00", 1)[0].decode("ascii").upper())
                for j in range(seq_cnt1)
            ]
            self.assertIn((19, ""), cast1_ops)
            self.assertNotIn((321, "CBRHLP2"), cast1_ops)
            # Private clone CBRPG001 (from CBRHLPG) strips op321 from BOTH slices and redirects op333 -> CBRPG000.
            spl_out = (ov / "cbrpg001.spl").read_bytes()
            sao, sna, sfo, seq_first, seq_cnt = struct.unpack_from("<IHIHH", spl_out, 0x64)
            cast_ops = []
            for j in range(seq_cnt):
                eo = sfo + (seq_first + j) * 0x30
                sop = struct.unpack_from("<H", spl_out, eo)[0]
                srs = spl_out[eo + 0x14 : eo + 0x1C].split(b"\x00", 1)[0].decode("ascii").upper()
                cast_ops.append((sop, srs))
            self.assertNotIn((321, "CBRHLPG"), cast_ops)
            self.assertNotIn((321, "CBRPG001"), cast_ops)
            spl_ops = []
            for i in range(sna):
                sc, sf = struct.unpack_from("<HH", spl_out, sao + i * 0x28 + 0x1E)
                for j in range(sc):
                    eo = sfo + (sf + j) * 0x30
                    sop = struct.unpack_from("<H", spl_out, eo)[0]
                    srs = spl_out[eo + 0x14 : eo + 0x1C].split(b"\x00", 1)[0].decode("ascii").upper()
                    spl_ops.append((sop, srs))
            self.assertIn((19, ""), spl_ops)
            self.assertIn((333, "CBRPG000"), spl_ops)
            self.assertNotIn((333, "CBRHLP2"), spl_ops)
            self.assertNotIn((321, "CBRHLPG"), spl_ops)
            self.assertNotIn((321, "CBRPG001"), spl_ops)

            dec_dir = root / "dec"
            dec_dir.mkdir()
            subprocess.run(
                [str(REF_WEIDU), "--no-auto-tp2", "--noautoupdate", "--no-exit-pause", "--game", str(game.root),
                 "--use-lang", "en_us", str(ov / "ar6200.bcs"), "--out", str(dec_dir)],
                cwd=game.root, capture_output=True, text=True, timeout=60, check=True,
            )
            ar_txt = (dec_dir / "ar6200.baf").read_text(encoding="utf-8")
            self.assertIn('StartCutScene("ENDCRED")', ar_txt)
            self.assertEqual(1, ar_txt.count('SetGlobal("CEBG_TOB_COMPLETE","GLOBAL",1)'))
            # 1 read-only Continue() block survives + 1 new cbr-tob-cert-flag.baf + 1 mixed block = 3 reads!
            self.assertEqual(3, ar_txt.count('Global("CEBG_TOB_COMPLETE","GLOBAL",0)'))
            # 1 read-only Continue() + 1 cbr-tob-cert-flag.baf + 2 consecutive setter-only RESPONSE blocks = 4!
            self.assertEqual(4, ar_txt.count("Continue()"))

    def test_deferred_marshal_import_verifies_player1_after_unmarshal(self):
        env = _make_runtime()
        chm, lua = env["chm"], env["lua"]
        _, imp = env["marshal"]["CEBG_RunProfile"]
        env["sprites_by_id"].clear()
        env["characters_order"].clear()
        env["portraits"].clear()
        chm._state["profile"] = None
        chm._state["marshalledProfile"] = None

        real_p1 = _SpriteObj(42, "RealP1")
        companion = _SpriteObj(99, "Imoen")
        # Simulate CGameSprite::Unmarshal firing while Player1 is still unresolved (nil).
        imp(companion, lua.table_from({"v": 2, "runId": "comp-fake", "tier": 3, "world": 2, "ironman": 0, "deaths": 9, "r_Enabled": 0}))
        self.assertIsNone(chm._state["profile"])
        self.assertIsNone(chm._state["marshalledProfile"])

        # Once m_characters:get(0) resolves to real_p1, companion candidate is discarded.
        env["sprites_by_id"][42] = real_p1
        env["characters_order"].append(42)
        env["portraits"][0] = real_p1
        chm._resolveMarshalledCandidates()
        self.assertIsNone(chm._state["profile"])
        self.assertIsNone(chm._state["marshalledProfile"])

        # Now simulate both companion and real Player1 firing before m_characters:get(0) resolves.
        env["characters_order"].clear()
        env["portraits"].clear()
        imp(companion, lua.table_from({"v": 2, "runId": "comp-fake-2", "tier": 3, "world": 2, "ironman": 0, "deaths": 8, "r_Enabled": 0}))
        imp(real_p1, lua.table_from({"v": 2, "runId": "real-run-42", "tier": 2, "world": 2, "ironman": 1, "deaths": 1, "r_Enabled": 1, "r_LethalDragonMelee": 0}))
        self.assertIsNone(chm._state["profile"])
        # Resolve on first tick: ONLY real_p1's profile is promoted.
        env["characters_order"].append(42)
        env["portraits"][0] = real_p1
        env["world_tick"][0] = 250
        chm._syncSaveGlobals(True)
        self.assertIsNotNone(chm._state["profile"])
        self.assertEqual("real-run-42", chm._state["profile"]["runId"])
        self.assertEqual(2, chm._state["profile"]["tier"])
        self.assertEqual(1, chm._state["profile"]["deaths"])

    def test_rereview2_ironman_journal_quarantine_tokens_and_gam_formats(self):
        env = _make_runtime()
        irn, chm, lua, g = env["irn"], env["chm"], env["lua"], env["g"]
        # 1. Valid GAMEV2.0, GAMEV2.1 (ToB), GAMEV1.1 (BG:EE) pass; 8-byte stub / bad var bounds / bad SAV fail.
        for sig in (b"GAMEV2.0", b"GAMEV2.1", b"GAMEV1.1"):
            self.assertTrue(irn._validateGamBytes(_make_valid_gam(1, sig=sig, n_vars=1)))
        self.assertFalse(irn._validateGamBytes(b"GAMEV2.0"))
        bad_var = bytearray(0xb4)
        bad_var[0:8] = b"GAMEV2.0"
        struct.pack_into("<II", bad_var, 0x38, 0xb4, 5)
        self.assertFalse(irn._validateGamBytes(bytes(bad_var)))
        self.assertTrue(irn._validateSavBytes(_make_sav(b"valid")))
        self.assertFalse(irn._validateSavBytes(b"SAV V1.0\x00"))
        self.assertFalse(irn._validateSavBytes(b"X"))
        # Truncated entry declaring 32,000 compressed bytes with only 1 byte must be rejected!
        trunc_sav = b"SAV V1.0" + struct.pack("<I", 11) + b"BALDUR.ARE\x00" + struct.pack("<II", 32000, 32000) + b"\x78"
        self.assertFalse(irn._validateSavBytes(trunc_sav))

        # 2. Combat entry on checkpoint poll tick preserves committed seq (async polling, no sync override).
        p = lua.table_from({"runId": "run-cbt", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
        irn.SyncOnLoad(p)
        irn["_requestSaveOverride"] = None
        orig_copy = irn["_copyDirOverride"]
        sig_val = ["sig-0"]
        g["_py_sig"] = lambda _d: sig_val[0]
        g["_py_dir_ok"] = lambda _d: True
        g["_py_copy_ok"] = lambda _s, _d: True
        orig_dir_ex = irn["_dirExistsOverride"]
        lua.execute("""
        _cbrirnOrigQuickSave = nil
        CBRIRN._saveSignatureOverride = function(d) return _py_sig(d) end
        CBRIRN._dirExistsOverride = function(d) return _py_dir_ok(d) end
        CBRIRN._copyDirOverride = function(s, d) return _py_copy_ok(s, d) end
        worldScreen = { OnQuickSaveButtonClick = function() return true end }
        """)
        self.assertTrue(irn.RequestCheckpoint(p, "interval", 1, "BG2600"))
        self.assertIsNotNone(irn["_state"]["pendingCheckpoint"])
        sig_val[0] = "sig-1"
        env["world_tick"][0] = 500
        irn.OnTick(p, True, False, 1, "BG2600")
        j_after, st_after = irn.LoadJournal("run-cbt")
        self.assertEqual("ok", st_after)
        self.assertEqual(1, j_after["activeSnapshotSeq"])
        self.assertEqual(1, j_after["dirtyCombat"])
        irn["_copyDirOverride"] = orig_copy
        irn["_dirExistsOverride"] = orig_dir_ex
        irn["_saveSignatureOverride"] = None

        # 3. Failed combat dirty write retries once storage recovers while still in combat.
        irn.ResetSession()
        p_d = lua.table_from({"runId": "run-dretry", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
        irn.SyncOnLoad(p_d)
        orig_w = irn["_writeOverride"]
        fail_w = [True]
        g["_py_dw"] = lambda path, data: False if fail_w[0] else orig_w(path, data)
        lua.execute("CBRIRN._writeOverride = function(p, d) return _py_dw(p, d) end")
        env["world_tick"][0] = 600
        irn.OnTick(p_d, True, False, 1, "BG2600")
        self.assertEqual(0, irn.LoadJournal("run-dretry")[0]["dirtyCombat"])
        fail_w[0] = False
        env["clock"][0] += 46
        env["world_tick"][0] = 700
        irn.OnTick(p_d, True, False, 1, "BG2600")
        self.assertEqual(1, irn.LoadJournal("run-dretry")[0]["dirtyCombat"])
        irn["_writeOverride"] = orig_w

        # 4. Temporary journal read failure quarantines instead of clobbering 1/4/3 to 0/0/0,
        #    unlocks manual saves, denies Unbroken/manual export while quarantined, and recovers via OnTick.
        irn.ResetSession()
        p_q = lua.table_from({"runId": "run-q", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
        j_q0 = irn.SyncOnLoad(p_q)
        self.assertEqual(0, j_q0["activeSnapshotSeq"])
        orig_q_copy = irn["_copyDirOverride"]
        orig_q_dir = irn["_dirExistsOverride"]
        orig_q_sig = irn["_saveSignatureOverride"]
        q_sig = ["q-0"]
        g["_py_qsig"] = lambda _d: q_sig[0]
        g["_py_qdir"] = lambda _d: True
        g["_py_qcopy"] = lambda _s, _d: True
        lua.execute("""
        CBRIRN._saveSignatureOverride = function(d) return _py_qsig(d) end
        CBRIRN._dirExistsOverride = function(d) return _py_qdir(d) end
        CBRIRN._copyDirOverride = function(s, d) return _py_qcopy(s, d) end
        """)
        self.assertTrue(irn.RequestCheckpoint(p_q, "interval", 1, "BG2600"))
        q_sig[0] = "q-1"
        env["world_tick"][0] += 10
        irn.OnTick(p_q, False, False, 1, "BG2600")
        irn["_copyDirOverride"] = orig_q_copy
        irn["_dirExistsOverride"] = orig_q_dir
        irn["_saveSignatureOverride"] = orig_q_sig
        irn.UpdateCounters(p_q, lua.table_from({"deaths": 4, "emergencyReloads": 3}))
        j_q = irn.LoadJournal("run-q")[0]
        self.assertEqual(1, j_q["activeSnapshotSeq"])
        j_path = irn.GetJournalPath("run-q")
        orig_r = irn["_readOverride"]
        g["_py_qr"] = lambda path: None if str(path) == j_path else orig_r(path)
        g["_py_qexists"] = lambda path: True if str(path) == j_path else (orig_r(path) is not None)
        lua.execute("""
        CBRIRN._readOverride = function(p) return _py_qr(p) end
        CBRIRN._fileExistsOverride = function(p) return _py_qexists(p) end
        """)
        irn.ResetSession()
        chm._state["profile"] = lua.table_from({"runId": "run-q", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1, "rules": chm["OPTION_DEFAULTS"]})
        self.assertIsNone(irn.SyncOnLoad(chm._state["profile"]))
        self.assertTrue(irn["_state"]["journalQuarantined"])
        self.assertFalse(irn.IsIronmanLocked())
        self.assertFalse(irn.IsJournalVerified(chm._state["profile"]))
        self.assertFalse(env["crt"].BuildCertificateData("BG1", chm._state["profile"])["unbroken"])
        cert_q, cert_err = env["crt"].EmitCampaign("BG1", chm._state["profile"], False)
        self.assertIsNone(cert_q)
        self.assertEqual("journal_unavailable", cert_err)
        # Restore read access and advance 75 ticks + 6s -> OnTick recovers 1/4/3 via SyncOnLoad fallthrough.
        irn["_readOverride"] = orig_r
        irn["_fileExistsOverride"] = None
        env["clock"][0] += 6
        env["world_tick"][0] += 80
        irn.OnTick(chm._state["profile"], False, False, 1, "BG2600")
        self.assertFalse(irn["_state"]["journalQuarantined"])
        self.assertTrue(irn.IsJournalVerified(chm._state["profile"]))
        self.assertEqual(1, chm._state["profile"]["activeSnapshotSeq"])
        self.assertEqual(4, chm._state["profile"]["deaths"])
        self.assertEqual(3, chm._state["profile"]["emergencyReloads"])
        recovered, rec_st = irn.LoadJournal("run-q")
        self.assertEqual("ok", rec_st)
        self.assertEqual(1, recovered["activeSnapshotSeq"])
        self.assertEqual(4, recovered["deaths"])
        self.assertEqual(3, recovered["emergencyReloads"])

        # 4b. Cold-process faulty _fileExistsOverride=false while existing journal is readable refuses overwrite.
        irn.ResetSession()
        g["_py_false_exists"] = lambda _p: False
        lua.execute("CBRIRN._fileExistsOverride = function(p) return _py_false_exists(p) end")
        p_cold = lua.table_from({"runId": "run-q", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
        j_cold = irn.SyncOnLoad(p_cold)
        self.assertIsNotNone(j_cold)
        self.assertEqual(1, j_cold["activeSnapshotSeq"])
        self.assertEqual(4, j_cold["deaths"])
        self.assertEqual(3, j_cold["emergencyReloads"])
        irn["_fileExistsOverride"] = None

        # 5. Token mismatch (#9): aborted Snapshot B (seq 2, tok B) loaded after C (seq 2, tok C) counts reload.
        irn.ResetSession()
        p_tok = lua.table_from({"runId": "run-tok", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
        j_tok = irn.SyncOnLoad(p_tok)
        j_tok["activeSnapshotSeq"] = 2
        j_tok["lastIssuedNonce"] = 99
        j_tok["committedToken"] = "<CEBGTOK:run-tok#2#99>"
        self.assertTrue(irn.SaveJournal(j_tok))
        irn.ResetSession()
        p_b = lua.table_from({"runId": "run-tok", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 2, "committedCheckpointToken": "<CEBGTOK:run-tok#2#1>"})
        j_after_b = irn.SyncOnLoad(p_b)
        self.assertEqual(1, j_after_b["emergencyReloads"])
        self.assertIsNone(p_b["stagedCheckpointToken"])

        # 6. Denied write to ONLY <runId>.json (while .write_probe succeeds) unlocks manual saves.
        irn.ResetSession()
        chm._state["profile"] = lua.table_from({"runId": "run-ro", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
        self.assertIsNotNone(irn.SyncOnLoad(chm._state["profile"]))
        ro_jpath = irn.GetJournalPath("run-ro")
        g["_py_ro_write"] = lambda p, c: False if str(p) == ro_jpath else orig_w(p, c)
        lua.execute("CBRIRN._writeOverride = function(p, c) return _py_ro_write(p, c) end")
        self.assertFalse(irn.VerifyStorageWritable(chm._state["profile"]))
        self.assertFalse(irn.IsIronmanLocked())
        irn["_writeOverride"] = orig_w

        # 7. Native quicksave returning false with EEex fallback available creates NO pending checkpoint.
        irn.ResetSession()
        p_qs = lua.table_from({"runId": "run-qsf", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
        irn.SyncOnLoad(p_qs)
        irn["_requestSaveOverride"] = None
        eeex_fallback_hits = [0]
        g["_py_eeex_qs_hit"] = lambda _s, _p: (eeex_fallback_hits.__setitem__(0, eeex_fallback_hits[0] + 1), True)[-1]
        lua.execute("""
        _cbrirnOrigQuickSave = nil
        function EEex_Action_ExecuteResponseStringOnAIBaseInstantly(s, p) return _py_eeex_qs_hit(s, p) end
        worldScreen = { OnQuickSaveButtonClick = function() return false end }
        """)
        self.assertFalse(irn.RequestCheckpoint(p_qs, "interval", 1, "BG2600"))
        self.assertEqual(0, eeex_fallback_hits[0])
        self.assertIsNone(irn["_state"]["pendingCheckpoint"])
        self.assertIsNone(p_qs["stagedCheckpointToken"])

    def test_rereview2_cir_disarm_venture_false_revision_strict_p1_and_sod_latch(self):
        env = _make_runtime()
        run, chm, crt, lua, g = env["run"], env["chm"], env["crt"], env["lua"], env["g"]
        # #2: Difficulty fallback Classic disarms already-committed flpr_state=2.
        env["globals"]["flpr_state"] = 2
        env["globals"]["flpr_seed"] = 12345
        lua.execute("FLPR = { SourceGate = { reset = function() end } }")
        self.assertTrue(run.IsCirAlreadyCapturedForNewGame())
        run.DisarmCirForRun()
        self.assertEqual(0, env["globals"]["flpr_state"])
        self.assertEqual(0, env["globals"]["flpr_seed"])

        # #3: Fallback Venture returning false returns false and does not leak Silver.
        lua.execute("function Infinity_IsMenuOnStack(n) return n == 'CHARGEN_DIFFICULTY' end")
        run["_state"]["spVentureFn"] = lua.eval("function() return false end")
        self.assertFalse(run._launchFromDifficultyScreen())

        # #5: flpr_state=1 (incomplete) immediately downgrades Gold Uncharted to Custom;
        #     committed revision mismatch against next.lua also downgrades.
        rev_a = "a" * 64
        rev_b = "b" * 64
        chm.ApplyPendingRunSelection(lua.table_from({
            "tier": 1, "requestedTier": 1, "world": 1, "requestedWorld": 1,
            "ironman": 0, "ddEligible": 0, "capturedRevision": rev_a, "rules": chm["OPTION_DEFAULTS"],
        }))
        env["globals"]["flpr_state"] = 1
        chm._syncSaveGlobals(True)
        self.assertEqual(3, chm._state["profile"]["tier"])
        self.assertTrue(chm._state["profile"]["_sessionCirVerified"])

        env["globals"]["flpr_state"] = 0
        chm.ApplyPendingRunSelection(lua.table_from({
            "tier": 1, "requestedTier": 1, "world": 1, "requestedWorld": 1,
            "ironman": 0, "ddEligible": 0, "capturedRevision": rev_a, "rules": chm["OPTION_DEFAULTS"],
        }))
        # Manual export during state-0 grace returns cir_verification_pending; BuildCertificateData forces tier=3.
        self.assertEqual(3, crt.BuildCertificateData("BG1", chm._state["profile"])["tier"])
        c_grace, c_err = crt.EmitCampaign("BG1", chm._state["profile"], False)
        self.assertIsNone(c_grace)
        self.assertEqual("cir_verification_pending", c_err)
        # 180 sync calls at frozen world_tick must NOT downgrade out of grace.
        env["world_tick"][0] = 100
        for _ in range(180):
            chm._syncSaveGlobals(True)
        self.assertFalse(chm._state["profile"]["cirVerified"])
        self.assertEqual(1, chm._state["profile"]["tier"])
        # Now set flpr_state=2 AFTER ApplyPendingRunSelection with mismatched revision B -> downgrades strictly on mismatch.
        env["globals"]["flpr_state"] = 2
        g["FLPR"] = lua.table_from({"Host": lua.table_from({"core": lua.table_from({"manifest": lua.table_from({"revision": rev_b})})})})
        chm._syncSaveGlobals(True)
        self.assertEqual(3, chm._state["profile"]["tier"])
        self.assertTrue(chm._state["profile"]["_sessionCirVerified"])
        g["FLPR"] = None

        # flpr_state=2 with missing FLPR and revision globals downgrades (no next.lua fallback).
        env["globals"]["flpr_state"] = 0
        chm.ApplyPendingRunSelection(lua.table_from({
            "tier": 1, "requestedTier": 1, "world": 1, "requestedWorld": 1,
            "ironman": 0, "ddEligible": 0, "capturedRevision": rev_a, "rules": chm["OPTION_DEFAULTS"],
        }))
        env["globals"]["flpr_state"] = 2
        env["globals"].pop("flpr_revision", None)
        chm._syncSaveGlobals(True)
        self.assertEqual(3, chm._state["profile"]["tier"])
        self.assertTrue(chm._state["profile"]["_sessionCirVerified"])

        # #11: OnGameDestroyed flushes pending quit checkpoint using prevProfile before clearing state.
        flushed = []
        orig_reset = env["irn"]["ResetSession"]
        g["_py_reset_capture"] = lambda prof=None: flushed.append(prof["runId"] if prof is not None else None)
        lua.execute("CBRIRN.ResetSession = function(p) return _py_reset_capture(p) end")
        chm._state["profile"] = lua.table_from({"runId": "run-quit-flush", "ironman": 1})
        chm.OnGameDestroyed()
        self.assertEqual(["run-quit-flush"], flushed)
        env["irn"]["ResetSession"] = orig_reset

        # #14: Deferred Player1 (m_characters:get(0) unresolved) + marshalCandidates blocks premature Gold certificate emission.
        env["characters_order"].clear()
        chm._state["profile"] = lua.table_from({
            "v": 2, "runId": "run-defer", "tier": 1, "world": 2, "requestedWorld": 2, "cirVerified": True,
            "ironman": 0, "ddEligible": 0, "skippedCampaigns": lua.table_from({}), "earnedCampaigns": lua.table_from({}), "emittedCampaigns": lua.table_from({}),
            "rules": chm["OPTION_DEFAULTS"],
        })
        chm._state["marshalCandidates"] = lua.table_from([lua.table_from({"spriteId": 77, "data": lua.table_from({"runId": "comp"})})])
        env["globals"]["CBM_EWP_TOB"] = 1
        env["globals"]["CEBG_TOB_COMPLETE"] = 1
        chm.OnTick()
        self.assertIsNone(chm._state["profile"]["emittedCampaigns"]["TOB"])
        chm._state["marshalCandidates"] = lua.table_from([])

        # Late menu guards (R21): replacing any live guarded function causes AreAllMenuGuardsInstalled to return false until re-installed.
        env["lua"].execute("""
        _r2_savedScreens = {
            optionsScreen = optionsScreen, worldScreen = worldScreen, storeScreen = storeScreen,
            saveScreen = saveScreen, loadScreen = loadScreen, startEngine = startEngine,
            Infinity_PushMenu = Infinity_PushMenu,
        }
        optionsScreen = { SaveGame = function() end, LoadGame = function() end, QuitGame = function() end }
        worldScreen = { OnQuickSaveButtonClick = function() return true end, OnRestButtonClick = function() end }
        storeScreen = { OnRentRoomButtonClick = function() end }
        saveScreen = { SaveGame = function() end }
        loadScreen = { LoadGame = function() end }
        startEngine = { OnContinueGame = function() end }
        Infinity_PushMenu = function(n) return n end
        """)
        env["irn"].InstallMenuGuards()
        self.assertTrue(env["irn"].AreAllMenuGuardsInstalled())
        env["lua"].execute("Infinity_PushMenu = function(n) return n end")
        self.assertFalse(env["irn"].AreAllMenuGuardsInstalled())
        env["irn"].InstallMenuGuards()
        self.assertTrue(env["irn"].AreAllMenuGuardsInstalled())
        env["lua"].execute("""
        optionsScreen = _r2_savedScreens.optionsScreen
        worldScreen = _r2_savedScreens.worldScreen
        storeScreen = _r2_savedScreens.storeScreen
        saveScreen = _r2_savedScreens.saveScreen
        loadScreen = _r2_savedScreens.loadScreen
        startEngine = _r2_savedScreens.startEngine
        Infinity_PushMenu = _r2_savedScreens.Infinity_PushMenu
        _r2_savedScreens = nil
        """)

        # #14: Strict Player1 ignores portrait-0 companion when m_characters:get(0) == -1.
        env["characters_order"].clear()
        comp = _SpriteObj(77, "Imoen")
        env["sprites_by_id"][77] = comp
        env["portraits"][0] = comp
        self.assertIsNone(chm._getStrictPlayer1())
        env["characters_order"][:] = [env["p0"].m_id]

        # New P2: SoD earned at Ch.13 remains latched and emits after transitioning to SoA (CBM_EWP_SOA=1).
        orig_w = env["irn"]["_writeOverride"]
        fail_cert = [True]
        g["_py_cw"] = lambda p, d: False if (fail_cert[0] and str(p).endswith(".html")) else orig_w(p, d)
        env["irn"]["_writeOverride"] = lua.eval("function(p, d) return _py_cw(p, d) end")
        p_sod = lua.table_from({
            "v": 2, "runId": "run-sod-latch", "tier": 1, "world": 2, "requestedWorld": 2, "cirVerified": True,
            "ironman": 0, "ddEligible": 0, "sawSodArea": True,
            "skippedCampaigns": lua.table_from({}), "earnedCampaigns": lua.table_from({}), "emittedCampaigns": lua.table_from({}),
            "rules": chm["OPTION_DEFAULTS"],
        })
        env["globals"]["CHAPTER"] = 13
        env["globals"]["CBM_EWP_SOA"] = 0
        env["globals"]["CBM_EWP_TOB"] = 0
        crt.CheckMilestones(p_sod)
        self.assertTrue(p_sod["earnedCampaigns"]["SOD"])
        self.assertIsNone(p_sod["emittedCampaigns"]["SOD"])
        # Move into SoA and restore writes past backoff -> SoD certificate emits cleanly.
        env["globals"]["CBM_EWP_SOA"] = 1
        fail_cert[0] = False
        env["clock"][0] += 100
        env["world_tick"][0] = 50000
        crt.CheckMilestones(p_sod)
        self.assertTrue(p_sod["emittedCampaigns"]["SOD"])
        env["irn"]["_writeOverride"] = orig_w

    def test_rereview2_non_destructive_journal_fail_and_chapter1_retry(self):
        with tempfile.TemporaryDirectory(prefix="cbr-irn-nd-") as raw:
            root = Path(raw)
            lua = LuaRuntime(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
            g = lua.globals()
            lua.execute((LUA_DIR / "CBRIRN.lua").read_text(encoding="utf-8"))
            irn = g["CBRIRN"]
            irn["_profileRootOverride"] = str(root)
            now = [1000]
            g["_py_nd_clk"] = lambda: now[0]
            lua.execute("CBRIRN._clockOverride = function() return _py_nd_clk() end")
            qs = root / "save" / "000000001--Quick-Save"
            qs.mkdir(parents=True)
            gam_ok = bytearray(_make_valid_gam(1, n_vars=1))
            (qs / "BALDUR.GAM").write_bytes(bytes(gam_ok))
            (qs / "BALDUR.SAV").write_bytes(_make_sav(b"base"))
            broot = root / "Ironman" / "Backups" / "run-nd"
            for name, tag in (("interval-prev", b"prev"), ("interval-cur", b"cur")):
                d = broot / name
                d.mkdir(parents=True, exist_ok=True)
                (d / "BALDUR.GAM").write_bytes(bytes(gam_ok))
                (d / "BALDUR.SAV").write_bytes(_make_sav(tag))
            p_nd = lua.table_from({"runId": "run-nd", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            fail_final_commit = [False]
            promo_attempts = [0]
            target_promo = [1]
            def _w(path, content):
                p = Path(str(path))
                if fail_final_commit[0] and p.name == "run-nd.json":
                    # Inject failure ONLY on the final commit (after backup promotion ran), not on nonce reservation (R29).
                    if promo_attempts[0] >= target_promo[0]:
                        return False
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(content.encode("utf-8") if isinstance(content, str) else bytes(content))
                return True
            def _nd_save(prof, reason, ch, ar, seq, tok):
                (qs / "BALDUR.GAM").write_bytes(_make_valid_gam(int(seq), str(tok).encode("ascii"), n_vars=1))
                (qs / "BALDUR.SAV").write_bytes(_make_sav(f"seq={seq}".encode("ascii")))
                return str(qs)
            import shutil as _sh_nd
            def _nd_cp(src_s, dst_s):
                s_p, d_p = Path(str(src_s)), Path(str(dst_s))
                if d_p.name == "interval-cur" and str(broot) in str(d_p):
                    promo_attempts[0] += 1
                if not s_p.is_dir():
                    return False
                _sh_nd.copytree(s_p, d_p, dirs_exist_ok=True)
                return True
            g["_py_nd_exists"] = lambda path: Path(str(path)).is_file()
            g["_py_ndw"] = _w
            g["_py_ndr"] = lambda path: Path(str(path)).read_text(encoding="utf-8") if Path(str(path)).is_file() else None
            g["_py_nd_qs"] = lambda _q: True
            g["_py_nd_save"] = _nd_save
            g["_py_nd_cp"] = _nd_cp
            lua.execute("""
            CBRIRN._fileExistsOverride = function(p) return _py_nd_exists(p) end
            CBRIRN._writeOverride = function(p, c) return _py_ndw(p, c) end
            CBRIRN._requestSaveOverride = function(...) return _py_nd_save(...) end
            CBRIRN._copyDirOverride = function(s, d) return _py_nd_cp(s, d) end
            """)
            irn.SyncOnLoad(p_nd)
            fail_final_commit[0] = True
            # Fail journal commit ONLY after backup promotion was attempted -> BOTH interval-prev and interval-cur survive!
            self.assertFalse(irn.RequestCheckpoint(p_nd, "interval", 1, "BG2600"))
            self.assertGreaterEqual(promo_attempts[0], 1)
            self.assertEqual(_make_sav(b"prev"), (broot / "interval-prev" / "BALDUR.SAV").read_bytes())
            self.assertEqual(_make_sav(b"cur"), (broot / "interval-cur" / "BALDUR.SAV").read_bytes())
            prev_attempts = promo_attempts[0]
            target_promo[0] = prev_attempts + 1
            now[0] += 31
            self.assertFalse(irn.RequestCheckpoint(p_nd, "interval", 1, "BG2600"))
            self.assertGreater(promo_attempts[0], prev_attempts)
            self.assertEqual(_make_sav(b"prev"), (broot / "interval-prev" / "BALDUR.SAV").read_bytes())
            self.assertEqual(_make_sav(b"cur"), (broot / "interval-cur" / "BALDUR.SAV").read_bytes())
            # Chapter 1 retry: restore journal writes -> OnTick in same area retries Ch.1 automatically!
            fail_final_commit[0] = False
            now[0] += 31
            irn.OnTick(p_nd, False, False, 1, "BG2600")
            self.assertEqual(1, irn.LoadJournal("run-nd")[0]["lastChapter"])
            self.assertTrue((broot / "chapter-01" / "BALDUR.SAV").is_file())

    def test_rereview3_half_written_save_nonce_rollback_and_chapter_heal(self):
        try:
            from lupa.luajit21 import LuaRuntime as RunLua
            using_jit = True
        except ImportError as exc:
            self.skipTest(f"lupa.luajit21 unavailable: {exc}")
        with tempfile.TemporaryDirectory(prefix="cbr-irn-r3-") as raw:
            root = Path(raw)
            lua = RunLua(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
            g = lua.globals()
            lua.execute((LUA_DIR / "CBRIRN.lua").read_text(encoding="utf-8"))
            irn = g["CBRIRN"]
            irn["_profileRootOverride"] = str(root)
            now = [2000]
            tick = [100]
            g["_py_r3_clk"] = lambda: now[0]
            g["_py_r3_tick"] = lambda: tick[0]
            lua.execute("""
            CBRIRN._clockOverride = function() return _py_r3_clk() end
            CBRCHM = { _getWorldTick = function() return _py_r3_tick() end }
            worldScreen = { OnQuickSaveButtonClick = function() return true end }
            _cbrirnOrigQuickSave = nil
            """)
            if not using_jit:
                g["_py_r3_exists"] = lambda p: Path(str(p)).is_file()
                def _r3_fbw(path, content):
                    pp = Path(str(path))
                    pp.parent.mkdir(parents=True, exist_ok=True)
                    pp.write_bytes(content.encode("utf-8") if isinstance(content, str) else bytes(content))
                    return True
                g["_py_r3_fbw"] = _r3_fbw
                lua.execute("""
                CBRIRN._fileExistsOverride = function(p) return _py_r3_exists(p) end
                CBRIRN._writeOverride = function(p, c) return _py_r3_fbw(p, c) end
                """)
            def _make_gam(wt: int, token: str = "") -> bytes:
                return _make_valid_gam(wt, token.encode("ascii") if token else b"", n_vars=1)

            qs = root / "save" / "000000001--Quick-Save"
            qs.mkdir(parents=True)
            (qs / "BALDUR.GAM").write_bytes(_make_gam(10))
            (qs / "BALDUR.SAV").write_bytes(_make_sav(b"init"))
            broot = root / "Ironman" / "Backups" / "run-r3"
            for name, tag in (("interval-prev", b"prev"), ("interval-cur", b"cur"), ("chapter-01", b"ch1")):
                d = broot / name
                d.mkdir(parents=True, exist_ok=True)
                (d / "BALDUR.GAM").write_bytes(_make_gam(5))
                (d / "BALDUR.SAV").write_bytes(_make_sav(tag))

            p = lua.table_from({"runId": "run-r3", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            j0 = irn.SyncOnLoad(p)
            self.assertEqual(0, j0["lastIssuedNonce"])

            # 1. Persistent lastIssuedNonce + delimited <CEBGTOK:...> token across restart after aborted checkpoint.
            self.assertTrue(irn.RequestCheckpoint(p, "interval", 1, "BG2600"))
            tok1 = str(p["stagedCheckpointToken"])
            self.assertEqual("<CEBGTOK:run-r3#2#1>", tok1)
            self.assertEqual(1, irn.LoadJournal("run-r3")[0]["lastIssuedNonce"])
            irn.ResetSession()
            p2 = lua.table_from({"runId": "run-r3", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            self.assertTrue(irn.RequestCheckpoint(p2, "interval", 2, "BG2600"))
            tok2 = str(p2["stagedCheckpointToken"])
            self.assertEqual("<CEBGTOK:run-r3#2#2>", tok2)
            self.assertNotIn(tok1, tok2)
            self.assertEqual(2, irn.LoadJournal("run-r3")[0]["lastIssuedNonce"])

            # 2. Half-written save (new GAM with exact token, unchanged SAV) must stay pending until SAV updates!
            (qs / "BALDUR.GAM").write_bytes(_make_gam(50, tok2))
            tick[0] += 10
            irn._pollPendingCheckpoint(p2, False)
            self.assertIsNotNone(irn["_state"]["pendingCheckpoint"])
            self.assertEqual(1, irn.LoadJournal("run-r3")[0]["activeSnapshotSeq"])

            # 3. Complete SAV update, but FAIL SaveJournal(jNew) -> real rollback restores prev, cur, AND chapter-01!
            (qs / "BALDUR.SAV").write_bytes(_make_sav(b"new-tok2"))
            fail_j = [True]
            def _rw(path, content):
                pp = Path(str(path))
                if fail_j[0] and pp.name == "run-r3.json":
                    return False
                pp.parent.mkdir(parents=True, exist_ok=True)
                pp.write_bytes(content.encode("utf-8") if isinstance(content, str) else bytes(content))
                return True
            g["_py_r3_w"] = _rw
            lua.execute("CBRIRN._writeOverride = function(p, c) return _py_r3_w(p, c) end")
            tick[0] += 10
            irn._pollPendingCheckpoint(p2, False)
            self.assertEqual(_make_sav(b"prev"), (broot / "interval-prev" / "BALDUR.SAV").read_bytes())
            self.assertEqual(_make_sav(b"cur"), (broot / "interval-cur" / "BALDUR.SAV").read_bytes())
            self.assertEqual(_make_sav(b"ch1"), (broot / "chapter-01" / "BALDUR.SAV").read_bytes())
            self.assertFalse((broot / "chapter-02").exists())

            # 4. Delimiter sanity: token #8#1> must NOT substring-match #8#10>.
            self.assertNotIn("<CEBGTOK:run-r3#8#1>", "<CEBGTOK:run-r3#8#10>")

            # 5. Self-heal missing chapter-01 dir on next OnTick even when ch == committedCh.
            fail_j[0] = False
            irn["_writeOverride"] = None
            if not using_jit:
                lua.execute("CBRIRN._writeOverride = function(p, c) return _py_r3_fbw(p, c) end")
            j_heal = irn.LoadJournal("run-r3")[0]
            j_heal["lastChapter"] = 1
            self.assertTrue(irn.SaveJournal(j_heal))
            shutil.rmtree(broot / "chapter-01")
            self.assertFalse((broot / "chapter-01").exists())
            irn.ResetSession()
            p3 = lua.table_from({"runId": "run-r3", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn.SyncOnLoad(p3)
            g["_py_r3_save"] = lambda _p, _r, _c, _a, _s, _t: ((qs / "BALDUR.GAM").write_bytes(_make_gam(60, str(_t))), str(qs))[-1]
            lua.execute("CBRIRN._requestSaveOverride = function(p, r, c, a, s, t) return _py_r3_save(p, r, c, a, s, t) end")
            now[0] += 35
            tick[0] += 100
            irn.OnTick(p3, False, False, 1, "BG2600")
            self.assertTrue((broot / "chapter-01" / "BALDUR.SAV").is_file())

    def test_rereview4_p1_p2_integrity_regressions(self):
        env = _make_runtime()
        irn, run, chm, crt, lua, g = env["irn"], env["run"], env["chm"], env["crt"], env["lua"], env["g"]

        # P1: Malformed JSON ("deaths":,) MUST return nil / read_error and enter quarantine (never overwritten).
        self.assertIsNone(irn.DecodeJson('{"runId":"r1","deaths":,"ironman":1}'))
        self.assertIsNone(irn.DecodeJson('{"runId":"r1","deaths":1}trailing'))
        self.assertIsNone(irn.DecodeJson('{"runId":"r1","deaths":01}'))
        p_m = lua.table_from({"runId": "run-mal", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": chm["OPTION_DEFAULTS"]})
        jp_m = irn.GetJournalPath("run-mal")
        env["files"][jp_m] = '{"activeSnapshotSeq":0,"consoleInterventions":0,"deaths":,"emergencyReloads":0,"ironman":1,"runId":"run-mal"}'
        irn.ResetSession()
        self.assertIsNone(irn.SyncOnLoad(p_m))
        self.assertTrue(irn["_state"]["journalQuarantined"])
        self.assertFalse(irn.VerifyStorageWritable(p_m))
        self.assertIn('"deaths":,', env["files"][jp_m])

        # P2: Quarantine death + console intervention preserved after journal recovers (Unbroken=false).
        irn.ResetSession()
        p_qd = lua.table_from({"runId": "run-qd", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1, "rules": chm["OPTION_DEFAULTS"]})
        self.assertIsNotNone(irn.SyncOnLoad(p_qd))
        jp_qd = irn.GetJournalPath("run-qd")
        saved_qd = env["files"][jp_qd]
        irn.ResetSession()
        orig_r = irn["_readOverride"]
        g["_py_qd_r"] = lambda p: None if str(p) == jp_qd else orig_r(p)
        g["_py_qd_ex"] = lambda p: True if str(p) == jp_qd else (orig_r(p) is not None)
        lua.execute("CBRIRN._readOverride = function(p) return _py_qd_r(p) end; CBRIRN._fileExistsOverride = function(p) return _py_qd_ex(p) end")
        self.assertIsNone(irn.SyncOnLoad(p_qd))
        self.assertTrue(irn["_state"]["journalQuarantined"])
        irn.UpdateCounters(p_qd, lua.table_from({"consoleInterventions": 1}))
        irn.UpdateCounters(p_qd, lua.table_from({"deaths": 1}))
        irn["_readOverride"] = orig_r
        irn["_fileExistsOverride"] = None
        env["files"][jp_qd] = saved_qd
        env["clock"][0] += 6
        env["world_tick"][0] += 80
        irn.OnTick(p_qd, False, False, 1, "BG2600")
        self.assertEqual(1, p_qd["deaths"])
        self.assertEqual(1, p_qd["consoleInterventions"])
        j_qd, st_qd = irn.LoadJournal("run-qd")
        self.assertEqual("ok", st_qd)
        self.assertEqual(1, j_qd["deaths"])
        self.assertEqual(1, j_qd["consoleInterventions"])
        self.assertFalse(crt.BuildCertificateData("BG1", p_qd)["unbroken"])

        # P2: Throttled mkdir on denied storage (1 attempt across 15 ticks; 0 for non-Ironman).
        irn.ResetSession()
        mkdir_hits = [0]
        orig_mk = irn["_mkdirOverride"]
        g["_py_fail_mk"] = lambda _d: (mkdir_hits.__setitem__(0, mkdir_hits[0] + 1), False)[-1]
        lua.execute("CBRIRN._mkdirOverride = function(d) return _py_fail_mk(d) end")
        p_ni = lua.table_from({"runId": "run-ni-nomk", "ironman": 0, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
        for t in range(1, 16):
            env["world_tick"][0] = 900 + t
            irn.OnTick(p_ni, False, False, 1, "BG2600")
        self.assertEqual(0, mkdir_hits[0])
        irn.ResetSession()
        p_im = lua.table_from({"runId": "run-im-mk", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
        for t in range(1, 16):
            env["world_tick"][0] = 950 + t
            irn.OnTick(p_im, False, False, 1, "BG2600")
        self.assertEqual(1, mkdir_hits[0])
        irn["_mkdirOverride"] = orig_mk

        # P2 #5: Conflicting CIR revision sources return nil; manifest A declaring revision B is rejected.
        rev_a = "a" * 64
        rev_b = "b" * 64
        g["FLPR"] = lua.table_from({"Host": lua.table_from({"core": lua.table_from({"manifest": lua.table_from({"revision": rev_a})})})})
        for i in range(1, 17):
            env["globals"][f"flpr_r{i:02d}"] = 0xBBBB
        self.assertIsNone(run.GetCommittedCirRevision())
        g["FLPR"] = None
        for i in range(1, 17):
            env["globals"].pop(f"flpr_r{i:02d}", None)
        orig_load = run["_loadLuaOverride"]
        g["_py_bad_man"] = lambda path: lua.table_from({
            "revision": rev_b,
            "original_template_id": "eet-original",
            "original_choices": lua.table_from({"items": "extended", "targets": "standard"}),
            "original_options": lua.table_from({"kangaxx": True}),
        }) if rev_a in str(path) else (orig_load(path) if orig_load else None)
        lua.execute("CBRRUN._loadLuaOverride = function(p) return _py_bad_man(p) end")
        ok_man, err_man = run.VerifyOfficialRevision(rev_a)
        self.assertFalse(ok_man)
        self.assertEqual("manifest_revision_mismatch", err_man)
        run["_loadLuaOverride"] = orig_load

        # P2 #14: Unresolved Player1 blocks EmitCurrent() and re-exports queued candidate on immediate marshal.
        env["characters_order"].clear()
        p1_u = _SpriteObj(55, "Hero")
        env["portraits"][0] = p1_u
        chm._state["profile"] = None
        chm._state["marshalledProfile"] = None
        exp_cb, imp_cb = env["marshal"]["CEBG_RunProfile"]
        imp_cb(p1_u, lua.table_from({"v": 2, "runId": "run-unres", "tier": 3, "world": 2, "ironman": 1, "deaths": 4, "r_Enabled": 1}))
        c_unres, c_uerr = crt.EmitCurrent()
        self.assertIsNone(c_unres)
        self.assertEqual("profile_unresolved", c_uerr)
        self.assertIsNone(chm._state["profile"])
        exported = exp_cb(p1_u)
        self.assertEqual("run-unres", exported["runId"])
        self.assertEqual(4, exported["deaths"])
        self.assertEqual(1, exported["ironman"])

        # P1 #6: Rotated aborted token #2#2> and half-written #2#3> GAM + truncated SAV are both rejected!
        with tempfile.TemporaryDirectory(prefix="cbr-irn-r4-") as raw:
            root = Path(raw)
            irn_r4 = LuaRuntime(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
            irn_r4.execute((LUA_DIR / "CBRIRN.lua").read_text(encoding="utf-8"))
            i4 = irn_r4.globals()["CBRIRN"]
            g4 = irn_r4.globals()
            i4["_profileRootOverride"] = str(root)
            now4, tick4 = [3000], [100]
            g4["_py_c4"] = lambda: now4[0]
            g4["_py_t4"] = lambda: tick4[0]
            g4["_py_e4"] = lambda p: Path(str(p)).is_file()
            def _w4(path, content):
                pp = Path(str(path))
                pp.parent.mkdir(parents=True, exist_ok=True)
                pp.write_bytes(content.encode("utf-8") if isinstance(content, str) else bytes(content))
                return True
            g4["_py_w4"] = _w4
            g4["_py_l4"] = lambda d: irn_r4.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else irn_r4.table_from([])
            irn_r4.execute("""
            CBRIRN._clockOverride = function() return _py_c4() end
            CBRCHM = { _getWorldTick = function() return _py_t4() end }
            CBRIRN._fileExistsOverride = function(p) return _py_e4(p) end
            CBRIRN._writeOverride = function(p, c) return _py_w4(p, c) end
            CBRIRN._listDirOverride = function(d) return _py_l4(d) end
            worldScreen = { OnQuickSaveButtonClick = function() return true end }
            """)
            def _gam4(wt: int, extra: bytes = b"") -> bytes:
                return _make_valid_gam(wt, extra, n_vars=1)
            s1 = root / "save" / "000000001--Quick-Save"
            s2 = root / "save" / "000000001--Quick-Save-2"
            s1.mkdir(parents=True); s2.mkdir(parents=True)
            (s1 / "BALDUR.GAM").write_bytes(_gam4(10)); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"s1-init"))
            (s2 / "BALDUR.GAM").write_bytes(_gam4(9)); (s2 / "BALDUR.SAV").write_bytes(_make_sav(b"s2-init"))
            pr4 = irn_r4.table_from({"runId": "run-r4", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            i4.SyncOnLoad(pr4)
            # First aborted #2#1> rotated into Quick-Save-2, then request #2#2>.
            self.assertTrue(i4.RequestCheckpoint(pr4, "interval", 1, "BG2600"))
            aborted_tok = str(pr4["stagedCheckpointToken"])
            i4.ResetSession()
            self.assertTrue(i4.RequestCheckpoint(pr4, "interval", 1, "BG2600"))
            (s2 / "BALDUR.GAM").write_bytes(_gam4(20, b"CEBG_RunProfile" + aborted_tok.encode("ascii")))
            (s2 / "BALDUR.SAV").write_bytes(_make_sav(b"s2-aborted"))
            (s1 / "BALDUR.GAM").write_bytes(_gam4(30, str(pr4["stagedCheckpointToken"]).encode("ascii")))
            tick4[0] += 10
            i4._pollPendingCheckpoint(pr4, False)
            self.assertIsNotNone(i4["_state"]["pendingCheckpoint"])
            self.assertEqual(1, i4.LoadJournal("run-r4")[0]["activeSnapshotSeq"])
            # Now put a truncated SAV on s1 -> still rejected!
            (s1 / "BALDUR.SAV").write_bytes(b"SAV V1.0" + struct.pack("<I", 11) + b"BALDUR.ARE\x00" + struct.pack("<II", 32000, 32000) + b"\x78")
            tick4[0] += 10
            i4._pollPendingCheckpoint(pr4, False)
            self.assertIsNotNone(i4["_state"]["pendingCheckpoint"])
            self.assertEqual(1, i4.LoadJournal("run-r4")[0]["activeSnapshotSeq"])
            # Complete valid SAV -> commits cleanly!
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"s1-valid-2"))
            tick4[0] += 10
            i4._pollPendingCheckpoint(pr4, False)
            self.assertIsNone(i4["_state"]["pendingCheckpoint"])
            self.assertEqual(2, i4.LoadJournal("run-r4")[0]["activeSnapshotSeq"])

    def test_rereview5_checkpoint_journal_cert_and_player1_regressions(self):
        # P1 #1 & P1 #2 & P1 #3: Dual-token GAM, rotated untagged backup, incomplete baseline GAM,
        # and uncLen=0/cmpLen=7 NOTZLIB SAV are all rejected.
        with tempfile.TemporaryDirectory(prefix="cbr-irn-r5-") as raw:
            root = Path(raw)
            lr = LuaRuntime(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
            lr.execute((LUA_DIR / "CBRIRN.lua").read_text(encoding="utf-8"))
            irn = lr.globals()["CBRIRN"]
            gg = lr.globals()
            irn["_profileRootOverride"] = str(root)
            now5, tick5 = [4000], [100]
            gg["_py_c5"] = lambda: now5[0]
            gg["_py_t5"] = lambda: tick5[0]
            gg["_py_e5"] = lambda p: Path(str(p)).is_file()
            def _w5(path, content):
                pp = Path(str(path))
                pp.parent.mkdir(parents=True, exist_ok=True)
                pp.write_bytes(content.encode("utf-8") if isinstance(content, str) else bytes(content))
                return True
            gg["_py_w5"] = _w5
            gg["_py_l5"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table_from([])
            lr.execute("""
            CBRIRN._clockOverride = function() return _py_c5() end
            CBRCHM = { _getWorldTick = function() return _py_t5() end }
            CBRIRN._fileExistsOverride = function(p) return _py_e5(p) end
            CBRIRN._writeOverride = function(p, c) return _py_w5(p, c) end
            CBRIRN._listDirOverride = function(d) return _py_l5(d) end
            worldScreen = { OnQuickSaveButtonClick = function() return true end }
            """)
            def _gam5(wt: int, extra: bytes = b"") -> bytes:
                return _make_valid_gam(wt, extra, n_vars=1)
            # P1 #3: uncLen=0, cmpLen=7, payload=NOTZLIB must fail _validateSavBytes.
            bad_zero_sav = b"SAV V1.0" + struct.pack("<I", 11) + b"BALDUR.ARE\x00" + struct.pack("<II", 0, 7) + b"NOTZLIB"
            self.assertFalse(irn._validateSavBytes(bad_zero_sav))

            s1 = root / "save" / "000000001--Quick-Save"
            s2 = root / "save" / "000000001--Quick-Save-2"
            s1.mkdir(parents=True); s2.mkdir(parents=True)
            old_untagged_gam = _gam5(10)
            old_untagged_sav = _make_sav(b"old-untagged")
            (s1 / "BALDUR.GAM").write_bytes(old_untagged_gam)
            (s1 / "BALDUR.SAV").write_bytes(old_untagged_sav)
            (s2 / "BALDUR.GAM").write_bytes(_gam5(5))
            (s2 / "BALDUR.SAV").write_bytes(_make_sav(b"older-s2"))
            pr = lr.table_from({"runId": "run-r5", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn.SyncOnLoad(pr)
            self.assertTrue(irn.RequestCheckpoint(pr, "interval", 1, "BG2600"))
            tok = str(pr["stagedCheckpointToken"])
            # P1 #1a: Rotate old untagged s1 into s2 while new s1 GAM has tok and SAV unchanged -> must NOT commit s2!
            (s2 / "BALDUR.GAM").write_bytes(old_untagged_gam)
            (s2 / "BALDUR.SAV").write_bytes(old_untagged_sav)
            (s1 / "BALDUR.GAM").write_bytes(_gam5(30, tok.encode("ascii")))
            tick5[0] += 10
            irn._pollPendingCheckpoint(pr, False)
            self.assertIsNotNone(irn["_state"]["pendingCheckpoint"])
            self.assertEqual(1, irn.LoadJournal("run-r5")[0]["activeSnapshotSeq"])
            # P1 #1b: Dual-token GAM containing both expected tok and aborted older token -> rejected!
            dual_tok = f"<CEBGTOK:run-r5#2#0>"
            (s1 / "BALDUR.GAM").write_bytes(_gam5(31, (tok + dual_tok).encode("ascii")))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"s1-new-dual"))
            tick5[0] += 10
            irn._pollPendingCheckpoint(pr, False)
            self.assertIsNotNone(irn["_state"]["pendingCheckpoint"])
            self.assertEqual(1, irn.LoadJournal("run-r5")[0]["activeSnapshotSeq"])
            # P1 #3 inside poll: uncLen=0, cmpLen=7 NOTZLIB SAV -> rejected even with clean tok!
            (s1 / "BALDUR.GAM").write_bytes(_gam5(32, tok.encode("ascii")))
            (s1 / "BALDUR.SAV").write_bytes(bad_zero_sav)
            tick5[0] += 10
            irn._pollPendingCheckpoint(pr, False)
            self.assertIsNotNone(irn["_state"]["pendingCheckpoint"])
            # Clean valid GAM + SAV commits cleanly.
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"s1-clean-ok"))
            tick5[0] += 10
            irn._pollPendingCheckpoint(pr, False)
            self.assertIsNone(irn["_state"]["pendingCheckpoint"])
            self.assertEqual(2, irn.LoadJournal("run-r5")[0]["activeSnapshotSeq"])

            # P1 #2: Baseline incomplete GAM + valid SAV, then replacing ONLY GAM must wait for SAV!
            (s1 / "BALDUR.GAM").write_bytes(b"SHORT")
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"baseline-sav"))
            self.assertTrue(irn.RequestCheckpoint(pr, "interval", 1, "BG2600"))
            tok2 = str(pr["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam5(40, tok2.encode("ascii")))
            tick5[0] += 10
            irn._pollPendingCheckpoint(pr, False)
            self.assertIsNotNone(irn["_state"]["pendingCheckpoint"])
            self.assertEqual(2, irn.LoadJournal("run-r5")[0]["activeSnapshotSeq"])
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"new-sav-after-incomplete-gam"))
            tick5[0] += 10
            irn._pollPendingCheckpoint(pr, False)
            self.assertIsNone(irn["_state"]["pendingCheckpoint"])
            self.assertEqual(3, irn.LoadJournal("run-r5")[0]["activeSnapshotSeq"])

            # P1 #4: 1e999 and "lastIssuedNonce":null are rejected and never rewritten to 0.
            jpath = Path(irn.GetJournalPath("run-r5-bad"))
            jpath.parent.mkdir(parents=True, exist_ok=True)
            jpath.write_text('{"runId":"run-r5-bad","ironman":1,"deaths":1e999,"emergencyReloads":0,"consoleInterventions":0,"activeSnapshotSeq":0}', encoding="utf-8")
            self.assertEqual("read_error", irn.LoadJournal("run-r5-bad")[1])
            pr_bad = lr.table_from({"runId": "run-r5-bad", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            self.assertFalse(irn.VerifyStorageWritable(pr_bad))
            self.assertIn("1e999", jpath.read_text(encoding="utf-8"))
            jpath.write_text('{"runId":"run-r5-bad","ironman":1,"deaths":0,"emergencyReloads":0,"consoleInterventions":0,"activeSnapshotSeq":0,"lastIssuedNonce":null}', encoding="utf-8")
            self.assertEqual("read_error", irn.LoadJournal("run-r5-bad")[1])

            # P1 #5: Cached journal must NOT overwrite externally corrupted {"deaths":,} on disk!
            jp5 = Path(irn.GetJournalPath("run-r5"))
            jp5.write_text('{"deaths":,}', encoding="utf-8")
            irn.UpdateCounters(pr, lr.table_from({"consoleInterventions": 1}))
            self.assertEqual('{"deaths":,}', jp5.read_text(encoding="utf-8"))
            self.assertTrue(irn["_state"]["journalQuarantined"])

            # P2 #1: Death during quarantine is recorded once recovered while alive.
            now5[0] += 10
            tick5[0] += 100
            irn.OnTick(pr, False, True, 1, "BG2600")   # dies while quarantined!
            irn.OnTick(pr, False, False, 1, "BG2600")  # resurrected while still quarantined!
            # P2 #2: ResetSession preserves quarantined intervention + death deltas for same runId!
            irn.ResetSession()
            jp5.write_text(json.dumps({
                "schema": 2, "runId": "run-r5", "ironman": 1, "deaths": 0,
                "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 3,
                "lastIssuedNonce": 3, "committedToken": "<CEBGTOK:run-r5#3#3>",
                "dirtyCombat": 0, "lastChapter": 1, "emittedCampaigns": {},
            }), encoding="utf-8")
            now5[0] += 10
            tick5[0] += 100
            irn.OnTick(pr, False, False, 1, "BG2600")
            rec_j, rec_st = irn.LoadJournal("run-r5")
            self.assertEqual("ok", rec_st)
            self.assertEqual(1, rec_j["deaths"])
            self.assertEqual(1, rec_j["consoleInterventions"])

            # P2 #3: Failed first intervention write + restored storage + second intervention == 2 (not 3)!
            pr_cnt = lr.table_from({"runId": "run-cnt", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn.SyncOnLoad(pr_cnt)
            gg["_py_w5_ok"] = False
            lr.execute("CBRIRN._writeOverride = function(p, c) if not _py_w5_ok then return false end return _py_w5(p, c) end")
            irn.UpdateCounters(pr_cnt, lr.table_from({"consoleInterventions": 1}))
            self.assertEqual(0, irn.LoadJournal("run-cnt")[0]["consoleInterventions"])
            gg["_py_w5_ok"] = True
            irn.UpdateCounters(pr_cnt, lr.table_from({"consoleInterventions": 1}))
            # Write backoff defers immediate disk flush; advancing past backoff reconciles cleanly to 2 (not 3).
            tick5[0] += 80
            irn.OnTick(pr_cnt, False, False, 1, "BG2600")
            self.assertEqual(2, irn.LoadJournal("run-cnt")[0]["consoleInterventions"])
            self.assertEqual(2, pr_cnt["consoleInterventions"])

        # P2 #4: ENDOFBG1=1 with denied mkdir across 15 ticks makes <= 2 mkdir attempts (not 16).
        env = _make_runtime()
        chm, crt, irn_e, g_e = env["chm"], env["crt"], env["irn"], env["g"]
        mkdir_calls = [0]
        g_e["_py_mk"] = lambda d: (mkdir_calls.__setitem__(0, mkdir_calls[0] + 1), False)[-1]
        env["lua"].execute("CBRIRN._ensureDir = function(d) return _py_mk(d) end")
        env["globals"]["ENDOFBG1"] = 1
        p_mk = chm.ApplyPendingRunSelection(env["run"].SelectPreset(1, 2))
        for t in range(15):
            env["world_tick"][0] += 1
            chm.OnTick()
        self.assertLessEqual(mkdir_calls[0], 2)

        # P2 #5: Legacy save (v=1) with flpr_state == 1 or conflicting revision downgrades to Custom.
        env2 = _make_runtime()
        chm2, crt2 = env2["chm"], env2["crt"]
        env2["globals"]["flpr_state"] = 1
        chm2["_state"]["profile"] = None
        chm2["_state"]["marshalledProfile"] = None
        chm2._syncSaveGlobals(True)
        self.assertEqual(3, chm2["_state"]["profile"]["tier"])
        self.assertEqual(3, crt2.BuildCertificateData("BG1", chm2["_state"]["profile"])["tier"])

        # P2 #6: Unresolved Player1 with NO marshalCandidates and Imoen in portrait 0 never exports Gold cert naming Imoen.
        env3 = _make_runtime()
        chm3, crt3 = env3["chm"], env3["crt"]
        chm3["_state"]["profile"] = None
        chm3["_state"]["marshalledProfile"] = None
        chm3["_state"]["marshalCandidates"] = env3["lua"].table()
        env3["characters_order"][:] = [-1]
        env3["portraits"][0] = _SpriteObj(77, "Imoen")
        self.assertTrue(chm3.GetRunProfile()["unresolvedPlayer1"])
        self.assertIsNone(chm3["_state"]["profile"])
        c3, e3 = crt3.EmitCurrent()
        self.assertIsNone(c3)
        self.assertEqual("profile_unresolved", e3)
        d3 = crt3.BuildCertificateData("BG1")
        self.assertEqual(3, d3["tier"])
        self.assertNotEqual("Imoen", d3["hero"])

    def test_rereview6_all_p1_p2_invariants(self):
        # P1 #1..#7 + P2 counter/cert/Player1 invariants on both Lua 5.5 and LuaJIT 2.1.
        with tempfile.TemporaryDirectory(prefix="cbr-irn-r6-") as raw:
            root = Path(raw)
            lr = LuaRuntime(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
            lr.execute((LUA_DIR / "CBRIRN.lua").read_text(encoding="utf-8"))
            irn = lr.globals()["CBRIRN"]
            gg = lr.globals()
            irn["_profileRootOverride"] = str(root)
            now6, tick6 = [5000], [100]
            gg["_py_c6"] = lambda: now6[0]
            gg["_py_t6"] = lambda: tick6[0]
            gg["_py_e6"] = lambda p: Path(str(p)).is_file()
            w_ok = [True]
            def _w6(path, content):
                if not w_ok[0]:
                    return False
                pp = Path(str(path))
                pp.parent.mkdir(parents=True, exist_ok=True)
                pp.write_bytes(content.encode("utf-8") if isinstance(content, str) else bytes(content))
                return True
            gg["_py_w6"] = _w6
            gg["_py_l6"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table_from([])
            lr.execute("""
            CBRIRN._clockOverride = function() return _py_c6() end
            CBRCHM = { _getWorldTick = function() return _py_t6() end }
            CBRIRN._fileExistsOverride = function(p) return _py_e6(p) end
            CBRIRN._writeOverride = function(p, c) return _py_w6(p, c) end
            CBRIRN._listDirOverride = function(d) return _py_l6(d) end
            worldScreen = { OnQuickSaveButtonClick = function() return true end }
            """)
            def _gam6(wt: int, extra: bytes = b"") -> bytes:
                return _make_valid_gam(wt, extra, n_vars=1)

            # P1 #4: Invalid zlib window size (0x88 0x1C) rejected!
            bad_win_sav = b"SAV V1.0" + struct.pack("<I", 11) + b"BALDUR.ARE\x00" + struct.pack("<II", 0, 8) + bytes.fromhex("881c030000000001")
            self.assertFalse(irn._validateSavBytes(bad_win_sav))

            # P1 #6: 1e-999, committedToken:null rejected; \u0000 escaped safely in round-trip!
            jp = Path(irn.GetJournalPath("run-j6"))
            jp.parent.mkdir(parents=True, exist_ok=True)
            jp.write_text('{"runId":"run-j6","ironman":1,"deaths":1e-999,"emergencyReloads":0,"consoleInterventions":0,"activeSnapshotSeq":0}', encoding="utf-8")
            self.assertEqual("read_error", irn.LoadJournal("run-j6")[1])
            jp.write_text('{"runId":"run-j6","ironman":1,"deaths":0,"emergencyReloads":0,"consoleInterventions":0,"activeSnapshotSeq":0,"committedToken":null}', encoding="utf-8")
            self.assertEqual("read_error", irn.LoadJournal("run-j6")[1])
            esc = irn.EncodeJson("a\x00b\x01c")
            self.assertIn(r"\u0000", esc)
            self.assertNotIn("\x00", esc)

            # P1 #7: lastIssuedNonce == 2^53-1 refuses checkpoint instead of writing 2^53!
            jp_max = Path(irn.GetJournalPath("run-max"))
            jp_max.write_text(json.dumps({
                "schema": 2, "runId": "run-max", "ironman": 1, "deaths": 0,
                "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1,
                "lastIssuedNonce": 9007199254740991, "committedToken": "<CEBGTOK:run-max#1#9007199254740991>",
                "dirtyCombat": 0, "lastChapter": 1, "emittedCampaigns": {},
            }), encoding="utf-8")
            pr_max = lr.table_from({"runId": "run-max", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            self.assertFalse(irn.RequestCheckpoint(pr_max, "interval", 1, "BG2600"))
            self.assertEqual(9007199254740991, irn.LoadJournal("run-max")[0]["lastIssuedNonce"])

            # P1 #1: Mixed-token primary GAM blocks untagged Quick-Save-3 Frankenstein backup.
            s1 = root / "save" / "000000001--Quick-Save"
            s2 = root / "save" / "000000001--Quick-Save-2"
            s3 = root / "save" / "000000001--Quick-Save-3"
            s1.mkdir(parents=True); s2.mkdir(parents=True)
            old_g1 = _gam6(10); old_sv1 = _make_sav(b"old-sv1")
            old_g2 = _gam6(5);  old_sv2 = _make_sav(b"old-sv2")
            (s1 / "BALDUR.GAM").write_bytes(old_g1); (s1 / "BALDUR.SAV").write_bytes(old_sv1)
            (s2 / "BALDUR.GAM").write_bytes(old_g2); (s2 / "BALDUR.SAV").write_bytes(old_sv2)
            pr = lr.table_from({"runId": "run-r6", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn.SyncOnLoad(pr)
            self.assertTrue(irn.RequestCheckpoint(pr, "interval", 1, "BG2600"))
            tok = str(pr["stagedCheckpointToken"])
            s3.mkdir(parents=True)
            (s3 / "BALDUR.GAM").write_bytes(old_g1); (s3 / "BALDUR.SAV").write_bytes(old_sv2)
            (s1 / "BALDUR.GAM").write_bytes(_gam6(30, (tok + "<CEBGTOK:run-r6#2#0>").encode("ascii")))
            tick6[0] += 10
            irn._pollPendingCheckpoint(pr, False)
            self.assertIsNotNone(irn["_state"]["pendingCheckpoint"])
            self.assertEqual(1, irn.LoadJournal("run-r6")[0]["activeSnapshotSeq"])

            # P1 #3: Rotating source to foreign run right before copy rejects staging.
            foreign_gam = _gam6(99, b"<CEBGTOK:run-9-9#9#9>")
            foreign_sav = _make_sav(b"foreign-sav")
            clean_gam = _gam6(40, tok.encode("ascii"))
            clean_sav = _make_sav(b"clean-sav")
            (s1 / "BALDUR.GAM").write_bytes(clean_gam)
            (s1 / "BALDUR.SAV").write_bytes(clean_sav)
            orig_copy = irn["_copyDir"]
            def _swap_then_copy(src, dst):
                (s1 / "BALDUR.GAM").write_bytes(foreign_gam)
                (s1 / "BALDUR.SAV").write_bytes(foreign_sav)
                return orig_copy(src, dst)
            gg["_py_swap_copy"] = _swap_then_copy
            lr.execute("CBRIRN._copyDir = function(src, dst) return _py_swap_copy(src, dst) end")
            tick6[0] += 10
            irn._pollPendingCheckpoint(pr, False)
            self.assertEqual(1, irn.LoadJournal("run-r6")[0]["activeSnapshotSeq"])
            self.assertFalse((Path(irn.GetRunBackupRoot("run-r6")) / "interval-cur").exists())
            irn["_copyDir"] = orig_copy

            # P1 #2: Locked existing baseline SAV causes RequestCheckpoint to abort safely.
            lr.execute("""
            local _orig_open = io.open
            local _lock_once = true
            io.open = function(p, m)
                if _lock_once and tostring(p):lower():find("baldur.sav", 1, true) then
                    _lock_once = false
                    return nil
                end
                return _orig_open(p, m)
            end
            """)
            self.assertFalse(irn.RequestCheckpoint(pr, "interval", 1, "BG2600"))
            self.assertIsNone(irn["_state"]["pendingCheckpoint"])

            # P1 #5: Disk journal advancing to seq 5 / nonce 7 is never overwritten down to seq 2.
            jp6 = Path(irn.GetJournalPath("run-r6"))
            adv = json.loads(jp6.read_text(encoding="utf-8"))
            adv.update({"activeSnapshotSeq": 5, "lastIssuedNonce": 7, "committedToken": "<CEBGTOK:run-r6#5#7>"})
            jp6.write_text(json.dumps(adv), encoding="utf-8")
            (s1 / "BALDUR.GAM").write_bytes(_gam6(10))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"b6-init"))
            # R07: stale world pr is rejected and fenced; reloading the up-to-date world reserves #6#8>.
            self.assertFalse(irn.RequestCheckpoint(pr, "interval", 1, "BG2600"))
            self.assertTrue(irn["_state"]["staleSessionFenced"])
            self.assertFalse(irn.IsIronmanLocked())
            pr["_loadedWorldSeq"] = 5
            pr["_loadedWorldToken"] = "<CEBGTOK:run-r6#5#7>"
            pr["activeSnapshotSeq"] = 5
            pr["committedCheckpointToken"] = "<CEBGTOK:run-r6#5#7>"
            irn.ResetSession()
            irn.SyncOnLoad(pr)
            self.assertTrue(irn.RequestCheckpoint(pr, "interval", 1, "BG2600"))
            tok6 = str(pr["stagedCheckpointToken"])
            self.assertIn("#6#8>", tok6)
            (s1 / "BALDUR.GAM").write_bytes(_gam6(50, tok6.encode("ascii")))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"b6-new"))
            tick6[0] += 10
            irn._pollPendingCheckpoint(pr, False)
            self.assertEqual(6, pr["activeSnapshotSeq"])
            self.assertEqual(6, irn.LoadJournal("run-r6")[0]["activeSnapshotSeq"])

            # Counter P2 #1: Combat reload with 15 denied writes -> exactly 1 reload (not 16!).
            pr_rel = lr.table_from({"runId": "run-rel", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn.SyncOnLoad(pr_rel)
            irn.OnTick(pr_rel, True, False, 1, "BG2600")
            irn.ResetSession()
            pr_rel2 = lr.table_from({"runId": "run-rel", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            w_ok[0] = False
            for _ in range(15):
                now6[0] += 10
                tick6[0] += 100
                irn.OnTick(pr_rel2, True, False, 1, "BG2600")
            w_ok[0] = True
            now6[0] += 10
            tick6[0] += 100
            irn.OnTick(pr_rel2, True, False, 1, "BG2600")
            self.assertEqual(1, irn.LoadJournal("run-rel")[0]["emergencyReloads"])
            self.assertEqual(1, pr_rel2["emergencyReloads"])

            # Counter P2 #2: Quarantine + restore while remaining in combat -> 0 phantom reloads.
            pr_qnc = lr.table_from({"runId": "run-qnc", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn.SyncOnLoad(pr_qnc)
            irn.OnTick(pr_qnc, True, False, 1, "BG2600")
            good_qnc = Path(irn.GetJournalPath("run-qnc")).read_text(encoding="utf-8")
            Path(irn.GetJournalPath("run-qnc")).write_text('{"deaths":,}', encoding="utf-8")
            irn.UpdateCounters(pr_qnc, lr.table_from({"consoleInterventions": 1}))
            Path(irn.GetJournalPath("run-qnc")).write_text(good_qnc, encoding="utf-8")
            now6[0] += 10
            tick6[0] += 100
            irn.OnTick(pr_qnc, True, False, 1, "BG2600")
            self.assertEqual(0, irn.LoadJournal("run-qnc")[0]["emergencyReloads"])
            self.assertEqual(1, irn.LoadJournal("run-qnc")[0]["consoleInterventions"])

            # Counter P2 #4: Failed death write flushes once storage recovers + 120 ticks.
            pr_df = lr.table_from({"runId": "run-df", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn.SyncOnLoad(pr_df)
            w_ok[0] = False
            irn.UpdateCounters(pr_df, lr.table_from({"deaths": 1}))
            self.assertFalse(irn.IsJournalVerified(pr_df))
            w_ok[0] = True
            now6[0] += 10
            tick6[0] += 120
            irn.OnTick(pr_df, False, False, 1, "BG2600")
            self.assertEqual(1, irn.LoadJournal("run-df")[0]["deaths"])
            self.assertTrue(irn.IsJournalVerified(pr_df))

        # Cert P2 #1, #2, #3, #4 + Counter P2 #3 (marshal uncommitted delta round-trip).
        env = _make_runtime()
        chm, crt, irn_e, g_e = env["chm"], env["crt"], env["irn"], env["g"]
        pr_e = chm.ApplyPendingRunSelection(env["run"].SelectPreset(1, 2))
        pr_e["ironman"] = 1
        irn_e.SyncOnLoad(pr_e)
        jpath_e = irn_e.GetJournalPath(pr_e["runId"])
        # Cert P2 #1: Cached journal replaced with {"deaths":,} blocks EmitCurrent()!
        env["files"][jpath_e] = '{"deaths":,}'
        self.assertFalse(irn_e.IsJournalVerified(pr_e))
        c_bad, err_bad = crt.EmitCurrent()
        self.assertIsNone(c_bad)
        self.assertEqual("journal_unavailable", err_bad)

        # Counter P2 #3: Quarantined intervention marshals u_console so reload yields 1 (not 2).
        env2 = _make_runtime()
        chm2, irn2 = env2["chm"], env2["irn"]
        pr2 = chm2.ApplyPendingRunSelection(env2["run"].SelectPreset(1, 2))
        pr2["ironman"] = 1
        irn2.SyncOnLoad(pr2)
        jp2 = irn2.GetJournalPath(pr2["runId"])
        good2 = env2["files"][jp2]
        env2["files"][jp2] = '{"deaths":,}'
        irn2.UpdateCounters(pr2, env2["lua"].table_from({"consoleInterventions": 1}))
        exp2, imp2 = env2["marshal"]["CEBG_RunProfile"]
        exported2 = exp2(env2["p0"])
        self.assertEqual(1, exported2["u_console"])
        irn2.ResetSession()
        chm2["_state"]["profile"] = None
        chm2["_state"]["marshalledProfile"] = None
        env2["files"][jp2] = good2
        imp2(env2["p0"], exported2)
        p2_re = chm2.GetRunProfile()
        irn2.SyncOnLoad(p2_re)
        self.assertEqual(1, irn2.LoadJournal(p2_re["runId"])[0]["consoleInterventions"])
        self.assertEqual(1, p2_re["consoleInterventions"])

        # Cert P2 #2: External disk advance (2 deaths, 5 interventions) reflected on UpdateCounters + EmitCurrent.
        env3 = _make_runtime()
        chm3, crt3, irn3 = env3["chm"], env3["crt"], env3["irn"]
        pr3 = chm3.ApplyPendingRunSelection(env3["run"].SelectPreset(1, 2))
        pr3["ironman"] = 1
        irn3.SyncOnLoad(pr3)
        jp3 = irn3.GetJournalPath(pr3["runId"])
        d3 = json.loads(env3["files"][jp3])
        d3["deaths"] = 2; d3["consoleInterventions"] = 5
        env3["files"][jp3] = json.dumps(d3)
        irn3.UpdateCounters(pr3, env3["lua"].table_from({"consoleInterventions": 1}))
        self.assertEqual(2, pr3["deaths"])
        self.assertEqual(6, pr3["consoleInterventions"])
        self.assertFalse(crt3.EmitCurrent()["unbroken"])

        # Cert P2 #3: Unresolved Player1 + dead Imoen in portrait 0 charges 0 deaths; throwing m_characters blocks export.
        env4 = _make_runtime()
        chm4, crt4, irn4 = env4["chm"], env4["crt"], env4["irn"]
        pr4 = chm4.ApplyPendingRunSelection(env4["run"].SelectPreset(1, 2))
        pr4["ironman"] = 1
        irn4.SyncOnLoad(pr4)
        dead_imoen = _SpriteObj(77, "Imoen", state=0xFC0)
        env4["sprites_by_id"][77] = dead_imoen
        env4["portraits"][0] = dead_imoen
        env4["characters_order"][:] = [-1]
        chm4.OnTick()
        self.assertEqual(0, pr4["deaths"])
        env4["g"]["_py_getCharId"] = lambda i: (_ for _ in ()).throw(RuntimeError("boom"))
        c4, e4 = crt4.EmitCurrent()
        self.assertIsNone(c4)
        self.assertEqual("profile_unresolved", e4)

        # Cert P2 #4: Unverified v=2, world=1, tier=1 without requestedWorld downgrades BEFORE first tick.
        env5 = _make_runtime()
        chm5, crt5 = env5["chm"], env5["crt"]
        env5["globals"]["flpr_state"] = 1
        p5 = env5["lua"].table_from({
            "v": 2, "runId": "run-u5", "tier": 1, "world": 1, "ironman": 0, "ddEligible": 0,
            "cirVerified": False, "rules": chm5["OPTION_DEFAULTS"],
        })
        c5 = crt5.EmitCampaign("BG1", p5, False)
        self.assertIsNotNone(c5)
        self.assertEqual(3, c5["tier"])

    def test_rereview7_all_p1_p2_invariants(self):
        import shutil
        import struct
        import tempfile
        import zlib
        from pathlib import Path

        def _gam7(game_time, extra=b""):
            return _make_valid_gam(game_time, extra)

        def _sav7(payload, unc_len=None, cmp_bytes=None, level=-1):
            name = b"BALDUR.ARE\x00"
            body = zlib.compress(payload, level) if cmp_bytes is None else cmp_bytes
            ul = len(payload) if unc_len is None else unc_len
            return (
                b"SAV V1.0"
                + struct.pack("<I", len(name))
                + name
                + struct.pack("<II", ul, len(body))
                + body
            )

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "save").mkdir(parents=True, exist_ok=True)
            lr = LuaRuntime(unpack_returned_tuples=True)
            gg = lr.globals()
            now7 = [1000]
            tick7 = [100]
            w_ok = [True]
            mkdir_calls = [0]
            write_calls = [0]
            gg["_py_now7"] = lambda: now7[0]
            gg["_py_tick7"] = lambda: tick7[0]
            gg["_py_wok7"] = lambda: w_ok[0]
            gg["_py_wcount7"] = lambda: write_calls.__setitem__(0, write_calls[0] + 1)
            gg["_py_mk7"] = lambda d: (mkdir_calls.__setitem__(0, mkdir_calls[0] + 1), Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1] if w_ok[0] else (mkdir_calls.__setitem__(0, mkdir_calls[0] + 1), False)[-1]
            gg["_py_cp7"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
            gg["_py_mv7"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
            gg["_py_rm7"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
            gg["_py_ex7"] = lambda p: Path(str(p)).is_file()
            gg["_py_ls7"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table()
            gg["_py_de7"] = lambda d: Path(str(d)).is_dir()
            def _w7(path, content):
                write_calls[0] += 1
                if not w_ok[0]:
                    return False
                pp = Path(str(path))
                pp.parent.mkdir(parents=True, exist_ok=True)
                pp.write_bytes(content.encode("utf-8") if isinstance(content, str) else bytes(content))
                return True
            gg["_py_w7"] = _w7
            gg["_py_root7"] = str(root)
            lr.execute("""
            CBRCHM = { _getWorldTick = function() return _py_tick7() end, _getPlayer1 = function() return nil end, _notify = function() end }
            worldScreen = { OnQuickSaveButtonClick = function() return true end }
            """)
            lr.execute((ROOT / "chriz-bg-rebalance" / "lua" / "CBRIRN.lua").read_text(encoding="utf-8"))
            irn = gg["CBRIRN"]
            irn["_profileRootOverride"] = str(root)
            lr.execute("""
            CBRIRN._clockOverride = function() return _py_now7() end
            CBRIRN._mkdirOverride = function(d) return _py_mk7(d) end
            CBRIRN._copyDirOverride = function(s, d) return _py_cp7(s, d) end
            CBRIRN._moveDirOverride = function(s, d) return _py_mv7(s, d) end
            CBRIRN._removeDirOverride = function(d) return _py_rm7(d) end
            CBRIRN._dirExistsOverride = function(d) return _py_de7(d) end
            CBRIRN._fileExistsOverride = function(p) return _py_ex7(p) end
            CBRIRN._listDirOverride = function(d) return _py_ls7(d) end
            CBRIRN._writeOverride = function(p, c) return _py_w7(p, c) end
            """)

            # P1 #1: Superseded checkpoint #2#3> must never overwrite #5#7> or equal-seq #2#7>.
            s1 = root / "save" / "000000001--Quick-Save"
            s2 = root / "save" / "000000001--Quick-Save-2"
            s1.mkdir(parents=True); s2.mkdir(parents=True)
            (s1 / "BALDUR.GAM").write_bytes(_gam7(10)); (s1 / "BALDUR.SAV").write_bytes(_sav7(b"init-1"))
            (s2 / "BALDUR.GAM").write_bytes(_gam7(5));  (s2 / "BALDUR.SAV").write_bytes(_sav7(b"sec-1"))
            pr = lr.table_from({"runId": "run-r7", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn.SyncOnLoad(pr)
            jp = Path(irn.GetJournalPath("run-r7"))
            cur_bk = Path(irn.GetRunBackupRoot("run-r7")) / "interval-cur"
            cur_bk.mkdir(parents=True, exist_ok=True)
            newer_gam = _gam7(90, b"<CEBGTOK:run-r7#5#7>")
            newer_sav = _sav7(b"newer-seq5")
            (cur_bk / "BALDUR.GAM").write_bytes(newer_gam)
            (cur_bk / "BALDUR.SAV").write_bytes(newer_sav)
            self.assertTrue(irn.RequestCheckpoint(pr, "interval", 1, "BG2600"))
            tok23 = str(pr["stagedCheckpointToken"])
            adv = json.loads(jp.read_text(encoding="utf-8"))
            adv.update({"activeSnapshotSeq": 5, "lastIssuedNonce": 7, "committedToken": "<CEBGTOK:run-r7#5#7>"})
            jp.write_text(json.dumps(adv), encoding="utf-8")
            (s1 / "BALDUR.GAM").write_bytes(_gam7(20, tok23.encode("ascii")))
            (s1 / "BALDUR.SAV").write_bytes(_sav7(b"old-seq2"))
            tick7[0] += 10
            irn._pollPendingCheckpoint(pr, False)
            self.assertEqual(5, irn.LoadJournal("run-r7")[0]["activeSnapshotSeq"])
            self.assertEqual(newer_gam, (cur_bk / "BALDUR.GAM").read_bytes())
            self.assertEqual(newer_sav, (cur_bk / "BALDUR.SAV").read_bytes())

            # Equal-seq #2#7> competitor must also be preserved.
            irn.ResetSession()
            pr_eq = lr.table_from({"runId": "run-r7-eq", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn.SyncOnLoad(pr_eq)
            jp_eq = Path(irn.GetJournalPath("run-r7-eq"))
            eq_bk = Path(irn.GetRunBackupRoot("run-r7-eq")) / "interval-cur"
            eq_bk.mkdir(parents=True, exist_ok=True)
            eq_gam = _gam7(50, b"<CEBGTOK:run-r7-eq#2#7>")
            (eq_bk / "BALDUR.GAM").write_bytes(eq_gam)
            (eq_bk / "BALDUR.SAV").write_bytes(_sav7(b"eq-winner"))
            (s1 / "BALDUR.GAM").write_bytes(_gam7(10)); (s1 / "BALDUR.SAV").write_bytes(_sav7(b"eq-init"))
            self.assertTrue(irn.RequestCheckpoint(pr_eq, "interval", 1, "BG2600"))
            tok_eq = str(pr_eq["stagedCheckpointToken"])
            deq = json.loads(jp_eq.read_text(encoding="utf-8"))
            deq.update({"activeSnapshotSeq": 2, "lastIssuedNonce": 7, "committedToken": "<CEBGTOK:run-r7-eq#2#7>"})
            jp_eq.write_text(json.dumps(deq), encoding="utf-8")
            (s1 / "BALDUR.GAM").write_bytes(_gam7(25, tok_eq.encode("ascii")))
            (s1 / "BALDUR.SAV").write_bytes(_sav7(b"eq-loser"))
            tick7[0] += 10
            irn._pollPendingCheckpoint(pr_eq, False)
            self.assertEqual("<CEBGTOK:run-r7-eq#2#7>", irn.LoadJournal("run-r7-eq")[0]["committedToken"])
            self.assertEqual(eq_gam, (eq_bk / "BALDUR.GAM").read_bytes())

            # P1 #2: I/O error (nil, "I/O error", 5) from f:read("*a") must abort RequestCheckpoint.
            pr_eq["_loadedWorldSeq"] = 2
            pr_eq["_loadedWorldToken"] = "<CEBGTOK:run-r7-eq#2#7>"
            pr_eq["activeSnapshotSeq"] = 2
            pr_eq["committedCheckpointToken"] = "<CEBGTOK:run-r7-eq#2#7>"
            irn.ResetSession()
            irn.SyncOnLoad(pr_eq)
            lr.execute("""
            local _orig_open = io.open
            local _fail_read_once = true
            _G._r7_io_err_hit = false
            io.open = function(p, m)
                local f = _orig_open(p, m)
                if f and _fail_read_once and tostring(p):lower():find("baldur.sav", 1, true) then
                    _fail_read_once = false
                    _G._r7_io_err_hit = true
                    return {
                        read = function() return nil, "I/O error", 5 end,
                        close = function() f:close() end,
                    }
                end
                return f
            end
            """)
            self.assertFalse(irn.RequestCheckpoint(pr_eq, "interval", 1, "BG2600"))
            self.assertTrue(lr.eval("_G._r7_io_err_hit"))

            # P1 #3: Clean expected GAM in primary slot + pre-existing secondary SAV rejected.
            irn.ResetSession()
            pr_xs = lr.table_from({"runId": "run-r7-xs", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn.SyncOnLoad(pr_xs)
            sec_sav = _sav7(b"secondary-preexisting")
            (s1 / "BALDUR.GAM").write_bytes(_gam7(10)); (s1 / "BALDUR.SAV").write_bytes(_sav7(b"primary-old"))
            (s2 / "BALDUR.GAM").write_bytes(_gam7(12)); (s2 / "BALDUR.SAV").write_bytes(sec_sav)
            self.assertTrue(irn.RequestCheckpoint(pr_xs, "interval", 1, "BG2600"))
            tok_xs = str(pr_xs["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam7(30, tok_xs.encode("ascii")))
            (s1 / "BALDUR.SAV").write_bytes(sec_sav)
            tick7[0] += 10
            irn._pollPendingCheckpoint(pr_xs, False)
            self.assertEqual(1, irn.LoadJournal("run-r7-xs")[0]["activeSnapshotSeq"])
            self.assertIsNotNone(irn["_state"]["pendingCheckpoint"])

            # P1 #4: Pure-Lua RFC 1950 + RFC 1951 inflate rejects header-only, BTYPE=3, CINFO=8, bad Adler, bad uncLen, trailing bytes.
            for lvl in (0, 1, 6, 9):
                payload = (b"BALDUR_ARE_TEST_DATA_" * 40) + bytes([lvl])
                self.assertTrue(irn._validateSavBytes(_sav7(payload, level=lvl)))
            self.assertTrue(irn._validateSavBytes(_sav7(b"")))
            self.assertFalse(irn._validateSavBytes(_sav7(b"", unc_len=0, cmp_bytes=bytes.fromhex("789c00000001"))))
            self.assertFalse(irn._validateSavBytes(_sav7(b"", unc_len=0, cmp_bytes=bytes.fromhex("789c070000000001"))))
            self.assertFalse(irn._validateSavBytes(_sav7(b"", unc_len=0, cmp_bytes=bytes.fromhex("881c030000000001"))))
            good_z = zlib.compress(b"hello world")
            self.assertFalse(irn._validateSavBytes(_sav7(b"hello world", unc_len=10, cmp_bytes=good_z)))
            self.assertFalse(irn._validateSavBytes(_sav7(b"hello world", cmp_bytes=good_z[:-1] + bytes([good_z[-1] ^ 1]))))
            self.assertFalse(irn._validateSavBytes(_sav7(b"hello world", cmp_bytes=good_z + b"\x00")))

            # P1 #5: Strict emittedCampaigns & flushedBatches validation rejects arrays, nulls, non-booleans, nested objects.
            jp_em = Path(irn.GetJournalPath("run-em"))
            for bad_ec in ("[null]", '["BG1"]', '{"BG1":null}', '{"BG1":false}', '{"BG1":1}', '{"BG1":{"x":null}}', "null"):
                raw_j = (
                    '{"schema":2,"runId":"run-em","ironman":1,"deaths":0,"emergencyReloads":0,'
                    '"consoleInterventions":0,"activeSnapshotSeq":0,"emittedCampaigns":' + bad_ec + '}'
                )
                jp_em.write_text(raw_j, encoding="utf-8")
                self.assertEqual("read_error", irn.LoadJournal("run-em")[1], bad_ec)
            jp_em.write_text(
                '{"schema":2,"runId":"run-em","ironman":1,"deaths":0,"emergencyReloads":0,'
                '"consoleInterventions":0,"activeSnapshotSeq":0,"emittedCampaigns":{},"flushedBatches":{"b":1.5}}',
                encoding="utf-8",
            )
            self.assertEqual("read_error", irn.LoadJournal("run-em")[1])
            jp_em.write_text(
                '{"schema":2,"runId":"run-em","ironman":1,"deaths":0,"emergencyReloads":0,'
                '"consoleInterventions":0,"activeSnapshotSeq":0,"emittedCampaigns":{}}',
                encoding="utf-8",
            )
            j_ok, st_ok = irn.LoadJournal("run-em")
            self.assertEqual("ok", st_ok)
            self.assertTrue(irn.SaveJournal(j_ok))
            self.assertEqual("ok", irn.LoadJournal("run-em")[1])

            # Counter P2 #2: Pre-death reload after failed death write settles at 1 (never 3).
            irn.ResetSession()
            pr_pd = lr.table_from({"runId": "run-pd7", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn.SyncOnLoad(pr_pd)
            w_ok[0] = False
            irn.UpdateCounters(pr_pd, lr.table_from({"deaths": 1}))
            self.assertEqual(1, pr_pd["deaths"])
            irn.ResetSession()
            pr_pd_reload = lr.table_from({"runId": "run-pd7", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn.SyncOnLoad(pr_pd_reload)
            self.assertEqual(1, pr_pd_reload["deaths"])
            w_ok[0] = True
            now7[0] += 10; tick7[0] += 100
            irn.OnTick(pr_pd_reload, False, False, 1, "BG2600")
            self.assertEqual(1, irn.LoadJournal("run-pd7")[0]["deaths"])
            self.assertEqual(1, pr_pd_reload["deaths"])

            # Counter P2 #4: Denied writes across 15 consecutive ticks perform at most 1 attempt & 1 mkdir, recovering at +75 ticks.
            irn.ResetSession()
            pr_bo = lr.table_from({"runId": "run-bo7", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn.SyncOnLoad(pr_bo)
            irn.OnTick(pr_bo, True, False, 1, "BG2600")
            irn.ResetSession()
            pr_bo2 = lr.table_from({"runId": "run-bo7", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            w_ok[0] = False
            write_calls[0] = 0
            mkdir_calls[0] = 0
            for t in range(15):
                tick7[0] += 1
                irn.OnTick(pr_bo2, True, False, 1, "BG2600")
            self.assertEqual(0, write_calls[0])
            self.assertEqual(1, mkdir_calls[0])
            w_ok[0] = True
            tick7[0] += 80
            irn.OnTick(pr_bo2, True, False, 1, "BG2600")
            self.assertEqual(1, irn.LoadJournal("run-bo7")[0]["emergencyReloads"])
            # Also verify when mkdir succeeds but journal write fails across 15 consecutive ticks -> 1 write attempt & 1 mkdir.
            irn.ResetSession()
            pr_bo3 = lr.table_from({"runId": "run-bo7b", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn.SyncOnLoad(pr_bo3)
            irn.OnTick(pr_bo3, True, False, 1, "BG2600")
            irn.ResetSession()
            pr_bo4 = lr.table_from({"runId": "run-bo7b", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            gg["_py_mk7"] = lambda d: (mkdir_calls.__setitem__(0, mkdir_calls[0] + 1), Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
            w_ok[0] = False
            write_calls[0] = 0
            mkdir_calls[0] = 0
            for t in range(15):
                tick7[0] += 1
                irn.OnTick(pr_bo4, True, False, 1, "BG2600")
            self.assertEqual(1, write_calls[0])
            self.assertEqual(1, mkdir_calls[0])
            w_ok[0] = True
            tick7[0] += 80
            irn.OnTick(pr_bo4, True, False, 1, "BG2600")
            self.assertEqual(1, irn.LoadJournal("run-bo7b")[0]["emergencyReloads"])

        # Counter P2 #1: Pre-tick EmitCurrent() on rolled-back save charges 1 reload (never Unbroken).
        env_rb = _make_runtime()
        chm_rb, crt_rb, irn_rb = env_rb["chm"], env_rb["crt"], env_rb["irn"]
        pr_rb = chm_rb.ApplyPendingRunSelection(env_rb["run"].SelectPreset(1, 2))
        pr_rb["ironman"] = 1
        irn_rb.SyncOnLoad(pr_rb)
        jp_rb = irn_rb.GetJournalPath(pr_rb["runId"])
        d_rb = json.loads(env_rb["files"][jp_rb])
        d_rb["activeSnapshotSeq"] = 5
        d_rb["lastIssuedNonce"] = max(int(d_rb.get("lastIssuedNonce", 0)), 1)
        d_rb["committedToken"] = f"<CEBGTOK:{pr_rb['runId']}#5#1>"
        env_rb["files"][jp_rb] = json.dumps(d_rb)
        exp_rb, imp_rb = env_rb["marshal"]["CEBG_RunProfile"]
        saved_rb = exp_rb(env_rb["p0"])
        irn_rb.ResetSession()
        chm_rb["_state"]["profile"] = None
        chm_rb["_state"]["marshalledProfile"] = None
        imp_rb(env_rb["p0"], saved_rb)
        cert_rb, err_rb = crt_rb.EmitCurrent()
        self.assertIsNone(cert_rb)
        self.assertEqual("journal_unavailable", err_rb)
        self.assertEqual(1, irn_rb.LoadJournal(pr_rb["runId"])[0]["emergencyReloads"])
        # After recovery commits a new checkpoint (seq 6), EmitCurrent succeeds with emergencyReloads=1 and unbroken=False.
        p_rb_cur = chm_rb.GetRunProfile()
        self.assertTrue(irn_rb.RequestCheckpoint(p_rb_cur, "interval", 1, "BG2600"))
        cert_rb2 = crt_rb.EmitCurrent()
        self.assertIsNotNone(cert_rb2)
        self.assertEqual(1, cert_rb2["emergencyReloads"])
        self.assertFalse(cert_rb2["unbroken"])

        # Counter P2 #3: Exported dirty save loaded twice keeps consoleInterventions at 1; sequential save2 advances to 2.
        env_b = _make_runtime()
        chm_b, irn_b = env_b["chm"], env_b["irn"]
        pr_b = chm_b.ApplyPendingRunSelection(env_b["run"].SelectPreset(1, 2))
        pr_b["ironman"] = 1
        irn_b.SyncOnLoad(pr_b)
        jp_b = irn_b.GetJournalPath(pr_b["runId"])
        good_b = env_b["files"][jp_b]
        env_b["files"][jp_b] = '{"deaths":,}'
        irn_b.UpdateCounters(pr_b, env_b["lua"].table_from({"consoleInterventions": 1}))
        exp_b, imp_b = env_b["marshal"]["CEBG_RunProfile"]
        save1 = exp_b(env_b["p0"])
        self.assertTrue(bool(save1["u_id"]))
        irn_b.UpdateCounters(pr_b, env_b["lua"].table_from({"consoleInterventions": 1}))
        save2 = exp_b(env_b["p0"])
        self.assertTrue(bool(save2["u_batches"]))
        self.assertIn(save1["u_id"], save2["u_batches"])
        self.assertEqual(2, save2["u_console"])
        # Load save1 twice in fresh processes (no in-memory _quarantineDeltas left from save2) -> stays 1!
        env_b["files"][jp_b] = good_b
        for _ in range(2):
            irn_b.ResetSession()
            irn_b["_quarantineDeltas"] = env_b["lua"].table()
            chm_b["_state"]["profile"] = None
            chm_b["_state"]["marshalledProfile"] = None
            imp_b(env_b["p0"], save1)
            pb_re = chm_b.GetRunProfile()
            irn_b.SyncOnLoad(pb_re)
            self.assertEqual(1, irn_b.LoadJournal(pb_re["runId"])[0]["consoleInterventions"])
            self.assertEqual(1, pb_re["consoleInterventions"])
        # Load save2 -> advances cleanly to 2!
        irn_b.ResetSession()
        irn_b["_quarantineDeltas"] = env_b["lua"].table()
        chm_b["_state"]["profile"] = None
        chm_b["_state"]["marshalledProfile"] = None
        imp_b(env_b["p0"], save2)
        pb_re2 = chm_b.GetRunProfile()
        irn_b.SyncOnLoad(pb_re2)
        self.assertEqual(2, irn_b.LoadJournal(pb_re2["runId"])[0]["consoleInterventions"])

        # Cert P2 #5: BuildCertificateData & EmitCurrent read deaths from single verified snapshot.
        env_c = _make_runtime()
        chm_c, crt_c, irn_c = env_c["chm"], env_c["crt"], env_c["irn"]
        pr_c = chm_c.ApplyPendingRunSelection(env_c["run"].SelectPreset(1, 2))
        pr_c["ironman"] = 1
        irn_c.SyncOnLoad(pr_c)
        jp_c = irn_c.GetJournalPath(pr_c["runId"])
        reads_c = [0]
        orig_r_c = irn_c["_readOverride"]
        def _advance_on_read(p):
            if str(p) == jp_c:
                reads_c[0] += 1
                if reads_c[0] >= 2:
                    d = json.loads(env_c["files"][jp_c])
                    d["deaths"] = 2
                    env_c["files"][jp_c] = json.dumps(d)
            return orig_r_c(p)
        env_c["g"]["_py_adv_r"] = _advance_on_read
        env_c["lua"].execute("CBRIRN._readOverride = function(p) return _py_adv_r(p) end")
        cert_c = crt_c.EmitCurrent()
        self.assertIsNotNone(cert_c)
        self.assertEqual(pr_c["deaths"], cert_c["deaths"])
        if cert_c["deaths"] > 0:
            self.assertFalse(cert_c["unbroken"])

        # Cert P2 #6: Mid-session m_characters = nil with dead Imoen in portrait 0 charges 0 deaths.
        env_m = _make_runtime()
        chm_m, crt_m, irn_m = env_m["chm"], env_m["crt"], env_m["irn"]
        pr_m = chm_m.ApplyPendingRunSelection(env_m["run"].SelectPreset(1, 2))
        pr_m["ironman"] = 1
        irn_m.SyncOnLoad(pr_m)
        self.assertIsNotNone(chm_m._getStrictPlayer1())  # establishes sawCharactersApi=true
        dead_imoen = _SpriteObj(88, "Imoen", state=0xFC0)
        env_m["sprites_by_id"][88] = dead_imoen
        env_m["portraits"][0] = dead_imoen
        env_m["lua"].execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = nil")
        chm_m.OnTick()
        self.assertEqual(0, pr_m["deaths"])
        cm, em = crt_m.EmitCurrent()
        self.assertIsNone(cm)
        self.assertEqual("profile_unresolved", em)

    def test_rereview8_all_p1_p2_invariants(self):
        import shutil
        import struct
        import tempfile
        import zlib
        from pathlib import Path

        def _gam8(wt, extra=b""):
            return _make_valid_gam(wt, extra)

        def _sav8(payload, unc_len=None, cmp_bytes=None):
            name = b"BALDUR.ARE\x00"
            body = zlib.compress(payload) if cmp_bytes is None else cmp_bytes
            ul = len(payload) if unc_len is None else unc_len
            return b"SAV V1.0" + struct.pack("<I", len(name)) + name + struct.pack("<II", ul, len(body)) + body

        # P1 #3 + P2 #4 + generic {} round-trip
        lr = LuaRuntime(unpack_returned_tuples=True)
        lr.execute((ROOT / "chriz-bg-rebalance" / "lua" / "CBRIRN.lua").read_text(encoding="utf-8"))
        irn = lr.globals()["CBRIRN"]
        self.assertEqual("{}", irn.EncodeJson(irn.DecodeJson("{}")))
        for bad_hex in (
            "789c05c0810000000000207feb0200000001",
            "789c05c081000000004080ff6b0000000001",
            "789c05c1810000000080207feb1e00000001",
            "789c05c1810000000080207feb0600000001",
        ):
            self.assertFalse(irn._validateSavBytes(_sav8(b"", unc_len=0, cmp_bytes=bytes.fromhex(bad_hex))), bad_hex)
        # Truncated dynamic Huffman header (hlitRaw nil) returns false instead of throwing.
        self.assertFalse(irn._validateSavBytes(_sav8(b"x", unc_len=1, cmp_bytes=bytes.fromhex("789c9a00104000010a00000001"))))

        # P1 #4: Duplicate JSON keys rejected.
        for bad_json in (
            '{"schema":2,"runId":"r","ironman":1,"deaths":2,"deaths":0,"emergencyReloads":0,"consoleInterventions":0,"activeSnapshotSeq":0}',
            '{"schema":2,"runId":"r","ironman":1,"deaths":0,"emergencyReloads":0,"consoleInterventions":0,"activeSnapshotSeq":0,"emittedCampaigns":[null],"emittedCampaigns":{}}',
            '{"schema":2,"runId":"r","ironman":1,"deaths":0,"emergencyReloads":0,"consoleInterventions":0,"activeSnapshotSeq":0,"emittedCampaigns":{"BG1":false,"BG1":true}}',
            '{"schema":2,"runId":"r","ironman":1,"deaths":0,"emergencyReloads":0,"consoleInterventions":0,"activeSnapshotSeq":0,"flushedBatches":{"b":true,"b":1}}',
        ):
            self.assertIsNone(irn.DecodeJson(bad_json), bad_json)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "save").mkdir(parents=True, exist_ok=True)
            s1 = root / "save" / "000000001--Quick-Save"
            s2 = root / "save" / "000000001--Quick-Save-2"
            s1.mkdir(); s2.mkdir()
            now8, tick8, w_ok = [2000], [100], [True]
            mk_n, wr_n = [0], [0]
            gg = lr.globals()
            gg["_py_now8"] = lambda: now8[0]
            gg["_py_tick8"] = lambda: tick8[0]
            gg["_py_ex8"] = lambda p: Path(str(p)).is_file()
            gg["_py_de8"] = lambda d: Path(str(d)).is_dir()
            gg["_py_ls8"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table()
            gg["_py_mk8"] = lambda d: (mk_n.__setitem__(0, mk_n[0] + 1), Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
            gg["_py_cp8"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
            gg["_py_mv8"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
            gg["_py_rm8"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
            def _w8(p, c):
                wr_n[0] += 1
                if not w_ok[0]: return False
                pp = Path(str(p)); pp.parent.mkdir(parents=True, exist_ok=True)
                pp.write_bytes(c.encode("utf-8") if isinstance(c, str) else bytes(c))
                return True
            gg["_py_w8"] = _w8
            irn["_profileRootOverride"] = str(root)
            lr.execute("""
            CBRCHM = { _getWorldTick = function() return _py_tick8() end, _getPlayer1 = function() return nil end, _notify = function() end }
            worldScreen = { OnQuickSaveButtonClick = function() return true end }
            CBRIRN._clockOverride = function() return _py_now8() end
            CBRIRN._fileExistsOverride = function(p) return _py_ex8(p) end
            CBRIRN._dirExistsOverride = function(d) return _py_de8(d) end
            CBRIRN._listDirOverride = function(d) return _py_ls8(d) end
            CBRIRN._mkdirOverride = function(d) return _py_mk8(d) end
            CBRIRN._copyDirOverride = function(s, d) return _py_cp8(s, d) end
            CBRIRN._moveDirOverride = function(s, d) return _py_mv8(s, d) end
            CBRIRN._removeDirOverride = function(d) return _py_rm8(d) end
            CBRIRN._writeOverride = function(p, c) return _py_w8(p, c) end
            """)

            # P1 #1: Rollback race right before SaveJournal reads disk must NOT clobber #5#7> or #2#7> backup.
            (s1 / "BALDUR.GAM").write_bytes(_gam8(10)); (s1 / "BALDUR.SAV").write_bytes(_sav8(b"s1-a"))
            (s2 / "BALDUR.GAM").write_bytes(_gam8(11)); (s2 / "BALDUR.SAV").write_bytes(_sav8(b"s2-a"))
            pr = lr.table_from({"runId": "run-r8", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn.SyncOnLoad(pr)
            jp = Path(irn.GetJournalPath("run-r8"))
            cur_bk = Path(irn.GetRunBackupRoot("run-r8")) / "interval-cur"
            cur_bk.mkdir(parents=True, exist_ok=True)
            (cur_bk / "BALDUR.GAM").write_bytes(_gam8(1)); (cur_bk / "BALDUR.SAV").write_bytes(_sav8(b"seq1"))
            self.assertTrue(irn.RequestCheckpoint(pr, "interval", 1, "BG2600"))
            tok = str(pr["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam8(20, tok.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav8(b"seq2"))
            win_gam = _gam8(99, b"<CEBGTOK:run-r8#5#7>")
            win_sav = _sav8(b"winner-5")
            orig_sj = irn["SaveJournal"]
            injected = [False]
            def _race_sj(j, nc=None, ar=None, eps=None, dae=None):
                if eps is not None and not injected[0]:
                    injected[0] = True
                    (cur_bk / "BALDUR.GAM").write_bytes(win_gam)
                    (cur_bk / "BALDUR.SAV").write_bytes(win_sav)
                    d = json.loads(jp.read_text(encoding="utf-8"))
                    d.update({"activeSnapshotSeq": 5, "lastIssuedNonce": 7, "committedToken": "<CEBGTOK:run-r8#5#7>"})
                    jp.write_text(json.dumps(d), encoding="utf-8")
                return orig_sj(j, nc, ar, eps, dae)
            gg["_py_race_sj"] = _race_sj
            lr.execute("CBRIRN.SaveJournal = function(j, nc, ar, eps, dae) return _py_race_sj(j, nc, ar, eps, dae) end")
            tick8[0] += 10
            irn._pollPendingCheckpoint(pr, False)
            self.assertEqual(5, irn.LoadJournal("run-r8")[0]["activeSnapshotSeq"])
            self.assertEqual(win_gam, (cur_bk / "BALDUR.GAM").read_bytes())
            self.assertEqual(win_sav, (cur_bk / "BALDUR.SAV").read_bytes())
            irn["SaveJournal"] = orig_sj

            # Also test interleaving #2: competitor wins journal + cur BEFORE we swap cur->prev and our #2#3> into cur.
            # Because cur still carries our #2#3> when seq_conflict fires, rollback MUST restore competitor #5#7> from prev!
            irn.ResetSession()
            pr_r8b = lr.table_from({"runId": "run-r8b", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn.SyncOnLoad(pr_r8b)
            jp_r8b = Path(irn.GetJournalPath("run-r8b"))
            cur_b = Path(irn.GetRunBackupRoot("run-r8b")) / "interval-cur"
            cur_b.mkdir(parents=True, exist_ok=True)
            (cur_b / "BALDUR.GAM").write_bytes(win_gam.replace(b"run-r8#", b"run-r8b#"))
            (cur_b / "BALDUR.SAV").write_bytes(win_sav)
            (s1 / "BALDUR.GAM").write_bytes(_gam8(10)); (s1 / "BALDUR.SAV").write_bytes(_sav8(b"b-a"))
            self.assertTrue(irn.RequestCheckpoint(pr_r8b, "interval", 1, "BG2600"))
            tok_b = str(pr_r8b["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam8(30, tok_b.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav8(b"b-seq2"))
            win_gam_b = win_gam.replace(b"run-r8#", b"run-r8b#")
            injected_b = [False]
            def _race_sj_b(j, nc=None, ar=None, eps=None, dae=None):
                if eps is not None and not injected_b[0]:
                    injected_b[0] = True
                    d = json.loads(jp_r8b.read_text(encoding="utf-8"))
                    d.update({"activeSnapshotSeq": 5, "lastIssuedNonce": 7, "committedToken": "<CEBGTOK:run-r8b#5#7>"})
                    jp_r8b.write_text(json.dumps(d), encoding="utf-8")
                return orig_sj(j, nc, ar, eps, dae)
            gg["_py_race_sj_b"] = _race_sj_b
            lr.execute("CBRIRN.SaveJournal = function(j, nc, ar, eps, dae) return _py_race_sj_b(j, nc, ar, eps, dae) end")
            tick8[0] += 10
            irn._pollPendingCheckpoint(pr_r8b, False)
            self.assertEqual(5, irn.LoadJournal("run-r8b")[0]["activeSnapshotSeq"])
            self.assertEqual(win_gam_b, (cur_b / "BALDUR.GAM").read_bytes())
            self.assertEqual(win_sav, (cur_b / "BALDUR.SAV").read_bytes())
            irn["SaveJournal"] = orig_sj

            # VerifyStorageWritable must not downgrade equal-seq #2#7> back to #2#3>.
            irn.ResetSession()
            pr_eq = lr.table_from({"runId": "run-r8-eq", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 2})
            irn.SyncOnLoad(pr_eq)
            jp_eq = Path(irn.GetJournalPath("run-r8-eq"))
            deq = json.loads(jp_eq.read_text(encoding="utf-8"))
            deq["lastIssuedNonce"] = 7
            deq["committedToken"] = "<CEBGTOK:run-r8-eq#2#3>"
            jp_eq.write_text(json.dumps(deq), encoding="utf-8")
            irn.LoadJournal("run-r8-eq")
            irn["_state"]["journal"] = irn.LoadJournal("run-r8-eq")[0]
            deq["committedToken"] = "<CEBGTOK:run-r8-eq#2#7>"
            jp_eq.write_text(json.dumps(deq), encoding="utf-8")
            self.assertTrue(irn.VerifyStorageWritable(pr_eq))
            self.assertEqual("<CEBGTOK:run-r8-eq#2#7>", irn.LoadJournal("run-r8-eq")[0]["committedToken"])

            # P1 #2: Failed primary GAM read during initial token scan aborts poll (does not commit untagged secondary).
            irn.ResetSession()
            pr_t = lr.table_from({"runId": "run-r8-tok", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn.SyncOnLoad(pr_t)
            (s1 / "BALDUR.GAM").write_bytes(_gam8(10)); (s1 / "BALDUR.SAV").write_bytes(_sav8(b"p-orig"))
            (s2 / "BALDUR.GAM").write_bytes(_gam8(11)); (s2 / "BALDUR.SAV").write_bytes(_sav8(b"s-orig"))
            self.assertTrue(irn.RequestCheckpoint(pr_t, "interval", 1, "BG2600"))
            tok_t = str(pr_t["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam8(20, tok_t.encode("ascii")))
            (s2 / "BALDUR.GAM").write_bytes(_gam8(25)); (s2 / "BALDUR.SAV").write_bytes(_sav8(b"s-untagged-new"))
            lr.execute(r"""
            local _orig_open = io.open
            local _fail_once = true
            io.open = function(p, m)
                local f = _orig_open(p, m)
                if f and _fail_once and tostring(p):lower():find("quick-save\\", 1, true) and tostring(p):lower():find("baldur.gam", 1, true) then
                    _fail_once = false
                    return { read = function() return nil, "I/O error", 5 end, close = function() f:close() end }
                end
                return f
            end
            """)
            tick8[0] += 10
            irn._pollPendingCheckpoint(pr_t, False)
            self.assertEqual(1, irn.LoadJournal("run-r8-tok")[0]["activeSnapshotSeq"])
            self.assertIsNotNone(irn["_state"]["pendingCheckpoint"])

            # Counter P2 #1: Die -> deny write -> reload pre-death save -> alive -> die again -> recover => 2 deaths!
            irn.ResetSession()
            pr_d1 = lr.table_from({"runId": "run-r8-2d", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn.SyncOnLoad(pr_d1)
            w_ok[0] = False
            irn.UpdateCounters(pr_d1, lr.table_from({"deaths": 1}))
            irn.ResetSession()
            pr_d2 = lr.table_from({"runId": "run-r8-2d", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn.OnTick(pr_d2, False, False, 1, "BG2600")
            irn.OnTick(pr_d2, False, True, 1, "BG2600")
            w_ok[0] = True
            now8[0] += 10; tick8[0] += 80
            irn.OnTick(pr_d2, False, False, 1, "BG2600")
            self.assertEqual(2, pr_d2["deaths"])
            self.assertEqual(2, irn.LoadJournal("run-r8-2d")[0]["deaths"])

            # Counter P2 #2: Load seq-1 save against seq-5 journal TWICE under denied writes -> 2 reloads!
            irn.ResetSession()
            pr_rl0 = lr.table_from({"runId": "run-r8-2r", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 5})
            irn.SyncOnLoad(pr_rl0)
            w_ok[0] = False
            for _ in range(2):
                irn.ResetSession()
                pr_rl = lr.table_from({"runId": "run-r8-2r", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
                irn.SyncOnLoad(pr_rl)
            w_ok[0] = True
            now8[0] += 10; tick8[0] += 80
            irn.OnTick(pr_rl, False, False, 1, "BG2600")
            self.assertEqual(2, irn.LoadJournal("run-r8-2r")[0]["emergencyReloads"])

            # Counter P2 #3: Enter combat after clean sync under denied writes -> exactly 1 write & 1 mkdir across 15 ticks!
            irn.ResetSession()
            pr_cb = lr.table_from({"runId": "run-r8-cb", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn.SyncOnLoad(pr_cb)
            w_ok[0] = False
            wr_n[0] = 0; mk_n[0] = 0
            for _ in range(15):
                tick8[0] += 1
                irn.OnTick(pr_cb, True, False, 1, "BG2600")
            self.assertEqual(1, wr_n[0])
            self.assertEqual(1, mk_n[0])
            w_ok[0] = True

        # Cert P2 #5 & #6: Export while m_characters=nil uses knownPlayer1Id; fresh load with m_characters=nil keeps candidate & charges 0 deaths.
        env_ex = _make_runtime()
        chm_ex, crt_ex, irn_ex = env_ex["chm"], env_ex["crt"], env_ex["irn"]
        pr_ex = chm_ex.ApplyPendingRunSelection(env_ex["run"].SelectPreset(1, 2))
        pr_ex["ironman"] = 1
        irn_ex.SyncOnLoad(pr_ex)
        self.assertIsNotNone(chm_ex._getStrictPlayer1())
        dead_imoen = _SpriteObj(99, "Imoen", state=0xFC0)
        env_ex["sprites_by_id"][99] = dead_imoen
        env_ex["portraits"][0] = dead_imoen
        env_ex["lua"].execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = nil")
        exp_ex, imp_ex = env_ex["marshal"]["CEBG_RunProfile"]
        exported_ex = exp_ex(env_ex["p0"])
        self.assertEqual(pr_ex["runId"], exported_ex["runId"])
        # Fresh load via OnGameDestroyed while m_characters is still nil & dead Imoen sits in portrait 0.
        chm_ex.OnGameDestroyed()
        imp_ex(env_ex["p0"], exported_ex)
        chm_ex.OnTick()
        cm_ex, em_ex = crt_ex.EmitCurrent()
        self.assertIsNone(cm_ex)
        self.assertEqual("profile_unresolved", em_ex)
        # Restore m_characters -> Hero's Ironman profile recovers with 0 deaths!
        env_ex["lua"].execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = { get = function(self, i) return _py_getCharId(i) end }")
        rec_p = chm_ex.GetRunProfile()
        self.assertEqual(pr_ex["runId"], rec_p["runId"])
        self.assertEqual(1, rec_p["ironman"])
        self.assertEqual(0, rec_p["deaths"])

        # Also test brand-new process (sawCharactersApi=false) with dead Imoen in portrait 0 & m_characters=nil on import.
        env_fp = _make_runtime()
        chm_fp, crt_fp = env_fp["chm"], env_fp["crt"]
        dead_imoen_fp = _SpriteObj(105, "Imoen", state=0xFC0)
        env_fp["sprites_by_id"][105] = dead_imoen_fp
        env_fp["portraits"][0] = dead_imoen_fp
        env_fp["lua"].execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = nil")
        _, imp_fp = env_fp["marshal"]["CEBG_RunProfile"]
        imp_fp(env_fp["p0"], env_fp["lua"].table_from(dict(exported_ex.items())))
        self.assertEqual(1, len(chm_fp["_state"]["marshalCandidates"]))
        self.assertEqual("profile_unresolved", crt_fp.EmitCurrent()[1])
        env_fp["lua"].execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = { get = function(self, i) return _py_getCharId(i) end }")
        rec_fp = chm_fp.GetRunProfile()
        self.assertEqual(pr_ex["runId"], rec_fp["runId"])
        self.assertEqual(1, rec_fp["ironman"])
        self.assertEqual(0, rec_fp["deaths"])

    def test_rereview9_all_p1_p2_invariants(self):
        import shutil
        import struct
        import tempfile
        import zlib
        from pathlib import Path

        def _gam9(wt, extra=b""):
            return _make_valid_gam(wt, extra)

        def _sav9(payload):
            name = b"BALDUR.ARE\x00"
            body = zlib.compress(payload)
            return b"SAV V1.0" + struct.pack("<I", len(name)) + name + struct.pack("<II", len(payload), len(body)) + body

        # P2 #7: Unicode escape duplicates ("é" vs "\u00e9") rejected; surrogate pair decoded cleanly.
        lr_j = LuaRuntime(unpack_returned_tuples=True)
        lr_j.execute((ROOT / "chriz-bg-rebalance" / "lua" / "CBRIRN.lua").read_text(encoding="utf-8"))
        irn_j = lr_j.globals()["CBRIRN"]
        dup_u = (
            '{"schema":2,"runId":"run-u","ironman":1,"deaths":0,"emergencyReloads":0,'
            '"consoleInterventions":0,"activeSnapshotSeq":0,"flushedBatches":{"\u00e9":1,"\\u00e9":2}}'
        )
        self.assertIsNone(irn_j.DecodeJson(dup_u))
        self.assertEqual("\u00e9", irn_j.DecodeJson('"\\u00e9"'))
        self.assertEqual("\U0001f600", irn_j.DecodeJson('"\\uD83D\\uDE00"'))
        self.assertIsNone(irn_j.DecodeJson('"\\uD83D"'))
        # Verify LoadJournal also rejects duplicate unicode key in flushedBatches.
        with tempfile.TemporaryDirectory() as td_u:
            irn_j["_profileRootOverride"] = td_u
            jp_u = Path(irn_j.GetJournalPath("run-u"))
            jp_u.parent.mkdir(parents=True, exist_ok=True)
            jp_u.write_text(dup_u, encoding="utf-8")
            self.assertEqual("read_error", irn_j.LoadJournal("run-u")[1])

        # P1 #1: CAS conflict in WriteFileAtomic stops stale session A from reverting B's commit.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "save").mkdir(parents=True, exist_ok=True)
            s1 = root / "save" / "000000001--Quick-Save"
            s2 = root / "save" / "000000001--Quick-Save-2"
            s1.mkdir(); s2.mkdir()
            now9, tick9, w_ok = [3000], [100], [True]
            wr_n, mk_n = [0], [0]
            lr = LuaRuntime(unpack_returned_tuples=True)
            lr.execute((ROOT / "chriz-bg-rebalance" / "lua" / "CBRIRN.lua").read_text(encoding="utf-8"))
            irn = lr.globals()["CBRIRN"]
            gg = lr.globals()
            gg["_py_now9"] = lambda: now9[0]
            gg["_py_tick9"] = lambda: tick9[0]
            gg["_py_ex9"] = lambda p: Path(str(p)).is_file()
            gg["_py_de9"] = lambda d: Path(str(d)).is_dir()
            gg["_py_ls9"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table()
            gg["_py_mk9"] = lambda d: (mk_n.__setitem__(0, mk_n[0] + 1), Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
            gg["_py_cp9"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
            gg["_py_mv9"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
            gg["_py_rm9"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
            irn["_profileRootOverride"] = str(root)
            def _w9(p, c):
                wr_n[0] += 1
                if not w_ok[0]: return False
                pp = Path(str(p)); pp.parent.mkdir(parents=True, exist_ok=True)
                tmp = pp.with_name(pp.name + ".pytmp")
                tmp.write_bytes(c.encode("utf-8") if isinstance(c, str) else bytes(c))
                tmp.replace(pp)
                return True
            gg["_py_w9"] = _w9
            lr.execute("""
            CBRCHM = { _getWorldTick = function() return _py_tick9() end, _getPlayer1 = function() return nil end, _notify = function() end }
            worldScreen = { OnQuickSaveButtonClick = function() return true end }
            CBRIRN._clockOverride = function() return _py_now9() end
            CBRIRN._fileExistsOverride = function(p) return _py_ex9(p) end
            CBRIRN._dirExistsOverride = function(d) return _py_de9(d) end
            CBRIRN._listDirOverride = function(d) return _py_ls9(d) end
            CBRIRN._mkdirOverride = function(d) return _py_mk9(d) end
            CBRIRN._copyDirOverride = function(s, d) return _py_cp9(s, d) end
            CBRIRN._moveDirOverride = function(s, d) return _py_mv9(s, d) end
            CBRIRN._removeDirOverride = function(d) return _py_rm9(d) end
            CBRIRN._writeOverride = function(p, c) return _py_w9(p, c) end
            """)

            pr_cas = lr.table_from({"runId": "run-r9-cas", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn.SyncOnLoad(pr_cas)
            jp_cas = Path(irn.GetJournalPath("run-r9-cas"))
            cur_cas = Path(irn.GetRunBackupRoot("run-r9-cas")) / "interval-cur"
            cur_cas.mkdir(parents=True, exist_ok=True)
            (cur_cas / "BALDUR.GAM").write_bytes(_gam9(5, b"<CEBGTOK:run-r9-cas#1#1>"))
            (cur_cas / "BALDUR.SAV").write_bytes(_sav9(b"cas-1"))
            orig_wfa = irn["WriteFileAtomic"]
            raced_cas = [False]
            def _race_wfa(path, content, allowReplace=None, expectedPrevRaw=None):
                if str(path) == str(jp_cas) and not raced_cas[0]:
                    raced_cas[0] = True
                    d = json.loads(jp_cas.read_text(encoding="utf-8"))
                    d.update({"deaths": 1, "activeSnapshotSeq": 2, "lastIssuedNonce": 4, "committedToken": "<CEBGTOK:run-r9-cas#2#4>"})
                    jp_cas.write_text(json.dumps(d), encoding="utf-8")
                return orig_wfa(path, content, allowReplace, expectedPrevRaw)
            gg["_py_wfa9"] = _race_wfa
            lr.execute("CBRIRN.WriteFileAtomic = function(p, c, ar, er) return _py_wfa9(p, c, ar, er) end")
            stale_j = irn.LoadJournal("run-r9-cas")[0]
            stale_j["deaths"] = 0
            stale_j["activeSnapshotSeq"] = 2
            stale_j["lastIssuedNonce"] = 3
            stale_j["committedToken"] = "<CEBGTOK:run-r9-cas#2#3>"
            ok_cas, err_cas = irn.SaveJournal(stale_j, False, False, 1)
            self.assertFalse(ok_cas)
            self.assertEqual("seq_conflict", err_cas)
            after_cas = irn.LoadJournal("run-r9-cas")[0]
            self.assertEqual(1, after_cas["deaths"])
            self.assertEqual("<CEBGTOK:run-r9-cas#2#4>", after_cas["committedToken"])
            # Also VerifyStorageWritable retries monotonically instead of reverting #2#4> to #2#3>.
            raced_cas[0] = False
            self.assertTrue(irn.VerifyStorageWritable(pr_cas))
            after_v = irn.LoadJournal("run-r9-cas")[0]
            self.assertEqual(1, after_v["deaths"])
            self.assertEqual("<CEBGTOK:run-r9-cas#2#4>", after_v["committedToken"])
            irn["WriteFileAtomic"] = orig_wfa

            # P1 #2: Denied final journal read/write after B promotes backups never rolls back over B's backup or chapter.
            irn.ResetSession()
            pr_own = lr.table_from({"runId": "run-r9-own", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn.SyncOnLoad(pr_own)
            (s1 / "BALDUR.GAM").write_bytes(_gam9(10)); (s1 / "BALDUR.SAV").write_bytes(_sav9(b"own-init"))
            self.assertTrue(irn.RequestCheckpoint(pr_own, "chapter", 2, "BG2600"))
            tok_own = str(pr_own["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam9(20, tok_own.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav9(b"own-a"))
            broot_own = Path(irn.GetRunBackupRoot("run-r9-own"))
            cur_own = broot_own / "interval-cur"
            ch_own = broot_own / "chapter-02"
            b_gam = _gam9(99, b"<CEBGTOK:run-r9-own#5#9>")
            b_sav = _sav9(b"own-b-winner")
            orig_sj = irn["SaveJournal"]
            def _b_wins_and_deny(j, nc=None, ar=None, eps=None, dae=None):
                if eps is not None:
                    cur_own.mkdir(parents=True, exist_ok=True)
                    (cur_own / "BALDUR.GAM").write_bytes(b_gam)
                    (cur_own / "BALDUR.SAV").write_bytes(b_sav)
                    ch_own.mkdir(parents=True, exist_ok=True)
                    (ch_own / "BALDUR.GAM").write_bytes(b_gam)
                    (ch_own / "BALDUR.SAV").write_bytes(b_sav)
                    return False  # Simulate denied read/write (NOT seq_conflict!)
                return orig_sj(j, nc, ar, eps, dae)
            gg["_py_b_own"] = _b_wins_and_deny
            lr.execute("CBRIRN.SaveJournal = function(j, nc, ar, eps, dae) return _py_b_own(j, nc, ar, eps, dae) end")
            tick9[0] += 10
            irn._pollPendingCheckpoint(pr_own, False)
            self.assertEqual(b_gam, (cur_own / "BALDUR.GAM").read_bytes())
            self.assertEqual(b_sav, (cur_own / "BALDUR.SAV").read_bytes())
            self.assertEqual(b_gam, (ch_own / "BALDUR.GAM").read_bytes())
            irn["SaveJournal"] = orig_sj

            # P1 #3: Two independent sessions generate distinct staging/old directory tags (no shared staging collision).
            lr_b = LuaRuntime(unpack_returned_tuples=True)
            lr_b.execute((ROOT / "chriz-bg-rebalance" / "lua" / "CBRIRN.lua").read_text(encoding="utf-8"))
            irn_b = lr_b.globals()["CBRIRN"]
            irn_b["_profileRootOverride"] = str(root)
            seen_staging = []
            orig_mv = gg["_py_mv9"]
            def _rec_mv(s, d):
                seen_staging.append((str(s), str(d)))
                return orig_mv(s, d)
            gg["_py_mv9"] = _rec_mv
            irn.ResetSession()
            pr_st = lr.table_from({"runId": "run-r9-st", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn.SyncOnLoad(pr_st)
            (s1 / "BALDUR.GAM").write_bytes(_gam9(30)); (s1 / "BALDUR.SAV").write_bytes(_sav9(b"st-init"))
            self.assertTrue(irn.RequestCheckpoint(pr_st, "interval", 1, "BG2600"))
            tok_st = str(pr_st["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam9(40, tok_st.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav9(b"st-a"))
            tick9[0] += 10
            irn._pollPendingCheckpoint(pr_st, False)
            staging_names_a = [Path(s).name for s, _ in seen_staging if ".staging" in s]
            self.assertTrue(len(staging_names_a) >= 1)
            self.assertNotEqual("interval-cur.staging", staging_names_a[0])
            self.assertNotEqual(irn["_sessionSalt"], irn_b["_sessionSalt"])
            gg["_py_mv9"] = orig_mv

            # P1 #4: Late-written expected token inserted right after initial scan prevents untagged secondary commit.
            irn.ResetSession()
            pr_lt = lr.table_from({"runId": "run-r9-lt", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn.SyncOnLoad(pr_lt)
            (s1 / "BALDUR.GAM").write_bytes(_gam9(10)); (s1 / "BALDUR.SAV").write_bytes(_sav9(b"lt-p1-old"))
            (s2 / "BALDUR.GAM").write_bytes(_gam9(11)); (s2 / "BALDUR.SAV").write_bytes(_sav9(b"lt-s2-old"))
            self.assertTrue(irn.RequestCheckpoint(pr_lt, "interval", 1, "BG2600"))
            tok_lt = str(pr_lt["stagedCheckpointToken"])
            (s2 / "BALDUR.GAM").write_bytes(_gam9(25)); (s2 / "BALDUR.SAV").write_bytes(_sav9(b"lt-s2-new"))
            orig_ls = gg["_py_ls9"]
            inserted_tok = [False]
            def _ls_with_late_tok(d):
                res = orig_ls(d)
                return res
            orig_sig_gam_reads = [0]
            lr.execute(f"""
            local _orig_open = io.open
            local _gam_reads = 0
            io.open = function(p, m)
                if tostring(p):lower():find("quick-save\\\\", 1, true) and tostring(p):lower():find("baldur.gam", 1, true) then
                    _gam_reads = _gam_reads + 1
                    if _gam_reads == 2 then
                        local wf = _orig_open(p, "wb")
                        wf:write(_py_late_gam_bytes())
                        wf:close()
                    end
                end
                return _orig_open(p, m)
            end
            """)
            gg["_py_late_gam_bytes"] = lambda: _gam9(30, tok_lt.encode("ascii"))
            tick9[0] += 10
            irn._pollPendingCheckpoint(pr_lt, False)
            self.assertEqual(1, irn.LoadJournal("run-r9-lt")[0]["activeSnapshotSeq"])
            self.assertIsNotNone(irn["_state"]["pendingCheckpoint"])

            # P2 #1: Unreadable GAM for 93s expires pendingCheckpoint and unlocks manual saving.
            now9[0] += 93
            tick9[0] += 10
            lr.execute("""
            local _orig_open2 = io.open
            io.open = function(p, m)
                if tostring(p):lower():find("baldur.gam", 1, true) then
                    local f = _orig_open2(p, m)
                    if f then
                        return { read = function() return nil, "I/O error", 5 end, close = function() f:close() end }
                    end
                end
                return _orig_open2(p, m)
            end
            """)
            irn._pollPendingCheckpoint(pr_lt, False)
            self.assertIsNone(irn["_state"]["pendingCheckpoint"])
            self.assertIsNone(pr_lt["stagedCheckpointToken"])

            # P2 #4: Deny writes -> enter combat -> die on tick 3 => exactly 1 write and 1 mkdir across 15 ticks.
            irn.ResetSession()
            pr_p24 = lr.table_from({"runId": "run-r9-p24", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn.SyncOnLoad(pr_p24)
            w_ok[0] = False
            wr_n[0] = 0; mk_n[0] = 0
            for t in range(1, 16):
                tick9[0] += 1
                irn.OnTick(pr_p24, True, (t >= 3), 1, "BG2600")
            self.assertEqual(1, wr_n[0])
            self.assertEqual(1, mk_n[0])
            w_ok[0] = True
            irn["_writeOverride"] = None

        # P2 #2: Dirty save with 1 console event loaded twice, die once after each load => 2 deaths + 1 console!
        env_d = _make_runtime()
        chm_d, irn_d = env_d["chm"], env_d["irn"]
        pr_d = chm_d.ApplyPendingRunSelection(env_d["run"].SelectPreset(1, 2))
        pr_d["ironman"] = 1
        irn_d.SyncOnLoad(pr_d)
        jp_d = irn_d.GetJournalPath(pr_d["runId"])
        env_d["write_should_fail"][0] = True
        irn_d.UpdateCounters(pr_d, env_d["lua"].table_from({"consoleInterventions": 1}))
        exp_d, imp_d = env_d["marshal"]["CEBG_RunProfile"]
        dirty_save = dict(exp_d(env_d["p0"]).items())
        self.assertTrue(bool(dirty_save["u_batches"]))
        # Load dirty_save twice in fresh sessions (wiping quarantine between loads), die once in each.
        saved_deaths = []
        for _ in range(2):
            irn_d.ResetSession()
            irn_d["_quarantineDeltas"] = env_d["lua"].table()
            chm_d["_state"]["profile"] = None
            chm_d["_state"]["marshalledProfile"] = None
            imp_d(env_d["p0"], env_d["lua"].table_from(dirty_save))
            p_cur = chm_d.GetRunProfile()
            irn_d.UpdateCounters(p_cur, env_d["lua"].table_from({"deaths": 1}))
            saved_deaths.append(dict(exp_d(env_d["p0"]).items()))
        # Restore writes and load both death saves sequentially -> 2 deaths and 1 console!
        env_d["write_should_fail"][0] = False
        for sv in saved_deaths:
            irn_d.ResetSession()
            irn_d["_quarantineDeltas"] = env_d["lua"].table()
            chm_d["_state"]["profile"] = None
            chm_d["_state"]["marshalledProfile"] = None
            imp_d(env_d["p0"], env_d["lua"].table_from(sv))
            p_re = chm_d.GetRunProfile()
            irn_d.SyncOnLoad(p_re)
        final_d = irn_d.LoadJournal(pr_d["runId"])[0]
        self.assertEqual(2, final_d["deaths"])
        self.assertEqual(1, final_d["consoleInterventions"])

        # P2 #3: Deny writes, record 1 console event, reload clean save, export & reload again => 1 intervention (never 2).
        env_c3 = _make_runtime()
        chm_c3, irn_c3 = env_c3["chm"], env_c3["irn"]
        pr_c3 = chm_c3.ApplyPendingRunSelection(env_c3["run"].SelectPreset(1, 2))
        pr_c3["ironman"] = 1
        irn_c3.SyncOnLoad(pr_c3)
        exp_c3, imp_c3 = env_c3["marshal"]["CEBG_RunProfile"]
        clean_save = dict(exp_c3(env_c3["p0"]).items())
        env_c3["write_should_fail"][0] = True
        irn_c3.UpdateCounters(pr_c3, env_c3["lua"].table_from({"consoleInterventions": 1}))
        # Reload clean save while writes still denied -> adopts quarantine batch with exact batch ID.
        irn_c3.ResetSession()
        chm_c3["_state"]["profile"] = None
        chm_c3["_state"]["marshalledProfile"] = None
        imp_c3(env_c3["p0"], env_c3["lua"].table_from(clean_save))
        p_mid = chm_c3.GetRunProfile()
        irn_c3.SyncOnLoad(p_mid)
        reexported = dict(exp_c3(env_c3["p0"]).items())
        self.assertTrue(bool(reexported["u_batches"]))
        # Restore writes and reload re-exported save in fresh state -> 1 console intervention total!
        env_c3["write_should_fail"][0] = False
        irn_c3.ResetSession()
        irn_c3["_quarantineDeltas"] = env_c3["lua"].table()
        chm_c3["_state"]["profile"] = None
        chm_c3["_state"]["marshalledProfile"] = None
        imp_c3(env_c3["p0"], env_c3["lua"].table_from(reexported))
        p_fin = chm_c3.GetRunProfile()
        irn_c3.SyncOnLoad(p_fin)
        self.assertEqual(1, irn_c3.LoadJournal(pr_c3["runId"])[0]["consoleInterventions"])
        self.assertEqual(1, p_fin["consoleInterventions"])

        # P2 #5: Fresh process, dead Imoen in portrait 0, m_characters=nil: import Hero & immediately re-export Hero.
        env_p5 = _make_runtime()
        chm_p5 = env_p5["chm"]
        dead_i5 = _SpriteObj(105, "Imoen", state=0xFC0)
        env_p5["sprites_by_id"][105] = dead_i5
        env_p5["portraits"][0] = dead_i5
        env_p5["lua"].execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = nil")
        exp_p5, imp_p5 = env_p5["marshal"]["CEBG_RunProfile"]
        hero_saved = env_p5["lua"].table_from({
            "v": 2, "runId": "run-hero-p5", "tier": 1, "world": 2, "ironman": 1,
            "ddEligible": 0, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0,
            "activeSnapshotSeq": 3, "r_Enabled": 1,
        })
        imp_p5(env_p5["p0"], hero_saved)
        reexp_p5 = exp_p5(env_p5["p0"])
        self.assertEqual("run-hero-p5", reexp_p5["runId"])
        self.assertEqual(1, reexp_p5["ironman"])
        self.assertEqual(2, reexp_p5["v"])

        # P2 #6: Queue Hero & Imoen profiles in fresh process with m_characters=nil; tick with dead Imoen in portrait 0.
        env_p6 = _make_runtime()
        chm_p6, crt_p6 = env_p6["chm"], env_p6["crt"]
        dead_i6 = _SpriteObj(106, "Imoen", state=0xFC0)
        env_p6["sprites_by_id"][106] = dead_i6
        env_p6["portraits"][0] = dead_i6
        env_p6["lua"].execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = nil")
        _, imp_p6 = env_p6["marshal"]["CEBG_RunProfile"]
        imp_p6(env_p6["p0"], env_p6["lua"].table_from({"v": 2, "runId": "run-hero-p6", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "r_Enabled": 1}))
        imp_p6(dead_i6, env_p6["lua"].table_from({"v": 2, "runId": "run-imoen-p6", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "r_Enabled": 1}))
        self.assertEqual(2, len(chm_p6["_state"]["marshalCandidates"]))
        chm_p6.OnTick()
        self.assertEqual("profile_unresolved", crt_p6.EmitCurrent()[1])
        env_p6["lua"].execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = { get = function(self, i) return _py_getCharId(i) end }")
        rec_p6 = chm_p6.GetRunProfile()
        self.assertEqual("run-hero-p6", rec_p6["runId"])
        self.assertEqual(0, rec_p6["deaths"])

        # Copy-only mock hardening: incomplete interval-prev copy & stale interval-cur BALDUR.SAV both roll back cleanly.
        env_mk = _make_runtime()
        irn_mk, lua_mk = env_mk["irn"], env_mk["lua"]
        pr_mk = lua_mk.table_from({
            "runId": "run-mk", "ironman": 1, "deaths": 0, "emergencyReloads": 0,
            "consoleInterventions": 0, "activeSnapshotSeq": 0,
        })
        irn_mk.OnTick(pr_mk, False, False, 1, "BG2600")
        broot_mk = irn_mk.GetRunBackupRoot("run-mk")
        cur_gam_1 = env_mk["files"][broot_mk + "\\interval-cur\\BALDUR.GAM"]
        cur_sav_1 = env_mk["files"][broot_mk + "\\interval-cur\\BALDUR.SAV"]
        orig_copy_mk = env_mk["g"]["_py_copyDir"]
        # (a) Incomplete interval-prev copy (omits BALDUR.SAV).
        def _copy_incomplete_prev(s, d):
            res = orig_copy_mk(s, d)
            if str(d).endswith("\\interval-prev"):
                env_mk["files"].pop(str(d) + "\\BALDUR.SAV", None)
            return res
        env_mk["g"]["_py_copyDir"] = _copy_incomplete_prev
        self.assertFalse(irn_mk.RequestCheckpoint(pr_mk, "area", 1, "BG2700"))
        self.assertEqual(1, pr_mk["activeSnapshotSeq"])
        self.assertEqual(cur_gam_1, env_mk["files"][broot_mk + "\\interval-cur\\BALDUR.GAM"])
        self.assertEqual(cur_sav_1, env_mk["files"][broot_mk + "\\interval-cur\\BALDUR.SAV"])
        self.assertNotIn(broot_mk + "\\interval-prev\\BALDUR.GAM", env_mk["files"])
        # (b) Stale destination BALDUR.SAV left on interval-cur.
        stale_sav = _sav9(b"stale-dest-sav")
        def _copy_stale_cur(s, d):
            res = orig_copy_mk(s, d)
            if str(d).endswith("\\interval-cur") and not str(s).endswith(".bak"):
                env_mk["files"][str(d) + "\\BALDUR.SAV"] = stale_sav
            return res
        env_mk["g"]["_py_copyDir"] = _copy_stale_cur
        self.assertFalse(irn_mk.RequestCheckpoint(pr_mk, "area", 1, "BG2700"))
        self.assertEqual(1, pr_mk["activeSnapshotSeq"])
        self.assertEqual(cur_gam_1, env_mk["files"][broot_mk + "\\interval-cur\\BALDUR.GAM"])
        self.assertEqual(cur_sav_1, env_mk["files"][broot_mk + "\\interval-cur\\BALDUR.SAV"])
        # (c) Concurrent initial SaveJournal(j, true) CAS conflict merges monotonically.
        env_mk["g"]["_py_copyDir"] = orig_copy_mk
        env_mk["files"].pop(irn_mk.GetJournalPath("run-cas-init"), None)
        init_j = lua_mk.table_from({
            "schema": 2, "runId": "run-cas-init", "ironman": 1, "deaths": 0,
            "emergencyReloads": 0, "consoleInterventions": 1, "activeSnapshotSeq": 0,
            "emittedCampaigns": lua_mk.table(), "flushedBatches": lua_mk.table(),
        })
        orig_wfa_mk = irn_mk["WriteFileAtomic"]
        raced_init = [False]
        def _race_init_wfa(path, content, allowReplace=None, expectedPrevRaw=None):
            if str(path) == irn_mk.GetJournalPath("run-cas-init") and not raced_init[0]:
                raced_init[0] = True
                env_mk["files"][str(path)] = json.dumps({
                    "schema": 2, "runId": "run-cas-init", "ironman": 1, "deaths": 1,
                    "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0,
                    "emittedCampaigns": {}, "flushedBatches": {},
                })
            return orig_wfa_mk(path, content, allowReplace, expectedPrevRaw)
        env_mk["g"]["_py_wfa_mk"] = _race_init_wfa
        lua_mk.execute("CBRIRN.WriteFileAtomic = function(p, c, ar, er) return _py_wfa_mk(p, c, ar, er) end")
        self.assertTrue(irn_mk.SaveJournal(init_j, True))
        merged_init = irn_mk.LoadJournal("run-cas-init")[0]
        self.assertEqual(1, merged_init["deaths"])
        self.assertEqual(1, merged_init["consoleInterventions"])

    def test_rereview10_all_p1_p2_invariants(self):
        import shutil
        import struct
        import tempfile
        import zlib
        from pathlib import Path

        def _gam10(wt, extra=b""):
            return _make_valid_gam(wt, extra)

        def _sav10(payload):
            name = b"BALDUR.ARE\x00"
            body = zlib.compress(payload)
            return b"SAV V1.0" + struct.pack("<I", len(name)) + name + struct.pack("<II", len(payload), len(body)) + body

        # P1-05: Two fresh Lua runtimes calling CBRCHM._generateRunId() in the exact same second get distinct IDs.
        env_id1 = _make_runtime()
        env_id2 = _make_runtime()
        for e in (env_id1, env_id2):
            e["lua"].execute("os = os or {}; os.time = function() return 1700000000 end")
        rid1 = env_id1["chm"]._generateRunId()
        rid2 = env_id2["chm"]._generateRunId()
        self.assertNotEqual(rid1, rid2)
        self.assertTrue(rid1.startswith("run-1700000000-"))
        self.assertTrue(rid2.startswith("run-1700000000-"))

        # Shared filesystem-backed dual-session fixtures for P1-01, P1-02, P1-03, P1-04, P2-01, P2-03, P2-04.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "save").mkdir(parents=True, exist_ok=True)
            s1 = root / "save" / "000000001--Quick-Save"
            s1.mkdir()
            (s1 / "BALDUR.GAM").write_bytes(_gam10(10))
            (s1 / "BALDUR.SAV").write_bytes(_sav10(b"init-10"))
            now10, tick10 = [5000], [100]

            def _make_session():
                lr = LuaRuntime(unpack_returned_tuples=True)
                lr.execute((ROOT / "chriz-bg-rebalance" / "lua" / "CBRIRN.lua").read_text(encoding="utf-8"))
                irn = lr.globals()["CBRIRN"]
                gg = lr.globals()
                gg["_py_now10"] = lambda: now10[0]
                gg["_py_tick10"] = lambda: tick10[0]
                gg["_py_ex10"] = lambda p: Path(str(p)).is_file()
                gg["_py_de10"] = lambda d: Path(str(d)).is_dir()
                gg["_py_ls10"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table()
                gg["_py_mk10"] = lambda d: (Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
                gg["_py_cp10"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
                gg["_py_mv10"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
                gg["_py_rm10"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
                gg["_py_rmf10"] = lambda p: (Path(str(p)).unlink(missing_ok=True), True)[-1]
                def _w10(p, c):
                    pp = Path(str(p)); pp.parent.mkdir(parents=True, exist_ok=True)
                    tmp = pp.with_name(pp.name + ".pytmp")
                    tmp.write_bytes(c.encode("utf-8") if isinstance(c, str) else bytes(c))
                    tmp.replace(pp)
                    return True
                gg["_py_w10"] = _w10
                irn["_profileRootOverride"] = str(root)
                lr.execute("""
                CBRCHM = { _getWorldTick = function() return _py_tick10() end, _getPlayer1 = function() return nil end, _notify = function() end }
                worldScreen = { OnQuickSaveButtonClick = function() return true end }
                CBRIRN._clockOverride = function() return _py_now10() end
                CBRIRN._fileExistsOverride = function(p) return _py_ex10(p) end
                CBRIRN._dirExistsOverride = function(d) return _py_de10(d) end
                CBRIRN._listDirOverride = function(d) return _py_ls10(d) end
                CBRIRN._mkdirOverride = function(d) return _py_mk10(d) end
                CBRIRN._copyDirOverride = function(s, d) return _py_cp10(s, d) end
                CBRIRN._moveDirOverride = function(s, d) return _py_mv10(s, d) end
                CBRIRN._removeDirOverride = function(d) return _py_rm10(d) end
                CBRIRN._removeFileOverride = function(p) return _py_rmf10(p) end
                CBRIRN._writeOverride = function(p, c) return _py_w10(p, c) end
                """)
                return lr, irn, gg

            lr_a, irn_a, gg_a = _make_session()
            lr_b, irn_b, gg_b = _make_session()

            # P1-01 + P2-03: VerifyStorageWritable preserves B's seq 2, death 1, dirtyCombat 1 even if B commits during A's probe.
            pa = lr_a.table_from({"runId": "run-r10-cas", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            pb = lr_b.table_from({"runId": "run-r10-cas", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn_a.SyncOnLoad(pa)
            jp_10 = Path(irn_a.GetJournalPath("run-r10-cas"))
            orig_w_a = gg_a["_py_w10"]
            orig_wfa_a = irn_a["WriteFileAtomic"]
            lock_busy_seen = []
            def _try_b_during_a_lock(p, c):
                if str(p) == str(jp_10) and not lock_busy_seen:
                    # B trying to write via SaveJournal while A holds .lock_run-r10-cas must get lock_busy.
                    ok_b, err_b = irn_b.SaveJournal(pb)
                    lock_busy_seen.append((ok_b, err_b))
                return orig_w_a(p, c)
            gg_a["_py_w10"] = _try_b_during_a_lock
            self.assertTrue(irn_a.VerifyStorageWritable(pa))
            self.assertEqual([(False, "lock_busy")], lock_busy_seen)
            gg_a["_py_w10"] = orig_w_a
            # Also inject external B commit right before WriteFileAtomic's _casOk() -> CAS conflict retries & preserves B's state!
            injected_b = [False]
            def _race_b_before_cas(path, content, allowReplace=None, expectedPrevRaw=None):
                if str(path) == str(jp_10) and not injected_b[0]:
                    injected_b[0] = True
                    d = json.loads(jp_10.read_text(encoding="utf-8"))
                    d.update({"activeSnapshotSeq": 2, "lastIssuedNonce": 9, "deaths": 1, "dirtyCombat": 1, "committedToken": "<CEBGTOK:run-r10-cas#2#9>"})
                    jp_10.write_text(json.dumps(d), encoding="utf-8")
                return orig_wfa_a(path, content, allowReplace, expectedPrevRaw)
            gg_a["_py_wfa10"] = _race_b_before_cas
            lr_a.execute("CBRIRN.WriteFileAtomic = function(p, c, ar, er) return _py_wfa10(p, c, ar, er) end")
            self.assertTrue(irn_a.VerifyStorageWritable(pa))
            res_10 = irn_a.LoadJournal("run-r10-cas")[0]
            self.assertEqual(2, res_10["activeSnapshotSeq"])
            self.assertEqual(1, res_10["deaths"])
            self.assertEqual(1, res_10["dirtyCombat"])
            irn_a["WriteFileAtomic"] = orig_wfa_a

            # P1-02: Post-rename ownership check prevents A's rollback from removing B's backups if B commits after curIsOurs.
            pa2 = lr_a.table_from({"runId": "run-r10-own", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn_a.ResetSession()
            irn_a.SyncOnLoad(pa2)
            (s1 / "BALDUR.GAM").write_bytes(_gam10(15))
            (s1 / "BALDUR.SAV").write_bytes(_sav10(b"own10-init"))
            self.assertTrue(irn_a.RequestCheckpoint(pa2, "chapter", 2, "BG2600"))
            tok_o = str(pa2["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam10(25, tok_o.encode("ascii")))
            (s1 / "BALDUR.SAV").write_bytes(_sav10(b"own10-a"))
            broot_o = Path(irn_a.GetRunBackupRoot("run-r10-own"))
            cur_o = broot_o / "interval-cur"
            ch_o = broot_o / "chapter-02"
            b_win_g = _gam10(99, b"<CEBGTOK:run-r10-own#5#9>")
            b_win_s = _sav10(b"own10-b-winner")
            orig_sj_a = irn_a["SaveJournal"]
            orig_mv_a = gg_a["_py_mv10"]
            swapped_once = [False]
            def _fail_sj_own(j, nc=None, ar=None, eps=None, dae=None, opts=None):
                if eps is not None:
                    return False
                return orig_sj_a(j, nc, ar, eps, dae, opts)
            def _inject_b_on_rollback_mv(src, dst):
                if not swapped_once[0] and str(src) == str(cur_o) and ".staging" in str(dst):
                    swapped_once[0] = True
                    (cur_o / "BALDUR.GAM").write_bytes(b_win_g)
                    (cur_o / "BALDUR.SAV").write_bytes(b_win_s)
                return orig_mv_a(src, dst)
            gg_a["_py_fail_sj"] = _fail_sj_own
            gg_a["_py_mv10"] = _inject_b_on_rollback_mv
            irn_a["_save_orig"] = orig_sj_a
            gg_a["CBRIRN"]["SaveJournal"] = gg_a["_py_fail_sj"]
            tick10[0] += 10
            irn_a._pollPendingCheckpoint(pa2, False)
            self.assertEqual(b_win_g, (cur_o / "BALDUR.GAM").read_bytes())
            self.assertEqual(b_win_s, (cur_o / "BALDUR.SAV").read_bytes())
            gg_a["CBRIRN"]["SaveJournal"] = orig_sj_a
            gg_a["_py_mv10"] = orig_mv_a

            # P1-03: Concurrent RequestCheckpoint calls never issue duplicate tokens.
            irn_a.ResetSession(); irn_b.ResetSession()
            pa3 = lr_a.table_from({"runId": "run-r10-tok", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            pb3 = lr_b.table_from({"runId": "run-r10-tok", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn_a.SyncOnLoad(pa3)
            irn_b.SyncOnLoad(pb3)
            self.assertTrue(irn_a.RequestCheckpoint(pa3, "interval", 1, "BG2600"))
            self.assertTrue(irn_b.RequestCheckpoint(pb3, "interval", 1, "BG2600"))
            tok_a3 = str(pa3["stagedCheckpointToken"])
            tok_b3 = str(pb3["stagedCheckpointToken"])
            self.assertNotEqual(tok_a3, tok_b3)
            self.assertTrue(tok_a3.startswith("<CEBGTOK:run-r10-tok#2#"))
            self.assertTrue(tok_b3.startswith("<CEBGTOK:run-r10-tok#2#"))
            self.assertEqual(int(tok_a3.split("#")[2][:-1]) + 1, int(tok_b3.split("#")[2][:-1]))

            # P1-04: Newly created Quick-Save-2 carrying expected token prevents untagged fallback commit.
            irn_a.ResetSession()
            pa4 = lr_a.table_from({"runId": "run-r10-ls", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn_a.SyncOnLoad(pa4)
            (s1 / "BALDUR.GAM").write_bytes(_gam10(10)); (s1 / "BALDUR.SAV").write_bytes(_sav10(b"ls-old"))
            self.assertTrue(irn_a.RequestCheckpoint(pa4, "interval", 1, "BG2600"))
            tok_ls = str(pa4["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam10(20)); (s1 / "BALDUR.SAV").write_bytes(_sav10(b"ls-untagged-new"))
            orig_ls_a = gg_a["_py_ls10"]
            ls_calls = [0]
            def _ls_create_s2(d):
                ls_calls[0] += 1
                if ls_calls[0] == 2:
                    s2_new = root / "save" / "000000002--Quick-Save-2"
                    s2_new.mkdir(parents=True, exist_ok=True)
                    (s2_new / "BALDUR.GAM").write_bytes(_gam10(30, tok_ls.encode("ascii")))
                    (s2_new / "BALDUR.SAV").write_bytes(_sav10(b"ls-tagged-s2"))
                return orig_ls_a(d)
            gg_a["_py_ls10"] = _ls_create_s2
            tick10[0] += 10
            irn_a._pollPendingCheckpoint(pa4, False)
            self.assertEqual(1, irn_a.LoadJournal("run-r10-ls")[0]["activeSnapshotSeq"])
            self.assertIsNotNone(irn_a["_state"]["pendingCheckpoint"])
            gg_a["_py_ls10"] = orig_ls_a

            # P2-01: Concurrent deaths from two sessions at deaths=0 merge to deaths=2 with both receipts.
            irn_a.ResetSession(); irn_b.ResetSession()
            pa_d = lr_a.table_from({"runId": "run-r10-cd", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            pb_d = lr_b.table_from({"runId": "run-r10-cd", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_a.SyncOnLoad(pa_d)
            irn_b.SyncOnLoad(pb_d)
            jp_cd = Path(irn_a.GetJournalPath("run-r10-cd"))
            orig_wfa_cd = irn_a["WriteFileAtomic"]
            raced_cd = [False]
            def _race_death_b(path, content, allowReplace=None, expectedPrevRaw=None):
                if str(path) == str(jp_cd) and not raced_cd[0]:
                    raced_cd[0] = True
                    d = json.loads(jp_cd.read_text(encoding="utf-8"))
                    d["deaths"] = 1
                    d["flushedBatches"] = {"batchB:d": 1}
                    jp_cd.write_text(json.dumps(d), encoding="utf-8")
                return orig_wfa_cd(path, content, allowReplace, expectedPrevRaw)
            gg_a["_py_wfa_cd"] = _race_death_b
            lr_a.execute("CBRIRN.WriteFileAtomic = function(p, c, ar, er) return _py_wfa_cd(p, c, ar, er) end")
            irn_a.UpdateCounters(pa_d, lr_a.table_from({"deaths": 1}))
            final_cd = irn_a.LoadJournal("run-r10-cd")[0]
            self.assertEqual(2, final_cd["deaths"])
            self.assertEqual(2, len(dict(final_cd["flushedBatches"].items())))
            irn_a["WriteFileAtomic"] = orig_wfa_cd

            # P2-04: Prolonged unreadable GAM (93s) expires pending checkpoint AND unlocks manual saving.
            lr_u, irn_u, gg_u = _make_session()
            pu = lr_u.table_from({"runId": "run-r10-u2", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_u.SyncOnLoad(pu)
            gg_u["CBRCHM"]["_state"] = lr_u.table_from({"profile": pu})
            self.assertTrue(irn_u.RequestCheckpoint(pu, "interval", 1, "BG2600"))
            self.assertFalse(irn_u.CanOpenSaveMenu())
            now10[0] += 93
            tick10[0] += 10
            lr_u.execute("""
            local _orig_open10 = io.open
            io.open = function(p, m)
                if tostring(p):lower():find("baldur.gam", 1, true) then
                    local f = _orig_open10(p, m)
                    if f then return { read = function() return nil, "I/O error", 5 end, close = function() f:close() end } end
                end
                return _orig_open10(p, m)
            end
            """)
            irn_u._pollPendingCheckpoint(pu, False)
            self.assertIsNone(irn_u["_state"]["pendingCheckpoint"])
            self.assertFalse(irn_u.IsIronmanLocked())
            self.assertTrue(irn_u.CanOpenSaveMenu())

        # P2-02: Exported dirty batch flushed by another session never causes next death in A to reuse that batch ID.
        env_b2 = _make_runtime()
        chm_b2, irn_b2 = env_b2["chm"], env_b2["irn"]
        pr_b2 = chm_b2.ApplyPendingRunSelection(env_b2["run"].SelectPreset(1, 2))
        pr_b2["ironman"] = 1
        irn_b2.SyncOnLoad(pr_b2)
        env_b2["write_should_fail"][0] = True
        irn_b2.UpdateCounters(pr_b2, env_b2["lua"].table_from({"deaths": 1}))
        exp_b2, _ = env_b2["marshal"]["CEBG_RunProfile"]
        b1_id = str(dict(exp_b2(env_b2["p0"]).items())["u_id"])
        self.assertTrue(bool(b1_id))
        # Simulate another session flushing b1_id into journal.
        jp_b2 = irn_b2.GetJournalPath(pr_b2["runId"])
        dj_b2 = json.loads(env_b2["files"][jp_b2])
        dj_b2["deaths"] = 1
        dj_b2["flushedBatches"] = {b1_id + ":d": 1}
        env_b2["files"][jp_b2] = json.dumps(dj_b2)
        env_b2["write_should_fail"][0] = False
        env_b2["world_tick"][0] += 100
        irn_b2.UpdateCounters(pr_b2, env_b2["lua"].table_from({"deaths": 1}))
        self.assertEqual(2, irn_b2.LoadJournal(pr_b2["runId"])[0]["deaths"])

    def test_rereview11_all_p1_p2_invariants(self):
        import shutil
        import struct
        import tempfile
        import zlib
        from pathlib import Path

        def _gam11(wt, extra=b""):
            return _make_valid_gam(wt, extra)

        def _sav11(payload):
            name = b"BALDUR.ARE\x00"
            body = zlib.compress(payload)
            return b"SAV V1.0" + struct.pack("<I", len(name)) + name + struct.pack("<II", len(payload), len(body)) + body

        # P2-5: Standalone Lua on Windows path without FFI or overrides reports IsStorageAvailable()==false.
        lr_w5 = LuaRuntime(unpack_returned_tuples=True)
        lr_w5.execute((ROOT / "chriz-bg-rebalance" / "lua" / "CBRIRN.lua").read_text(encoding="utf-8"))
        lr_w5.execute("""
        local _orig_req = require
        require = function(m)
            if m == "ffi" then error("ffi disabled") end
            return _orig_req(m)
        end
        package.preload["ffi"] = nil
        if package.loaded then package.loaded["ffi"] = nil end
        CBRIRN._profileRootOverride = "C:\\\\Users\\\\Test\\\\Documents\\\\Baldur's Gate II - Enhanced Edition"
        """)
        irn_w5 = lr_w5.globals()["CBRIRN"]
        self.assertFalse(irn_w5.IsStorageAvailable())
        pr_w5 = lr_w5.table_from({"runId": "run-r11-win", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
        self.assertFalse(irn_w5.RequestCheckpoint(pr_w5, "interval", 1, "BG2600"))
        self.assertFalse(irn_w5["_state"]["journalQuarantined"])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "save").mkdir(parents=True, exist_ok=True)
            s1 = root / "save" / "000000001--Quick-Save"
            s1.mkdir()
            (s1 / "BALDUR.GAM").write_bytes(_gam11(10))
            (s1 / "BALDUR.SAV").write_bytes(_sav11(b"init-11"))
            now11, tick11 = [5000], [100]

            def _make_fs_session():
                lr = LuaRuntime(unpack_returned_tuples=True)
                lr.execute((ROOT / "chriz-bg-rebalance" / "lua" / "CBRIRN.lua").read_text(encoding="utf-8"))
                irn = lr.globals()["CBRIRN"]
                gg = lr.globals()
                gg["_py_now11"] = lambda: now11[0]
                gg["_py_tick11"] = lambda: tick11[0]
                gg["_py_ex11"] = lambda p: Path(str(p)).is_file()
                gg["_py_de11"] = lambda d: Path(str(d)).is_dir()
                gg["_py_ls11"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table()
                gg["_py_mk11"] = lambda d: (Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
                gg["_py_cp11"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
                gg["_py_mv11"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
                gg["_py_rm11"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
                gg["_py_rmf11"] = lambda p: (Path(str(p)).unlink(missing_ok=True), True)[-1]
                def _w11(p, c):
                    pp = Path(str(p)); pp.parent.mkdir(parents=True, exist_ok=True)
                    tmp = pp.with_name(pp.name + ".pytmp")
                    tmp.write_bytes(c.encode("utf-8") if isinstance(c, str) else bytes(c))
                    tmp.replace(pp)
                    return True
                gg["_py_w11"] = _w11
                irn["_profileRootOverride"] = str(root)
                lr.execute("""
                CBRCHM = { _getWorldTick = function() return _py_tick11() end, _getPlayer1 = function() return nil end, _notify = function() end }
                worldScreen = { OnQuickSaveButtonClick = function() return true end }
                CBRIRN._clockOverride = function() return _py_now11() end
                CBRIRN._fileExistsOverride = function(p) return _py_ex11(p) end
                CBRIRN._dirExistsOverride = function(d) return _py_de11(d) end
                CBRIRN._listDirOverride = function(d) return _py_ls11(d) end
                CBRIRN._mkdirOverride = function(d) return _py_mk11(d) end
                CBRIRN._copyDirOverride = function(s, d) return _py_cp11(s, d) end
                CBRIRN._moveDirOverride = function(s, d) return _py_mv11(s, d) end
                CBRIRN._removeDirOverride = function(d) return _py_rm11(d) end
                CBRIRN._removeFileOverride = function(p) return _py_rmf11(p) end
                CBRIRN._writeOverride = function(p, c) return _py_w11(p, c) end
                """)
                return lr, irn, gg

            # P1-1: Concurrent stale-lock recovery race never lets B break A's freshly acquired lock or reuse token.
            lr_a, irn_a, gg_a = _make_fs_session()
            lr_b, irn_b, gg_b = _make_fs_session()
            pa = lr_a.table_from({"runId": "run-r11-lock", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            pb = lr_b.table_from({"runId": "run-r11-lock", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_a.SyncOnLoad(pa)
            irn_b.SyncOnLoad(pb)
            lock_p = root / "Ironman" / ".lock_run-r11-lock"
            lock_p.write_text("owner=dead\nepoch=100", encoding="utf-8")
            orig_wa = gg_a["_py_w11"]
            b_raced_res = []
            def _race_b_on_a_lock(p, c):
                res = orig_wa(p, c)
                if str(p) == str(lock_p) and not b_raced_res:
                    # While A has just replaced the stale lock and still holds .brk, B tries to break the same stale lock.
                    b_raced_res.append(irn_b.RequestCheckpoint(pb, "interval", 1, "BG2600"))
                return res
            gg_a["_py_w11"] = _race_b_on_a_lock
            ok_a1 = irn_a.RequestCheckpoint(pa, "interval", 1, "BG2600")
            self.assertTrue(ok_a1)
            self.assertEqual([False], b_raced_res)
            self.assertIsNotNone(pa["stagedCheckpointToken"])
            self.assertIsNone(pb["stagedCheckpointToken"])
            gg_a["_py_w11"] = orig_wa

            # P2-3: 0-byte orphan lock file recovers cleanly instead of permanent lock_busy.
            irn_a.ResetSession()
            lock_z = root / "Ironman" / ".lock_run-r11-zero"
            lock_z.parent.mkdir(parents=True, exist_ok=True)
            lock_z.write_bytes(b"")
            pz = lr_a.table_from({"runId": "run-r11-zero", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            self.assertIsNotNone(irn_a.SyncOnLoad(pz))
            self.assertTrue(irn_a.RequestCheckpoint(pz, "interval", 1, "BG2600"))

            # P1-2 (real-move): 31s stall where B commits during A's chapter promotion; A's failed promotion keeps B's backups intact.
            lr_m1, irn_m1, gg_m1 = _make_fs_session()
            pm1 = lr_m1.table_from({"runId": "run-r11-mv", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn_m1.SyncOnLoad(pm1)
            (s1 / "BALDUR.GAM").write_bytes(_gam11(10)); (s1 / "BALDUR.SAV").write_bytes(_sav11(b"mv-base"))
            self.assertTrue(irn_m1.RequestCheckpoint(pm1, "chapter", 2, "BG2600"))
            tok_m1 = str(pm1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam11(20, tok_m1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav11(b"mv-a"))
            broot_m1 = Path(irn_m1.GetRunBackupRoot("run-r11-mv"))
            cur_m1 = broot_m1 / "interval-cur"
            ch_m1 = broot_m1 / "chapter-02"
            b_gam_m1 = _gam11(99, b"<CEBGTOK:run-r11-mv#2#99>")
            b_sav_m1 = _sav11(b"mv-b-winner")
            orig_mv1 = gg_m1["_py_mv11"]
            stalled_m1 = [False]
            def _stall_fail_ch(src, dst):
                if not stalled_m1[0] and str(dst) == str(ch_m1) and ".staging" in str(src):
                    stalled_m1[0] = True
                    # Simulate B overwriting interval-cur & chapter-02 after lock expiry.
                    cur_m1.mkdir(parents=True, exist_ok=True)
                    (cur_m1 / "BALDUR.GAM").write_bytes(b_gam_m1)
                    (cur_m1 / "BALDUR.SAV").write_bytes(b_sav_m1)
                    (cur_m1 / "cebg_run_id.txt").write_text("run-r11-mv", encoding="utf-8")
                    return False
                return orig_mv1(src, dst)
            gg_m1["_py_mv11"] = _stall_fail_ch
            tick11[0] += 10
            irn_m1._pollPendingCheckpoint(pm1, False)
            self.assertEqual(b_gam_m1, (cur_m1 / "BALDUR.GAM").read_bytes())
            self.assertEqual(b_sav_m1, (cur_m1 / "BALDUR.SAV").read_bytes())
            gg_m1["_py_mv11"] = orig_mv1

            # P1-2 (mock copy-only): failing chapter promotion never overwrites competitor's backups.
            lr_mk, irn_mk, gg_mk = _make_fs_session()
            lr_mk.execute("CBRIRN._moveDirOverride = nil")
            pmk = lr_mk.table_from({"runId": "run-r11-mk", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn_mk.SyncOnLoad(pmk)
            (s1 / "BALDUR.GAM").write_bytes(_gam11(10)); (s1 / "BALDUR.SAV").write_bytes(_sav11(b"mk-base"))
            self.assertTrue(irn_mk.RequestCheckpoint(pmk, "chapter", 2, "BG2600"))
            tok_mk = str(pmk["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam11(22, tok_mk.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav11(b"mk-a"))
            broot_mk = Path(irn_mk.GetRunBackupRoot("run-r11-mk"))
            ch_mk = broot_mk / "chapter-02"
            b_gam_mk = _gam11(88, b"<CEBGTOK:run-r11-mk#2#77>")
            b_sav_mk = _sav11(b"mk-b-winner")
            orig_cp_mk = gg_mk["_py_cp11"]
            stalled_mk = [False]
            def _stall_fail_cp(src, dst):
                if not stalled_mk[0] and str(dst) == str(ch_mk):
                    stalled_mk[0] = True
                    ch_mk.mkdir(parents=True, exist_ok=True)
                    (ch_mk / "BALDUR.GAM").write_bytes(b_gam_mk)
                    (ch_mk / "BALDUR.SAV").write_bytes(b_sav_mk)
                    (ch_mk / "cebg_run_id.txt").write_text("run-r11-mk", encoding="utf-8")
                    return False
                return orig_cp_mk(src, dst)
            gg_mk["_py_cp11"] = _stall_fail_cp
            tick11[0] += 10
            irn_mk._pollPendingCheckpoint(pmk, False)
            self.assertEqual(b_gam_mk, (ch_mk / "BALDUR.GAM").read_bytes())
            self.assertEqual(b_sav_mk, (ch_mk / "BALDUR.SAV").read_bytes())
            gg_mk["_py_cp11"] = orig_cp_mk

            # P2-1: Unreadable GAM timeout sets saveSlotUnreadable so SaveJournal does NOT re-lock saving until GAM recovers.
            lr_u, irn_u, gg_u = _make_fs_session()
            pu = lr_u.table_from({"runId": "run-r11-gam", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_u.SyncOnLoad(pu)
            gg_u["CBRCHM"]["_state"] = lr_u.table_from({"profile": pu})
            self.assertTrue(irn_u.RequestCheckpoint(pu, "interval", 1, "BG2600"))
            self.assertTrue(irn_u.IsIronmanLocked())
            now11[0] += 95
            tick11[0] += 10
            lr_u.execute("""
            CBRIRN._orig_open11 = io.open
            CBRIRN._gam_bad11 = true
            io.open = function(p, m)
                if CBRIRN._gam_bad11 and tostring(p):lower():find("baldur.gam", 1, true) then
                    local f = CBRIRN._orig_open11(p, m)
                    if f then return { read = function() return nil, "I/O error", 5 end, close = function() f:close() end } end
                end
                return CBRIRN._orig_open11(p, m)
            end
            """)
            irn_u._pollPendingCheckpoint(pu, False)
            self.assertFalse(irn_u.IsIronmanLocked())
            self.assertTrue(irn_u["_state"]["saveSlotUnreadable"])
            # Advance past write backoff so SaveJournal actually writes to disk while GAM is still unreadable.
            now11[0] += 6
            tick11[0] += 80
            irn_u.UpdateCounters(pu, lr_u.table_from({"consoleInterventions": 1}))
            self.assertEqual(1, irn_u.LoadJournal("run-r11-gam")[0]["consoleInterventions"])
            self.assertFalse(irn_u["_state"]["storageWritable"])
            self.assertFalse(irn_u.IsIronmanLocked())
            self.assertFalse(irn_u.VerifyStorageWritable(pu))
            self.assertFalse(irn_u.IsIronmanLocked())
            lr_u.execute("CBRIRN._gam_bad11 = false; io.open = CBRIRN._orig_open11")
            self.assertTrue(irn_u.VerifyStorageWritable(pu))
            self.assertFalse(irn_u["_state"]["saveSlotUnreadable"])
            self.assertTrue(irn_u.IsIronmanLocked())

            # P2-2: Already-loaded idle session never clears another session's dirtyCombat=1; exiting combat in owner session clears it.
            lr_c1, irn_c1, _ = _make_fs_session()
            lr_c2, irn_c2, _ = _make_fs_session()
            pc1 = lr_c1.table_from({"runId": "run-r11-cmb", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            pc2 = lr_c2.table_from({"runId": "run-r11-cmb", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_c1.OnTick(pc1, False, False, 1, "BG2600")
            irn_c2.OnTick(pc2, False, False, 1, "BG2600")
            self.assertEqual(0, irn_c1.LoadJournal("run-r11-cmb")[0]["dirtyCombat"])
            irn_c1.OnTick(pc1, True, False, 1, "BG2600")
            self.assertEqual(1, irn_c1.LoadJournal("run-r11-cmb")[0]["dirtyCombat"])
            irn_c2.OnTick(pc2, False, False, 1, "BG2600")
            self.assertEqual(1, irn_c2.LoadJournal("run-r11-cmb")[0]["dirtyCombat"])
            irn_c2.UpdateCounters(pc2, lr_c2.table_from({"consoleInterventions": 1}))
            self.assertEqual(1, irn_c2.LoadJournal("run-r11-cmb")[0]["dirtyCombat"])
            self.assertEqual(0, irn_c2.LoadJournal("run-r11-cmb")[0]["emergencyReloads"])
            # Reload in fresh session after A's heartbeat lease expires (>= 15s) sees abandoned combat and charges 1 reload.
            now11[0] += 20
            lr_c3, irn_c3, _ = _make_fs_session()
            pc3 = lr_c3.table_from({"runId": "run-r11-cmb", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_c3.SyncOnLoad(pc3)
            self.assertEqual(1, irn_c3.LoadJournal("run-r11-cmb")[0]["emergencyReloads"])
            self.assertEqual(0, irn_c3.LoadJournal("run-r11-cmb")[0]["dirtyCombat"])
            # Owner session re-asserting combat after retry interval and exiting combat clears dirtyCombat to 0 without extra reload penalty.
            now11[0] += 6
            tick11[0] += 80
            irn_c1.OnTick(pc1, True, False, 1, "BG2600")
            self.assertEqual(1, irn_c1.LoadJournal("run-r11-cmb")[0]["dirtyCombat"])
            irn_c1.OnTick(pc1, False, False, 1, "BG2600")
            self.assertEqual(0, irn_c1.LoadJournal("run-r11-cmb")[0]["dirtyCombat"])
            self.assertEqual(1, irn_c1.LoadJournal("run-r11-cmb")[0]["emergencyReloads"])

            # P2-4: Forced identical entropy skips backup-only collision (interval-cur without <runId>.json).
            env_g = _make_runtime()
            chm_g, irn_g = env_g["chm"], env_g["irn"]
            env_g["lua"].execute("os = os or {}; os.time = function() return 1700000099 end")
            env_g["lua"].execute("CBRCHM._state.runIdSeq = 0")
            # Force _vmHexSalt to a deterministic value by stubbing tostring(table).
            env_g["lua"].execute("""
            local _orig_ts = tostring
            tostring = function(x)
                if type(x) == "table" then return "table: 0x0000000012345678" end
                return _orig_ts(x)
            end
            """)
            # Compute what the first candidate would be and seed only interval-cur (no journal JSON).
            first_cand = chm_g._generateRunId()
            env_g["lua"].execute("CBRCHM._state.runIdSeq = 0")
            broot_g = irn_g.GetRunBackupRoot(first_cand)
            env_g["dirs"].add(broot_g + "\\interval-cur")
            env_g["files"][broot_g + "\\interval-cur\\BALDUR.GAM"] = _gam11(1)
            env_g["files"][broot_g + "\\interval-cur\\BALDUR.SAV"] = _sav11(b"col")
            env_g["files"][broot_g + "\\interval-cur\\cebg_run_id.txt"] = first_cand
            self.assertTrue(irn_g.HasAnyRunArtifacts(first_cand))
            second_cand = chm_g._generateRunId()
            self.assertNotEqual(first_cand, second_cand)

    def test_rereview12_all_p1_p2_invariants(self):
        import shutil
        import struct
        import tempfile
        import zlib
        from pathlib import Path

        def _gam12(wt, extra=b""):
            return _make_valid_gam(wt, extra)

        def _sav12(payload):
            name = b"BALDUR.ARE\x00"
            body = zlib.compress(payload)
            return b"SAV V1.0" + struct.pack("<I", len(name)) + name + struct.pack("<II", len(payload), len(body)) + body

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "save").mkdir(parents=True, exist_ok=True)
            s1 = root / "save" / "000000001--Quick-Save"
            s1.mkdir()
            (s1 / "BALDUR.GAM").write_bytes(_gam12(10))
            (s1 / "BALDUR.SAV").write_bytes(_sav12(b"init-12"))
            now12, tick12 = [5000], [100]

            def _make_fs12():
                lr = LuaRuntime(unpack_returned_tuples=True)
                lr.execute((ROOT / "chriz-bg-rebalance" / "lua" / "CBRIRN.lua").read_text(encoding="utf-8"))
                irn = lr.globals()["CBRIRN"]
                gg = lr.globals()
                gg["_py_now12"] = lambda: now12[0]
                gg["_py_tick12"] = lambda: tick12[0]
                gg["_py_ex12"] = lambda p: Path(str(p)).is_file()
                gg["_py_de12"] = lambda d: Path(str(d)).is_dir()
                gg["_py_ls12"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table()
                gg["_py_mk12"] = lambda d: (Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
                gg["_py_cp12"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
                gg["_py_mv12"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
                gg["_py_rm12"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
                gg["_py_rmf12"] = lambda p: (Path(str(p)).unlink(missing_ok=True), True)[-1]
                def _w12(p, c):
                    pp = Path(str(p)); pp.parent.mkdir(parents=True, exist_ok=True)
                    tmp = pp.with_name(pp.name + ".pytmp")
                    tmp.write_bytes(c.encode("utf-8") if isinstance(c, str) else bytes(c))
                    tmp.replace(pp)
                    return True
                gg["_py_w12"] = _w12
                irn["_profileRootOverride"] = str(root)
                lr.execute("""
                CBRCHM = { _getWorldTick = function() return _py_tick12() end, _getPlayer1 = function() return nil end, _notify = function() end }
                worldScreen = { OnQuickSaveButtonClick = function() return true end }
                CBRIRN._clockOverride = function() return _py_now12() end
                CBRIRN._fileExistsOverride = function(p) return _py_ex12(p) end
                CBRIRN._dirExistsOverride = function(d) return _py_de12(d) end
                CBRIRN._listDirOverride = function(d) return _py_ls12(d) end
                CBRIRN._mkdirOverride = function(d) return _py_mk12(d) end
                CBRIRN._copyDirOverride = function(s, d) return _py_cp12(s, d) end
                CBRIRN._moveDirOverride = function(s, d) return _py_mv12(s, d) end
                CBRIRN._removeDirOverride = function(d) return _py_rm12(d) end
                CBRIRN._removeFileOverride = function(p) return _py_rmf12(p) end
                CBRIRN._writeOverride = function(p, c) return _py_w12(p, c) end
                """)
                return lr, irn, gg

            # P1-1a: Stall A right before atomic journal replace after 31s while B acquires & issues token.
            # Neither session may receive a duplicate token.
            lr_a, irn_a, gg_a = _make_fs12()
            lr_b, irn_b, gg_b = _make_fs12()
            pa = lr_a.table_from({"runId": "race12", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            pb = lr_b.table_from({"runId": "race12", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_a.SyncOnLoad(pa)
            irn_b.SyncOnLoad(pb)
            lock_r = root / "Ironman" / ".lock_race12"
            lock_r.write_bytes(b"")
            jp_r = Path(irn_a.GetJournalPath("race12"))
            orig_wfa_a = irn_a["WriteFileAtomic"]
            raced_a = [False]
            b_tok = [None]
            def _stall_a_journal(p, c, ar=None, er=None):
                if str(p) == str(jp_r) and not raced_a[0]:
                    raced_a[0] = True
                    now12[0] += 31
                    self.assertTrue(irn_b.RequestCheckpoint(pb, "interval", 1, "BG2600"))
                    b_tok[0] = str(pb["stagedCheckpointToken"])
                return orig_wfa_a(p, c, ar, er)
            gg_a["_py_wfa12"] = _stall_a_journal
            lr_a.execute("CBRIRN.WriteFileAtomic = function(p, c, ar, er) return _py_wfa12(p, c, ar, er) end")
            ok_a = irn_a.RequestCheckpoint(pa, "interval", 1, "BG2600")
            a_tok = str(pa["stagedCheckpointToken"]) if ok_a else None
            self.assertIsNotNone(b_tok[0])
            if ok_a:
                self.assertNotEqual(a_tok, b_tok[0])
            irn_a["WriteFileAtomic"] = orig_wfa_a

            # P2-1: Pre-seeded stale .lock, .confirmed, .brk, and .brk2 files do not block after 10,000s.
            now12[0] += 10000
            for suf in ("", ".confirmed", ".brk", ".brk2"):
                (root / "Ironman" / f".lock_orphan12{suf}").write_text("owner=dead\nepoch=1", encoding="utf-8")
            po = lr_a.table_from({"runId": "orphan12", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_a.ResetSession()
            self.assertIsNotNone(irn_a.SyncOnLoad(po))
            self.assertTrue(irn_a.RequestCheckpoint(po, "interval", 1, "BG2600"))

            # P1-2 Row 1 & Row 2: Uncommitted #3#3 in cur is NOT rotated over committed #2#2 in prev.
            lr_p1, irn_p1, gg_p1 = _make_fs12()
            pp1 = lr_p1.table_from({"runId": "r12-row2", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_p1.SyncOnLoad(pp1)
            (s1 / "BALDUR.GAM").write_bytes(_gam12(10)); (s1 / "BALDUR.SAV").write_bytes(_sav12(b"r2-1"))
            self.assertTrue(irn_p1.RequestCheckpoint(pp1, "interval", 1, "BG2600"))
            t1 = str(pp1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam12(11, t1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav12(b"r2-1s"))
            tick12[0] += 10; irn_p1._pollPendingCheckpoint(pp1, False)
            (s1 / "BALDUR.GAM").write_bytes(_gam12(20)); (s1 / "BALDUR.SAV").write_bytes(_sav12(b"r2-2"))
            self.assertTrue(irn_p1.RequestCheckpoint(pp1, "interval", 1, "BG2600"))
            t2 = str(pp1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam12(21, t2.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav12(b"r2-2s"))
            tick12[0] += 10; irn_p1._pollPendingCheckpoint(pp1, False)
            broot_r2 = Path(irn_p1.GetRunBackupRoot("r12-row2"))
            # Simulate stalled A having placed uncommitted #3#3 into cur while journal stays at #2 (t2).
            (broot_r2 / "interval-cur" / "BALDUR.GAM").write_bytes(_gam12(30, b"<CEBGTOK:r12-row2#3#99>"))
            (broot_r2 / "interval-cur" / "BALDUR.SAV").write_bytes(_sav12(b"uncommitted-3"))
            self.assertTrue(irn_p1.RequestCheckpoint(pp1, "interval", 1, "BG2600"))
            t3 = str(pp1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam12(31, t3.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav12(b"r2-3s"))
            tick12[0] += 10; irn_p1._pollPendingCheckpoint(pp1, False)
            # prev must NOT contain uncommitted #3#99!
            self.assertNotIn(b"#3#99", (broot_r2 / "interval-prev" / "BALDUR.GAM").read_bytes())
            self.assertIn(t3.encode("ascii"), (broot_r2 / "interval-cur" / "BALDUR.GAM").read_bytes())

            # P1-2 Row 3: Journal write AND rollback move both fail -> fallback restores cur=#2 (or keeps .old).
            lr_p3, irn_p3, gg_p3 = _make_fs12()
            pp3 = lr_p3.table_from({"runId": "r12-row3", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_p3.SyncOnLoad(pp3)
            (s1 / "BALDUR.GAM").write_bytes(_gam12(10)); (s1 / "BALDUR.SAV").write_bytes(_sav12(b"r3-1"))
            self.assertTrue(irn_p3.RequestCheckpoint(pp3, "interval", 1, "BG2600"))
            t3a = str(pp3["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam12(11, t3a.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav12(b"r3-1s"))
            tick12[0] += 10; irn_p3._pollPendingCheckpoint(pp3, False)
            broot_r3 = Path(irn_p3.GetRunBackupRoot("r12-row3"))
            self.assertTrue(irn_p3.RequestCheckpoint(pp3, "interval", 1, "BG2600"))
            t3b = str(pp3["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam12(22, t3b.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav12(b"r3-2s"))
            orig_sj3 = irn_p3["SaveJournal"]
            orig_mv3 = gg_p3["_py_mv12"]
            def _fail_sj3(j, nc=None, ar=None, eps=None, dae=None, opts=None):
                if eps is not None:
                    return False
                return orig_sj3(j, nc, ar, eps, dae, opts)
            def _fail_rb_mv3(src, dst):
                if ".staging" in str(dst) and str(src) == str(broot_r3 / "interval-cur"):
                    return False
                return orig_mv3(src, dst)
            gg_p3["CBRIRN"]["SaveJournal"] = _fail_sj3
            gg_p3["_py_mv12"] = _fail_rb_mv3
            tick12[0] += 10; irn_p3._pollPendingCheckpoint(pp3, False)
            cur_g3 = (broot_r3 / "interval-cur" / "BALDUR.GAM").read_bytes()
            self.assertIn(t3a.encode("ascii"), cur_g3)
            self.assertNotIn(t3b.encode("ascii"), cur_g3)
            gg_p3["CBRIRN"]["SaveJournal"] = orig_sj3
            gg_p3["_py_mv12"] = orig_mv3

            # P2-2: Unreadable SAV in Quick-Save-2 keeps saveSlotUnreadable=true even after Quick-Save commits.
            s2 = root / "save" / "000000002--Quick-Save-2"
            s2.mkdir(parents=True, exist_ok=True)
            (s2 / "BALDUR.GAM").write_bytes(_gam12(50))
            (s2 / "BALDUR.SAV").write_bytes(_sav12(b"s2-ok"))
            lr_u2, irn_u2, gg_u2 = _make_fs12()
            pu2 = lr_u2.table_from({"runId": "r12-qs2", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_u2.SyncOnLoad(pu2)
            gg_u2["CBRCHM"]["_state"] = lr_u2.table_from({"profile": pu2})
            self.assertTrue(irn_u2.RequestCheckpoint(pu2, "interval", 1, "BG2600"))
            tok_u2 = str(pu2["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam12(60, tok_u2.encode("ascii")))
            (s1 / "BALDUR.SAV").write_bytes(_sav12(b"s1-new"))
            lr_u2.execute("""
            CBRIRN._orig_open12 = io.open
            CBRIRN._s2_bad12 = true
            io.open = function(p, m)
                local lp = tostring(p):lower()
                if CBRIRN._s2_bad12 and lp:find("quick-save-2", 1, true) and lp:find("baldur.sav", 1, true) then
                    local f = CBRIRN._orig_open12(p, m)
                    if f then return { read = function() return nil, "I/O error", 5 end, close = function() f:close() end } end
                end
                return CBRIRN._orig_open12(p, m)
            end
            """)
            tick12[0] += 10
            irn_u2._pollPendingCheckpoint(pu2, False)
            self.assertTrue(irn_u2["_state"]["saveSlotUnreadable"])
            self.assertFalse(irn_u2.IsIronmanLocked())
            lr_u2.execute("CBRIRN._s2_bad12 = false; io.open = CBRIRN._orig_open12")
            self.assertTrue(irn_u2.VerifyStorageWritable(pu2))
            self.assertTrue(irn_u2.IsIronmanLocked())
            shutil.rmtree(s2, ignore_errors=True)

            # P2-3: Per-session combatSessions CRDT prevents B exiting from clearing A's combat,
            # and prevents a stale idle counter write from restoring A's cleared combat flag.
            lr_ca, irn_ca, gg_ca = _make_fs12()
            lr_cb, irn_cb, gg_cb = _make_fs12()
            pca = lr_ca.table_from({"runId": "r12-cs", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            pcb = lr_cb.table_from({"runId": "r12-cs", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_ca.OnTick(pca, False, False, 1, "BG2600")
            irn_cb.OnTick(pcb, False, False, 1, "BG2600")
            irn_ca.OnTick(pca, True, False, 1, "BG2600")
            self.assertEqual(1, irn_ca.LoadJournal("r12-cs")[0]["dirtyCombat"])
            irn_cb.OnTick(pcb, True, False, 1, "BG2600")
            irn_cb.OnTick(pcb, False, False, 1, "BG2600")
            # A is still fighting -> dirtyCombat MUST remain 1!
            self.assertEqual(1, irn_ca.LoadJournal("r12-cs")[0]["dirtyCombat"])
            lr_cc, irn_cc, _ = _make_fs12()
            pcc = lr_cc.table_from({"runId": "r12-cs", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_cc.SyncOnLoad(pcc)
            # R24: Live A (fresh heartbeat dt=0) must NOT be cleared by C loading.
            self.assertEqual(1, irn_cc.LoadJournal("r12-cs")[0]["dirtyCombat"])
            self.assertEqual(0, irn_cc.LoadJournal("r12-cs")[0]["emergencyReloads"])
            # After A's heartbeat lease expires (>= 15s), C clears abandoned A and charges 1 reload.
            now12[0] += 20
            irn_cc.ResetSession()
            irn_cc.SyncOnLoad(pcc)
            self.assertEqual(1, irn_cc.LoadJournal("r12-cs")[0]["emergencyReloads"])
            self.assertEqual(0, irn_cc.LoadJournal("r12-cs")[0]["dirtyCombat"])
            # Half 2: A enters combat, idle B stalls counter write after reading dirtyCombat=1,
            # A exits combat (0), B finishes -> dirtyCombat stays 0!
            now12[0] += 6; tick12[0] += 80
            irn_ca.OnTick(pca, True, False, 1, "BG2600")
            self.assertEqual(1, irn_ca.LoadJournal("r12-cs")[0]["dirtyCombat"])
            jp_cs = Path(irn_cb.GetJournalPath("r12-cs"))
            orig_wfa_cb = irn_cb["WriteFileAtomic"]
            stalled_cb = [False]
            def _stall_cb_write(p, c, ar=None, er=None):
                if str(p) == str(jp_cs) and not stalled_cb[0]:
                    stalled_cb[0] = True
                    # Simulate A having committed combat-exit ({A: even}, dirtyCombat=0) after B read dirtyCombat=1.
                    d = json.loads(jp_cs.read_text(encoding="utf-8"))
                    cs_map = dict(d.get("combatSessions", {}))
                    for k, v in list(cs_map.items()):
                        if int(v) % 2 == 1:
                            cs_map[k] = int(v) + 1
                    d["combatSessions"] = cs_map
                    d["dirtyCombat"] = 0
                    jp_cs.write_text(json.dumps(d), encoding="utf-8")
                return orig_wfa_cb(p, c, ar, er)
            gg_cb["_py_wfacb"] = _stall_cb_write
            lr_cb.execute("CBRIRN.WriteFileAtomic = function(p, c, ar, er) return _py_wfacb(p, c, ar, er) end")
            irn_cb.UpdateCounters(pcb, lr_cb.table_from({"consoleInterventions": 1}))
            self.assertEqual(0, irn_cb.LoadJournal("r12-cs")[0]["dirtyCombat"])
            self.assertEqual(1, irn_cb.LoadJournal("r12-cs")[0]["consoleInterventions"])
            irn_cb["WriteFileAtomic"] = orig_wfa_cb

    def test_rereview13_all_p1_p2_invariants(self):
        import shutil
        import struct
        import tempfile
        import zlib
        from pathlib import Path

        def _gam13(wt, extra=b""):
            return _make_valid_gam(wt, extra)

        def _sav13(payload):
            name = b"BALDUR.ARE\x00"
            body = zlib.compress(payload)
            return b"SAV V1.0" + struct.pack("<I", len(name)) + name + struct.pack("<II", len(payload), len(body)) + body

        # P1-2: Run-ID generation terminates quickly even when HasAnyRunArtifacts always returns true
        # (e.g. access-denied GetFileAttributesW or unavailable FFI).
        env_id = _make_runtime()
        env_id["lua"].execute("CBRIRN.HasAnyRunArtifacts = function() return true end")
        gen_id = env_id["chm"]._generateRunId()
        self.assertTrue(str(gen_id).startswith("run-"))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "save").mkdir(parents=True, exist_ok=True)
            s1 = root / "save" / "000000001--Quick-Save"
            s1.mkdir()
            (s1 / "BALDUR.GAM").write_bytes(_gam13(10))
            (s1 / "BALDUR.SAV").write_bytes(_sav13(b"init-13"))
            now13, tick13 = [6000], [100]

            def _make_fs13():
                lr = LuaRuntime(unpack_returned_tuples=True)
                lr.execute((ROOT / "chriz-bg-rebalance" / "lua" / "CBRIRN.lua").read_text(encoding="utf-8"))
                irn = lr.globals()["CBRIRN"]
                gg = lr.globals()
                gg["_py_now13"] = lambda: now13[0]
                gg["_py_tick13"] = lambda: tick13[0]
                gg["_py_ex13"] = lambda p: Path(str(p)).is_file()
                gg["_py_de13"] = lambda d: Path(str(d)).is_dir()
                gg["_py_ls13"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table()
                gg["_py_mk13"] = lambda d: (Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
                gg["_py_cp13"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
                gg["_py_mv13"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
                gg["_py_rm13"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
                gg["_py_rmf13"] = lambda p: (Path(str(p)).unlink(missing_ok=True), True)[-1]
                def _w13(p, c):
                    pp = Path(str(p)); pp.parent.mkdir(parents=True, exist_ok=True)
                    tmp = pp.with_name(pp.name + ".pytmp")
                    tmp.write_bytes(c.encode("utf-8") if isinstance(c, str) else bytes(c))
                    tmp.replace(pp)
                    return True
                gg["_py_w13"] = _w13
                irn["_profileRootOverride"] = str(root)
                lr.execute("""
                CBRCHM = { _getWorldTick = function() return _py_tick13() end, _getPlayer1 = function() return nil end, _notify = function() end }
                worldScreen = { OnQuickSaveButtonClick = function() return true end }
                CBRIRN._clockOverride = function() return _py_now13() end
                CBRIRN._fileExistsOverride = function(p) return _py_ex13(p) end
                CBRIRN._dirExistsOverride = function(d) return _py_de13(d) end
                CBRIRN._listDirOverride = function(d) return _py_ls13(d) end
                CBRIRN._mkdirOverride = function(d) return _py_mk13(d) end
                CBRIRN._copyDirOverride = function(s, d) return _py_cp13(s, d) end
                CBRIRN._moveDirOverride = function(s, d) return _py_mv13(s, d) end
                CBRIRN._removeDirOverride = function(d) return _py_rm13(d) end
                CBRIRN._removeFileOverride = function(p) return _py_rmf13(p) end
                CBRIRN._writeOverride = function(p, c) return _py_w13(p, c) end
                """)
                return lr, irn, gg

            # P1-1: Unreadable interval-cur.*.old/BALDUR.SAV during rollback preserves .old (never deletes it).
            lr_r1, irn_r1, gg_r1 = _make_fs13()
            pr1 = lr_r1.table_from({"runId": "r13-p11", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_r1.SyncOnLoad(pr1)
            (s1 / "BALDUR.GAM").write_bytes(_gam13(10)); (s1 / "BALDUR.SAV").write_bytes(_sav13(b"p11-1"))
            self.assertTrue(irn_r1.RequestCheckpoint(pr1, "interval", 1, "BG2600"))
            t13_1 = str(pr1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam13(11, t13_1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav13(b"p11-1s"))
            tick13[0] += 10; irn_r1._pollPendingCheckpoint(pr1, False)
            (s1 / "BALDUR.GAM").write_bytes(_gam13(20)); (s1 / "BALDUR.SAV").write_bytes(_sav13(b"p11-2"))
            self.assertTrue(irn_r1.RequestCheckpoint(pr1, "interval", 1, "BG2600"))
            t13_2 = str(pr1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam13(21, t13_2.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav13(b"p11-2s"))
            tick13[0] += 10; irn_r1._pollPendingCheckpoint(pr1, False)
            broot_r1 = Path(irn_r1.GetRunBackupRoot("r13-p11"))
            (s1 / "BALDUR.GAM").write_bytes(_gam13(30)); (s1 / "BALDUR.SAV").write_bytes(_sav13(b"p11-3"))
            self.assertTrue(irn_r1.RequestCheckpoint(pr1, "interval", 1, "BG2600"))
            t13_3 = str(pr1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam13(31, t13_3.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav13(b"p11-3s"))
            orig_sj1 = irn_r1["SaveJournal"]
            orig_de1 = gg_r1["_py_de13"]
            orig_mv1 = gg_r1["_py_mv13"]
            def _fail_sj1(j, nc=None, ar=None, eps=None, dae=None, opts=None):
                if eps is not None:
                    return False
                return orig_sj1(j, nc, ar, eps, dae, opts)
            def _hide_old_de(d):
                if ".old" in str(d) and "interval-cur" in str(d):
                    return False
                return orig_de1(d)
            def _fail_restore_mv(src, dst):
                if ".old" in str(src) and str(dst) == str(broot_r1 / "interval-cur"):
                    return False
                return orig_mv1(src, dst)
            gg_r1["CBRIRN"]["SaveJournal"] = _fail_sj1
            gg_r1["_py_de13"] = _hide_old_de
            gg_r1["_py_mv13"] = _fail_restore_mv
            orig_cp1 = gg_r1["_py_cp13"]
            gg_r1["_py_cp13"] = lambda s, d: False if ".old" in str(s) else orig_cp1(s, d)
            tick13[0] += 10
            irn_r1._pollPendingCheckpoint(pr1, False)
            old_dirs = [p for p in broot_r1.iterdir() if p.is_dir() and "interval-cur." in p.name and p.name.endswith(".old")]
            self.assertEqual(1, len(old_dirs))
            self.assertIn(t13_2.encode("ascii"), (old_dirs[0] / "BALDUR.GAM").read_bytes())
            self.assertFalse(irn_r1["_state"]["storageWritable"])
            gg_r1["CBRIRN"]["SaveJournal"] = orig_sj1
            gg_r1["_py_de13"] = orig_de1
            gg_r1["_py_mv13"] = orig_mv1
            gg_r1["_py_cp13"] = orig_cp1

            # P1-3: Expired-lease reconciliation re-acquires lock first and re-reads disk + .committed,
            # never regressing activeSnapshotSeq 1 -> 0 or resurrecting cleared combat B=2 -> B=1.
            lr_a3, irn_a3, gg_a3 = _make_fs13()
            lr_b3, irn_b3, gg_b3 = _make_fs13()
            pa3 = lr_a3.table_from({"runId": "r13-p13", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            pb3 = lr_b3.table_from({"runId": "r13-p13", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_a3.OnTick(pa3, False, False, 1, "BG2600")
            irn_b3.OnTick(pb3, True, False, 1, "BG2600")
            self.assertEqual(1, irn_b3.LoadJournal("r13-p13")[0]["dirtyCombat"])
            jp_p13 = Path(irn_a3.GetJournalPath("r13-p13"))
            orig_wfa_a3 = irn_a3["WriteFileAtomic"]
            raced_p13 = [False]
            def _stall_a_p13(p, c, ar=None, er=None):
                if str(p) == str(jp_p13) and not raced_p13[0]:
                    raced_p13[0] = True
                    # Simulate A's delayed atomic write landing AFTER lock expired (31s) and B
                    # already exited combat (B=2) and committed checkpoint #1 to both journal and .committed.
                    now13[0] += 31
                    irn_b3.OnTick(pb3, False, False, 1, "BG2600")
                    tb = str(pb3["stagedCheckpointToken"])
                    (s1 / "BALDUR.GAM").write_bytes(_gam13(41, tb.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav13(b"p13-bs"))
                    tick13[0] += 10
                    irn_b3._pollPendingCheckpoint(pb3, False)
                    assert int(irn_b3.LoadJournal("r13-p13")[0]["activeSnapshotSeq"]) == 1
                    assert int(irn_b3.LoadJournal("r13-p13")[0]["dirtyCombat"]) == 0
                    # Land A's stale payload directly on jp_p13 (simulating stalled rename completing post-expiry).
                    gg_a3["_py_w13"](p, c)
                    return True
                return orig_wfa_a3(p, c, ar, er)
            gg_a3["_py_wfa13"] = _stall_a_p13
            lr_a3.execute("CBRIRN.WriteFileAtomic = function(p, c, ar, er) return _py_wfa13(p, c, ar, er) end")
            irn_a3.UpdateCounters(pa3, lr_a3.table_from({"consoleInterventions": 1}))
            final_p13 = irn_b3.LoadJournal("r13-p13")[0]
            self.assertEqual(1, final_p13["activeSnapshotSeq"])
            self.assertEqual(0, final_p13["dirtyCombat"])
            self.assertEqual(1, final_p13["consoleInterventions"])
            irn_a3["WriteFileAtomic"] = orig_wfa_a3

            # P2-1: Late writes to legacy lockPath / lockPath.confirmed after 31s never destroy C's fresh Mode 2 lease.
            lr_c, irn_c, _ = _make_fs13()
            lr_d, irn_d, _ = _make_fs13()
            pc = lr_c.table_from({"runId": "r13-p21", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            pd = lr_d.table_from({"runId": "r13-p21", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_c.SyncOnLoad(pc)
            irn_d.SyncOnLoad(pd)
            lock_p21 = root / "Ironman" / ".lock_r13-p21"
            stale_ep = now13[0] - 31
            orig_wc = irn_c["WriteFileAtomic"]
            # Hold C's lock inside a journal write hook, replay stale slot-1 & slot-2 writes, verify D gets lock_busy.
            d_res = []
            injected_p21 = [False]
            jp_p21 = Path(irn_c.GetJournalPath("r13-p21"))
            def _replay_stale_slots(p, c, ar=None, er=None):
                if str(p) == str(jp_p21) and not injected_p21[0]:
                    injected_p21[0] = True
                    (lock_p21.with_name(lock_p21.name + ".confirmed")).write_text(f"id=staleB\nowner=B\nepoch={stale_ep}", encoding="utf-8")
                    lock_p21.write_text(f"id=staleA\nowner=A\nepoch={stale_ep}", encoding="utf-8")
                    d_res.append(irn_d.RequestCheckpoint(pd, "interval", 1, "BG2600"))
                return orig_wc(p, c, ar, er)
            lr_c.globals()["_py_wfc21"] = _replay_stale_slots
            lr_c.execute("CBRIRN.WriteFileAtomic = function(p, c, ar, er) return _py_wfc21(p, c, ar, er) end")
            irn_c.UpdateCounters(pc, lr_c.table_from({"consoleInterventions": 1}))
            self.assertEqual([False], d_res)
            self.assertEqual(1, irn_c.LoadJournal("r13-p21")[0]["consoleInterventions"])
            irn_c["WriteFileAtomic"] = orig_wc

            # P2-2: SyncOnLoad dirty-combat cleanup snapshots exact odd entries so a concurrent new fighter stays dirty.
            lr_f1, irn_f1, gg_f1 = _make_fs13()
            lr_f2, irn_f2, _ = _make_fs13()
            pf1 = lr_f1.table_from({"runId": "r13-p22", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            pf2 = lr_f2.table_from({"runId": "r13-p22", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            # Load f2 cleanly first so f2 entering combat does not also count as a second cold reload of oldDeadSession.
            irn_f2.OnTick(pf2, False, False, 1, "BG2600")
            jp_p22 = Path(irn_f1.GetJournalPath("r13-p22"))
            jp_p22.parent.mkdir(parents=True, exist_ok=True)
            jp_p22.write_text(json.dumps({
                "schema": 2, "runId": "r13-p22", "ironman": 1,
                "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0,
                "activeSnapshotSeq": 0, "lastIssuedNonce": 0, "dirtyCombat": 1,
                "combatSessions": {"oldDeadSession": 1}, "lastChapter": 0,
                "emittedCampaigns": {}, "flushedBatches": {}, "updatedAt": now13[0],
            }), encoding="utf-8")
            orig_sj_f1 = irn_f1["SaveJournal"]
            entered_f2 = [False]
            def _race_fighter_in(j, nc=None, ar=None, eps=None, dae=None, opts=None):
                if not entered_f2[0]:
                    entered_f2[0] = True
                    irn_f2.OnTick(pf2, True, False, 1, "BG2600")
                return orig_sj_f1(j, nc, ar, eps, dae, opts)
            gg_f1["CBRIRN"]["SaveJournal"] = _race_fighter_in
            irn_f1.SyncOnLoad(pf1)
            j_after_f1 = irn_f1.LoadJournal("r13-p22")[0]
            self.assertEqual(1, j_after_f1["dirtyCombat"])
            self.assertEqual(2, j_after_f1["combatSessions"]["oldDeadSession"])
            self.assertEqual(1, j_after_f1["emergencyReloads"])
            gg_f1["CBRIRN"]["SaveJournal"] = orig_sj_f1

            # P2-3: Tokenless recreated journal at seq=2 with committed #2 in prev and abandoned #3 in cur
            # must NOT overwrite #2 with abandoned #3 on commit of a new #3 (both real-move and copy-only).
            for copy_only in (False, True):
                run_id = "r13-p23c" if copy_only else "r13-p23m"
                lr_t, irn_t, _ = _make_fs13()
                if copy_only:
                    lr_t.execute("CBRIRN._moveDirOverride = nil")
                broot_t = Path(irn_t.GetRunBackupRoot(run_id))
                (broot_t / "interval-prev").mkdir(parents=True, exist_ok=True)
                (broot_t / "interval-prev" / "BALDUR.GAM").write_bytes(_gam13(20, f"<CEBGTOK:{run_id}#2#1>".encode("ascii")))
                (broot_t / "interval-prev" / "BALDUR.SAV").write_bytes(_sav13(b"good-2"))
                (broot_t / "interval-prev" / "cebg_run_id.txt").write_text(run_id, encoding="utf-8")
                (broot_t / "interval-cur").mkdir(parents=True, exist_ok=True)
                (broot_t / "interval-cur" / "BALDUR.GAM").write_bytes(_gam13(30, f"<CEBGTOK:{run_id}#3#1>".encode("ascii")))
                (broot_t / "interval-cur" / "BALDUR.SAV").write_bytes(_sav13(b"abandoned-3"))
                (broot_t / "interval-cur" / "cebg_run_id.txt").write_text(run_id, encoding="utf-8")
                jp_t = Path(irn_t.GetJournalPath(run_id))
                jp_t.parent.mkdir(parents=True, exist_ok=True)
                jp_t.write_text(json.dumps({
                    "schema": 2, "runId": run_id, "ironman": 1,
                    "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0,
                    "activeSnapshotSeq": 2, "lastIssuedNonce": 2, "committedToken": f"<CEBGTOK:{run_id}#2#2>", "dirtyCombat": 0,
                    "combatSessions": {}, "lastChapter": 0,
                    "emittedCampaigns": {}, "flushedBatches": {}, "updatedAt": now13[0],
                }), encoding="utf-8")
                pt = lr_t.table_from({"runId": run_id, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 2})
                irn_t.SyncOnLoad(pt)
                (s1 / "BALDUR.GAM").write_bytes(_gam13(35)); (s1 / "BALDUR.SAV").write_bytes(_sav13(b"new-3"))
                self.assertTrue(irn_t.RequestCheckpoint(pt, "interval", 1, "BG2600"))
                tn = str(pt["stagedCheckpointToken"])
                (s1 / "BALDUR.GAM").write_bytes(_gam13(36, tn.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav13(b"new-3s"))
                tick13[0] += 10
                irn_t._pollPendingCheckpoint(pt, False)
                prev_gam_t = (broot_t / "interval-prev" / "BALDUR.GAM").read_bytes()
                self.assertIn(b"#2#1", prev_gam_t)
                self.assertNotIn(b"#3#1", prev_gam_t)
                self.assertIn(tn.encode("ascii"), (broot_t / "interval-cur" / "BALDUR.GAM").read_bytes())

            # P3: Copy-only rollback restores owned cur & chapter-XX even if journal was superseded.
            lr_p3, irn_p3, gg_p3 = _make_fs13()
            lr_p3.execute("CBRIRN._moveDirOverride = nil")
            pp3 = lr_p3.table_from({"runId": "r13-p3", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_p3.SyncOnLoad(pp3)
            (s1 / "BALDUR.GAM").write_bytes(_gam13(10)); (s1 / "BALDUR.SAV").write_bytes(_sav13(b"p3-1"))
            self.assertTrue(irn_p3.RequestCheckpoint(pp3, "interval", 1, "BG2600"))
            t3_1 = str(pp3["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam13(11, t3_1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav13(b"p3-1s"))
            tick13[0] += 10; irn_p3._pollPendingCheckpoint(pp3, False)
            (s1 / "BALDUR.GAM").write_bytes(_gam13(20)); (s1 / "BALDUR.SAV").write_bytes(_sav13(b"p3-2"))
            self.assertTrue(irn_p3.RequestCheckpoint(pp3, "chapter", 2, "BG2600"))
            t3_2 = str(pp3["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam13(21, t3_2.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav13(b"p3-2s"))
            jp_p3 = Path(irn_p3.GetJournalPath("r13-p3"))
            broot_p3 = Path(irn_p3.GetRunBackupRoot("r13-p3"))
            orig_sj_p3 = irn_p3["SaveJournal"]
            def _supersede_and_fail(j, nc=None, ar=None, eps=None, dae=None, opts=None):
                if eps is not None:
                    d = json.loads(jp_p3.read_text(encoding="utf-8"))
                    d["activeSnapshotSeq"] = int(eps) + 2
                    jp_p3.write_text(json.dumps(d), encoding="utf-8")
                    return False
                return orig_sj_p3(j, nc, ar, eps, dae, opts)
            gg_p3["CBRIRN"]["SaveJournal"] = _supersede_and_fail
            tick13[0] += 10; irn_p3._pollPendingCheckpoint(pp3, False)
            self.assertIn(t3_1.encode("ascii"), (broot_p3 / "interval-cur" / "BALDUR.GAM").read_bytes())
            self.assertFalse((broot_p3 / "chapter-02").exists())
            gg_p3["CBRIRN"]["SaveJournal"] = orig_sj_p3

    def test_rereview14_all_p1_p2_invariants(self):
        import shutil
        import struct
        import tempfile
        import zlib
        from pathlib import Path

        def _gam14(wt, extra=b""):
            return _make_valid_gam(wt, extra)

        def _sav14(payload):
            name = b"BALDUR.ARE\x00"
            body = zlib.compress(payload)
            return b"SAV V1.0" + struct.pack("<I", len(name)) + name + struct.pack("<II", len(payload), len(body)) + body

        # P2-9: Lowering Custom Insane difficulty before next drift poll/export revokes Certifiably Insane,
        # even if restored before polling.
        env_dd = _make_runtime()
        chm_dd, crt_dd, run_dd, lua_dd = env_dd["chm"], env_dd["crt"], env_dd["run"], env_dd["lua"]
        run_dd.OpenMainMenu()
        run_dd.OpenCustomMenu()
        d_dd = run_dd["_state"]["customDraft"]
        d_dd["difficulty"] = 5
        d_dd["doubleDamage"] = 1
        d_dd["randomisers"]["itemRandomiser"] = False
        sel_dd = run_dd.ConfirmCustomRun()
        p_dd = chm_dd.ApplyPendingRunSelection(sel_dd)
        self.assertEqual(1, p_dd["ddEligible"])
        env_dd["menu_stack"].add("OPTIONS_GAMEPLAY")
        lua_dd.globals()["Infinity_ChangeOption"](12, 3, 8)  # lower Insane -> Core
        self.assertEqual(0, p_dd["ddEligible"])
        lua_dd.globals()["Infinity_ChangeOption"](12, 4, 8)  # restore Insane
        cert_dd = crt_dd.BuildCertificateData("BG1", p_dd)
        self.assertFalse(cert_dd["certifiablyInsane"])
        self.assertNotIn("Certifiably Insane", list(cert_dd["badges"].values()))
        # Also test external baldur.lua drift read right at BuildCertificateData before 30-tick poll.
        p_dd["ddEligible"] = 1
        env_dd["opts"][12] = 3
        cert_dd2 = crt_dd.BuildCertificateData("BG1", p_dd)
        self.assertEqual(0, p_dd["ddEligible"])
        self.assertFalse(cert_dd2["certifiablyInsane"])

        # P2-10: Uncharted without configured CIR downgrades after 45 ticks to tier=3, world=2 (Classic, seed=nil).
        env_u = _make_runtime()
        chm_u, crt_u, run_u = env_u["chm"], env_u["crt"], env_u["run"]
        env_u["globals"]["flpr_state"] = 0
        env_u["world_tick"][0] = 100
        p_u = chm_u.ApplyPendingRunSelection(env_u["lua"].table_from({
            "tier": 1, "requestedTier": 1, "world": 1, "requestedWorld": 1,
            "ironman": 0, "ddEligible": 0, "rules": chm_u["OPTION_DEFAULTS"],
        }))
        chm_u._verifyProfileCirNow(p_u)
        env_u["world_tick"][0] = 150
        chm_u._verifyProfileCirNow(p_u)
        self.assertEqual(3, p_u["tier"])
        self.assertEqual(2, p_u["world"])
        self.assertTrue(p_u["_sessionCirVerified"])
        cert_u = crt_u.BuildCertificateData("BG1", p_u)
        self.assertEqual(2, cert_u["world"])
        self.assertEqual("Classic (Fixed World)", cert_u["worldLabel"])
        self.assertIsNone(cert_u["seed"])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "save").mkdir(parents=True, exist_ok=True)
            s1 = root / "save" / "000000001--Quick-Save"
            s1.mkdir()
            (s1 / "BALDUR.GAM").write_bytes(_gam14(10))
            (s1 / "BALDUR.SAV").write_bytes(_sav14(b"init-14"))
            now14, tick14 = [7000], [100]

            def _make_fs14():
                lr = LuaRuntime(unpack_returned_tuples=True)
                lr.execute((ROOT / "chriz-bg-rebalance" / "lua" / "CBRIRN.lua").read_text(encoding="utf-8"))
                lr.execute((ROOT / "chriz-bg-rebalance" / "lua" / "CBRCRT.lua").read_text(encoding="utf-8"))
                irn = lr.globals()["CBRIRN"]
                crt = lr.globals()["CBRCRT"]
                gg = lr.globals()
                gg["_py_now14"] = lambda: now14[0]
                gg["_py_tick14"] = lambda: tick14[0]
                gg["_py_ex14"] = lambda p: Path(str(p)).is_file()
                gg["_py_de14"] = lambda d: Path(str(d)).is_dir()
                gg["_py_ls14"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table()
                gg["_py_mk14"] = lambda d: (Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
                gg["_py_cp14"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
                gg["_py_mv14"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
                gg["_py_rm14"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
                gg["_py_rmf14"] = lambda p: (Path(str(p)).unlink(missing_ok=True), True)[-1]
                def _w14(p, c):
                    pp = Path(str(p)); pp.parent.mkdir(parents=True, exist_ok=True)
                    tmp = pp.with_name(pp.name + ".pytmp")
                    tmp.write_bytes(c.encode("utf-8") if isinstance(c, str) else bytes(c))
                    tmp.replace(pp)
                    return True
                gg["_py_w14"] = _w14
                irn["_profileRootOverride"] = str(root)
                lr.execute("""
                CBRCHM = {
                    OFFICIAL_RULE_KEYS = {},
                    _getWorldTick = function() return _py_tick14() end,
                    _getPlayer1 = function() return nil end,
                    _isPlayer1Resolved = function() return true end,
                    _notify = function() end,
                }
                worldScreen = { OnQuickSaveButtonClick = function() return true end }
                CBRIRN._clockOverride = function() return _py_now14() end
                CBRIRN._fileExistsOverride = function(p) return _py_ex14(p) end
                CBRIRN._dirExistsOverride = function(d) return _py_de14(d) end
                CBRIRN._listDirOverride = function(d) return _py_ls14(d) end
                CBRIRN._mkdirOverride = function(d) return _py_mk14(d) end
                CBRIRN._copyDirOverride = function(s, d) return _py_cp14(s, d) end
                CBRIRN._moveDirOverride = function(s, d) return _py_mv14(s, d) end
                CBRIRN._removeDirOverride = function(d) return _py_rm14(d) end
                CBRIRN._removeFileOverride = function(p) return _py_rmf14(p) end
                CBRIRN._writeOverride = function(p, c) return _py_w14(p, c) end
                """)
                return lr, irn, crt, gg

            # P1-1: Temporarily unreadable promoted GAM/SAV during rollback keeps interval-cur.*.old intact.
            lr1, irn1, _, gg1 = _make_fs14()
            p1 = lr1.table_from({"runId": "r14-p11", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn1.SyncOnLoad(p1)
            for seq_i in (1, 2):
                (s1 / "BALDUR.GAM").write_bytes(_gam14(10 * seq_i)); (s1 / "BALDUR.SAV").write_bytes(_sav14(f"p11-{seq_i}".encode()))
                self.assertTrue(irn1.RequestCheckpoint(p1, "interval", 1, "BG2600"))
                tok = str(p1["stagedCheckpointToken"])
                (s1 / "BALDUR.GAM").write_bytes(_gam14(10 * seq_i + 1, tok.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav14(f"p11-{seq_i}s".encode()))
                tick14[0] += 10; irn1._pollPendingCheckpoint(p1, False)
                if seq_i == 2:
                    t14_2 = tok
            broot1 = Path(irn1.GetRunBackupRoot("r14-p11"))
            (s1 / "BALDUR.GAM").write_bytes(_gam14(30)); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"p11-3"))
            self.assertTrue(irn1.RequestCheckpoint(p1, "interval", 1, "BG2600"))
            t14_3 = str(p1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam14(31, t14_3.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"p11-3s"))
            orig_sj1 = irn1["SaveJournal"]
            deny_cur_read = [False]
            def _fail_sj1(j, nc=None, ar=None, eps=None, dae=None, opts=None):
                if eps is not None:
                    deny_cur_read[0] = True
                    return False
                return orig_sj1(j, nc, ar, eps, dae, opts)
            def _read_deny_cur(p):
                ps = str(p)
                if deny_cur_read[0] and str(broot1 / "interval-cur") in ps and "old" not in ps and ps.lower().endswith(("baldur.gam", "baldur.sav")):
                    return None
                pp = Path(ps)
                return pp.read_bytes() if pp.is_file() else None
            gg1["CBRIRN"]["SaveJournal"] = _fail_sj1
            gg1["_py_ro14"] = _read_deny_cur
            lr1.execute("CBRIRN._readOverride = function(p) return _py_ro14(p) end")
            tick14[0] += 10; irn1._pollPendingCheckpoint(p1, False)
            old_dirs1 = [d for d in broot1.iterdir() if d.is_dir() and "interval-cur." in d.name and d.name.endswith(".old")]
            self.assertEqual(1, len(old_dirs1))
            self.assertIn(t14_2.encode("ascii"), (old_dirs1[0] / "BALDUR.GAM").read_bytes())
            self.assertFalse(irn1["_state"]["storageWritable"])
            gg1["CBRIRN"]["SaveJournal"] = orig_sj1
            lr1.execute("CBRIRN._readOverride = nil")

            # P1-2: 324 pre-existing nonce claim files with lost/recreated journal still allocate nonce 325 immediately.
            lr2, irn2, _, _ = _make_fs14()
            iron_dir = root / "Ironman"
            iron_dir.mkdir(parents=True, exist_ok=True)
            for ni in range(1, 325):
                (iron_dir / f".nonce_r14-p12_{ni}").write_text("old", encoding="utf-8")
            p2 = lr2.table_from({"runId": "r14-p12", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn2.SyncOnLoad(p2)
            self.assertTrue(irn2.RequestCheckpoint(p2, "interval", 1, "BG2600"))
            self.assertEqual("<CEBGTOK:r14-p12#1#325>", str(p2["stagedCheckpointToken"]))

            # P2-1: Partial file-copy fallback (GAM ok, SAV fail) leaves .inprog_restore, keeps .old,
            # and refuses to rotate mixed GAM2/SAV3 into interval-prev on the next checkpoint.
            lr_f, irn_f, _, gg_f = _make_fs14()
            pf = lr_f.table_from({"runId": "r14-p21f", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_f.SyncOnLoad(pf)
            for seq_i in (1, 2):
                (s1 / "BALDUR.GAM").write_bytes(_gam14(10 * seq_i)); (s1 / "BALDUR.SAV").write_bytes(_sav14(f"f-{seq_i}".encode()))
                self.assertTrue(irn_f.RequestCheckpoint(pf, "interval", 1, "BG2600"))
                tok = str(pf["stagedCheckpointToken"])
                (s1 / "BALDUR.GAM").write_bytes(_gam14(10 * seq_i + 1, tok.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav14(f"f-{seq_i}s".encode()))
                tick14[0] += 10; irn_f._pollPendingCheckpoint(pf, False)
                if seq_i == 2:
                    tf_2 = tok
            broot_f = Path(irn_f.GetRunBackupRoot("r14-p21f"))
            (s1 / "BALDUR.GAM").write_bytes(_gam14(30)); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"f-3"))
            self.assertTrue(irn_f.RequestCheckpoint(pf, "interval", 1, "BG2600"))
            tf_3 = str(pf["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam14(31, tf_3.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"f-3s"))
            orig_sjf, orig_mvf, orig_wf = irn_f["SaveJournal"], gg_f["_py_mv14"], gg_f["_py_w14"]
            def _fail_sjf(j, nc=None, ar=None, eps=None, dae=None, opts=None):
                if eps is not None:
                    return False
                return orig_sjf(j, nc, ar, eps, dae, opts)
            def _fail_cur_rb_mv(src, dst):
                if str(src) == str(broot_f / "interval-cur") and ".staging" in str(dst):
                    return False
                if ".old" in str(src) and str(dst) == str(broot_f / "interval-cur"):
                    return False
                return orig_mvf(src, dst)
            def _fail_sav_fallback(p, c):
                ps = str(p)
                if str(broot_f / "interval-cur") in ps and "old" not in ps and ps.lower().endswith("baldur.sav"):
                    return False
                return orig_wf(p, c)
            gg_f["CBRIRN"]["SaveJournal"] = _fail_sjf
            gg_f["_py_mv14"] = _fail_cur_rb_mv
            gg_f["_py_w14"] = _fail_sav_fallback
            lr_f.execute("CBRIRN._copyDirOverride = nil")
            tick14[0] += 10; irn_f._pollPendingCheckpoint(pf, False)
            self.assertTrue((broot_f / "interval-cur" / ".inprog_restore").is_file())
            self.assertEqual(1, len([d for d in broot_f.iterdir() if d.is_dir() and "interval-cur." in d.name and d.name.endswith(".old")]))
            gg_f["CBRIRN"]["SaveJournal"] = orig_sjf
            gg_f["_py_mv14"] = orig_mvf
            gg_f["_py_w14"] = orig_wf
            gg_f["_py_cp14"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
            lr_f.execute("CBRIRN._copyDirOverride = function(s, d) return _py_cp14(s, d) end")
            # Next checkpoint sees .inprog_restore in interval-cur -> refuses to rotate mixed cur into interval-prev!
            # interval-prev must still hold intact checkpoint #2 (tf_2 / f-2s), NOT mixed GAM2/SAV3.
            self.assertIn(tf_2.encode("ascii"), (broot_f / "interval-prev" / "BALDUR.GAM").read_bytes())
            self.assertEqual(_sav14(b"f-2s"), (broot_f / "interval-prev" / "BALDUR.SAV").read_bytes())
            now14[0] += 35; tick14[0] += 500
            (s1 / "BALDUR.GAM").write_bytes(_gam14(40)); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"f-4"))
            self.assertTrue(irn_f.RequestCheckpoint(pf, "interval", 1, "BG2600"))
            tf_4 = str(pf["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam14(41, tf_4.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"f-4s"))
            tick14[0] += 10; irn_f._pollPendingCheckpoint(pf, False)
            self.assertIn(tf_2.encode("ascii"), (broot_f / "interval-prev" / "BALDUR.GAM").read_bytes())
            self.assertEqual(_sav14(b"f-2s"), (broot_f / "interval-prev" / "BALDUR.SAV").read_bytes())
            self.assertNotIn(tf_3.encode("ascii"), (broot_f / "interval-prev" / "BALDUR.GAM").read_bytes())
            self.assertIn(tf_4.encode("ascii"), (broot_f / "interval-cur" / "BALDUR.GAM").read_bytes())

            # P2-2: Delete primary <runId>.json and cold-load older profile -> recovers ckpt 1 & deaths=1 from .committed!
            lr_m, irn_m, _, _ = _make_fs14()
            pm = lr_m.table_from({"runId": "r14-p22", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_m.SyncOnLoad(pm)
            irn_m.UpdateCounters(pm, lr_m.table_from({"deaths": 1}))
            (s1 / "BALDUR.GAM").write_bytes(_gam14(50)); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"m-1"))
            self.assertTrue(irn_m.RequestCheckpoint(pm, "interval", 1, "BG2600"))
            tm = str(pm["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam14(51, tm.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"m-1s"))
            tick14[0] += 10; irn_m._pollPendingCheckpoint(pm, False)
            jp_m = Path(irn_m.GetJournalPath("r14-p22"))
            jp_m.unlink()
            lr_m2, irn_m2, _, _ = _make_fs14()
            pm_old = lr_m2.table_from({"runId": "r14-p22", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_m2.SyncOnLoad(pm_old)
            self.assertEqual(1, irn_m2.LoadJournal("r14-p22")[0]["activeSnapshotSeq"])
            self.assertEqual(1, irn_m2.LoadJournal("r14-p22")[0]["deaths"])

            # P2-3: Two Mode 2 writers pass empty-lock check 1s apart; B commits & releases while A pauses before slot create;
            # A must fail with lock_busy and never erase B's intervention.
            lr_la, irn_la, _, gg_la = _make_fs14()
            lr_lb, irn_lb, _, _ = _make_fs14()
            pla = lr_la.table_from({"runId": "r14-p23", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            plb = lr_lb.table_from({"runId": "r14-p23", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_la.SyncOnLoad(pla)
            irn_lb.SyncOnLoad(plb)
            orig_wla = gg_la["_py_w14"]
            paused_once = [False]
            def _pause_a_after_wr1(p, c):
                if not paused_once[0] and Path(str(p)).name == ".lock_r14-p23":
                    paused_once[0] = True
                    # Simulate B also passing empty-lock check 1s later before A's wr1 lands,
                    # committing consoleInterventions=1 and releasing its lease, then A resuming.
                    now14[0] += 1
                    irn_lb.UpdateCounters(plb, lr_lb.table_from({"consoleInterventions": 1}))
                    assert int(irn_lb.LoadJournal("r14-p23")[0]["consoleInterventions"]) == 1
                return orig_wla(p, c)
            gg_la["_py_w14"] = _pause_a_after_wr1
            irn_la.UpdateCounters(pla, lr_la.table_from({"deaths": 1}))
            self.assertEqual(1, irn_lb.LoadJournal("r14-p23")[0]["consoleInterventions"])
            self.assertEqual(0, irn_lb.LoadJournal("r14-p23")[0]["deaths"])
            gg_la["_py_w14"] = orig_wla

            # P2-4: 31s stalled checkpoint 2 with no competitor reconciles & returns true without rollback;
            # equal-seq contention preserves winning token #2#50 over #2#2.
            lr_c2, irn_c2, _, gg_c2 = _make_fs14()
            pc2 = lr_c2.table_from({"runId": "r14-p24", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_c2.SyncOnLoad(pc2)
            (s1 / "BALDUR.GAM").write_bytes(_gam14(60)); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"c2-1"))
            self.assertTrue(irn_c2.RequestCheckpoint(pc2, "interval", 1, "BG2600"))
            tc1 = str(pc2["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam14(61, tc1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"c2-1s"))
            tick14[0] += 10; irn_c2._pollPendingCheckpoint(pc2, False)
            (s1 / "BALDUR.GAM").write_bytes(_gam14(70)); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"c2-2"))
            self.assertTrue(irn_c2.RequestCheckpoint(pc2, "interval", 1, "BG2600"))
            tc2 = str(pc2["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam14(71, tc2.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"c2-2s"))
            jp_c2 = Path(irn_c2.GetJournalPath("r14-p24"))
            orig_wfa_c2 = irn_c2["WriteFileAtomic"]
            stalled_c2 = [False]
            def _stall_c2(p, c, ar=None, er=None):
                if str(p) == str(jp_c2) and not stalled_c2[0]:
                    stalled_c2[0] = True
                    now14[0] += 31
                    gg_c2["_py_w14"](p, c)
                    return True
                return orig_wfa_c2(p, c, ar, er)
            gg_c2["_py_wfac2"] = _stall_c2
            lr_c2.execute("CBRIRN.WriteFileAtomic = function(p, c, ar, er) return _py_wfac2(p, c, ar, er) end")
            tick14[0] += 10; irn_c2._pollPendingCheckpoint(pc2, False)
            j_c2 = irn_c2.LoadJournal("r14-p24")[0]
            self.assertEqual(2, j_c2["activeSnapshotSeq"])
            self.assertEqual(tc2, j_c2["committedToken"])
            broot_c2 = Path(irn_c2.GetRunBackupRoot("r14-p24"))
            self.assertIn(tc2.encode("ascii"), (broot_c2 / "interval-cur" / "BALDUR.GAM").read_bytes())
            irn_c2["WriteFileAtomic"] = orig_wfa_c2
            # Half 2: equal-seq contention preserves winner #2#50 in .committed over #2#2!
            j_win = json.loads(jp_c2.read_text(encoding="utf-8"))
            j_win["lastIssuedNonce"] = 50
            j_win["committedToken"] = "<CEBGTOK:r14-p24#2#50>"
            jp_c2.with_name(jp_c2.name + ".committed").write_text(json.dumps(j_win), encoding="utf-8")
            j_lose = json.loads(jp_c2.read_text(encoding="utf-8"))
            j_lose["lastIssuedNonce"] = 50
            j_lose["committedToken"] = "<CEBGTOK:r14-p24#2#2>"
            jp_c2.write_text(json.dumps(j_lose), encoding="utf-8")
            self.assertEqual("<CEBGTOK:r14-p24#2#50>", irn_c2.LoadJournal("r14-p24")[0]["committedToken"])

            # P2-5: Two sessions each record 1 death across an expired lease -> deaths == 2.
            lr_d1, irn_d1, _, gg_d1 = _make_fs14()
            lr_d2, irn_d2, _, _ = _make_fs14()
            pd1 = lr_d1.table_from({"runId": "r14-p25", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            pd2 = lr_d2.table_from({"runId": "r14-p25", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_d1.SyncOnLoad(pd1)
            irn_d2.SyncOnLoad(pd2)
            jp_d = Path(irn_d1.GetJournalPath("r14-p25"))
            orig_wfa_d1 = irn_d1["WriteFileAtomic"]
            raced_d = [False]
            def _stall_d1(p, c, ar=None, er=None):
                if str(p) == str(jp_d) and not raced_d[0]:
                    raced_d[0] = True
                    now14[0] += 31
                    irn_d2.UpdateCounters(pd2, lr_d2.table_from({"deaths": 1}))
                    gg_d1["_py_w14"](p, c)
                    return True
                return orig_wfa_d1(p, c, ar, er)
            gg_d1["_py_wfad"] = _stall_d1
            lr_d1.execute("CBRIRN.WriteFileAtomic = function(p, c, ar, er) return _py_wfad(p, c, ar, er) end")
            irn_d1.UpdateCounters(pd1, lr_d1.table_from({"deaths": 1}))
            self.assertEqual(2, irn_d2.LoadJournal("r14-p25")[0]["deaths"])
            irn_d1["WriteFileAtomic"] = orig_wfa_d1

            # P2-6: Stale ckpt-1 primary write after ckpt 2 committed never regresses .committed on next ordinary write.
            jp_p26 = Path(irn_c2.GetJournalPath("r14-p26"))
            jp_p26.parent.mkdir(parents=True, exist_ok=True)
            j_comm26 = {"schema": 2, "runId": "r14-p26", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0,
                        "activeSnapshotSeq": 2, "lastIssuedNonce": 2, "committedToken": "<CEBGTOK:r14-p26#2#2>",
                        "dirtyCombat": 0, "combatSessions": {}, "lastChapter": 3, "emittedCampaigns": {}, "flushedBatches": {}, "updatedAt": now14[0]}
            j_prim26 = dict(j_comm26, activeSnapshotSeq=1, committedToken="<CEBGTOK:r14-p26#1#1>", lastChapter=1)
            jp_p26.with_name(jp_p26.name + ".committed").write_text(json.dumps(j_comm26), encoding="utf-8")
            jp_p26.write_text(json.dumps(j_prim26), encoding="utf-8")
            lr_26, irn_26, _, _ = _make_fs14()
            p26 = lr_26.table_from({"runId": "r14-p26", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1})
            irn_26.SyncOnLoad(p26)
            irn_26.UpdateCounters(p26, lr_26.table_from({"consoleInterventions": 1}))
            comm_after26 = json.loads(jp_p26.with_name(jp_p26.name + ".committed").read_text(encoding="utf-8"))
            self.assertEqual(2, comm_after26["activeSnapshotSeq"])
            self.assertEqual(3, comm_after26["lastChapter"])
            self.assertEqual(1, comm_after26["consoleInterventions"])

            # P2-7: Same-seq mirror lastChapter=4 preserved across reconciliation & retry.
            jp_p27 = Path(irn_26.GetJournalPath("r14-p27"))
            j27_m = {"schema": 2, "runId": "r14-p27", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0,
                     "activeSnapshotSeq": 2, "lastIssuedNonce": 2, "committedToken": "<CEBGTOK:r14-p27#2#2>",
                     "dirtyCombat": 0, "combatSessions": {}, "lastChapter": 4, "emittedCampaigns": {}, "flushedBatches": {}, "updatedAt": now14[0]}
            j27_p = dict(j27_m, lastChapter=1)
            jp_p27.with_name(jp_p27.name + ".committed").write_text(json.dumps(j27_m), encoding="utf-8")
            jp_p27.write_text(json.dumps(j27_p), encoding="utf-8")
            p27 = lr_26.table_from({"runId": "r14-p27", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 2})
            irn_26.ResetSession()
            irn_26.SyncOnLoad(p27)
            irn_26.UpdateCounters(p27, lr_26.table_from({"consoleInterventions": 1}))
            self.assertEqual(4, irn_26.LoadJournal("r14-p27")[0]["lastChapter"])

            # P2-8: Failed MarkCampaignEmitted flushes on next healthy OnTick; reloading earlier profile never overwrites Gold cert.
            lr_e, irn_e, crt_e, gg_e = _make_fs14()
            pe = lr_e.table_from({"runId": "r14-p28", "ironman": 1, "tier": 1, "world": 2, "ddEligible": 0,
                                  "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0,
                                  "rules": lr_e.table()})
            irn_e.SyncOnLoad(pe)
            orig_mkem = irn_e["MarkCampaignEmitted"]
            gg_e["CBRIRN"]["MarkCampaignEmitted"] = lambda pr, c: False
            c_gold = crt_e.EmitCampaign("BG1", pe, False)
            self.assertIsNotNone(c_gold)
            self.assertEqual(1, c_gold["tier"])
            gg_e["CBRIRN"]["MarkCampaignEmitted"] = orig_mkem
            now14[0] += 35; tick14[0] += 500
            irn_e.OnTick(pe, False, False, 1, "BG2600")
            self.assertTrue(irn_e.LoadJournal("r14-p28")[0]["emittedCampaigns"]["BG1"])
            # Simulate reloading an earlier Custom profile without emittedCampaigns -> existing Gold cert is NOT overwritten!
            pe_old = lr_e.table_from({"runId": "r14-p28", "ironman": 1, "tier": 3, "world": 2, "ddEligible": 0,
                                      "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0,
                                      "emittedCampaigns": lr_e.table(), "rules": lr_e.table()})
            c_keep = crt_e.EmitCampaign("BG1", pe_old, False)
            self.assertEqual(1, c_keep["tier"])
            cert_disk = json.loads((root / "Certificates" / "r14-p28-BG1.json").read_text(encoding="utf-8"))
            self.assertEqual(1, cert_disk["tier"])

            # P3: Copy-only rollback preserves .bak when restore fails.
            lr_b, irn_b, _, gg_b = _make_fs14()
            lr_b.execute("CBRIRN._moveDirOverride = nil")
            pb = lr_b.table_from({"runId": "r14-p3", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_b.SyncOnLoad(pb)
            (s1 / "BALDUR.GAM").write_bytes(_gam14(10)); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"p3-1"))
            self.assertTrue(irn_b.RequestCheckpoint(pb, "interval", 1, "BG2600"))
            tp3_1 = str(pb["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam14(11, tp3_1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"p3-1s"))
            tick14[0] += 10; irn_b._pollPendingCheckpoint(pb, False)
            (s1 / "BALDUR.GAM").write_bytes(_gam14(20)); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"p3-2"))
            self.assertTrue(irn_b.RequestCheckpoint(pb, "interval", 1, "BG2600"))
            tp3_2 = str(pb["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_gam14(21, tp3_2.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_sav14(b"p3-2s"))
            broot_b = Path(irn_b.GetRunBackupRoot("r14-p3"))
            orig_sjb, orig_cpb = irn_b["SaveJournal"], gg_b["_py_cp14"]
            gg_b["CBRIRN"]["SaveJournal"] = lambda j, nc=None, ar=None, eps=None, dae=None, opts=None: False if eps is not None else orig_sjb(j, nc, ar, eps, dae, opts)
            gg_b["_py_cp14"] = lambda s, d: False if ".bak" in str(s) and str(d) == str(broot_b / "interval-cur") else orig_cpb(s, d)
            tick14[0] += 10; irn_b._pollPendingCheckpoint(pb, False)
            baks = [d for d in broot_b.iterdir() if d.is_dir() and "interval-cur." in d.name and d.name.endswith(".bak")]
            self.assertEqual(1, len(baks))
            self.assertFalse(irn_b["_state"]["storageWritable"])
            gg_b["CBRIRN"]["SaveJournal"] = orig_sjb
            gg_b["_py_cp14"] = orig_cpb

    def test_rereview15_all_p1_p2_invariants(self):
        """Regression coverage for Re-Review #15 R01-R15, R18, R21, R24, R25 across explicit Lua backends."""
        from lupa.lua55 import LuaRuntime as Lua55
        try:
            from lupa.luajit21 import LuaRuntime as LuaJit21
        except ImportError:
            LuaJit21 = None

        # R01: Repeated _getWin32() / Documents lookups under LuaJIT 2.1 never exhaust CType table.
        if LuaJit21 is not None:
            jit_lr = LuaJit21(unpack_returned_tuples=True)
            jit_lr.execute((LUA_DIR / "CBRIRN.lua").read_text(encoding="utf-8"))
            jit_irn = jit_lr.globals()["CBRIRN"]
            for _ in range(2500):
                jit_irn.GetDocumentsDir()
                jit_irn._fileExists("C:\\nonexistent_cbrirn_r01_probe.txt")
            # Confirm fresh ffi.cdef still succeeds afterward.
            jit_lr.execute('local ffi = require("ffi"); if ffi.os == "Windows" then ffi.cdef("typedef struct { int cbr_r01_ok; } CBR_R01_PROBE;") end')

        # R25: 1 MiB DEFLATE entry validation uses bounded sliding window (< 0.5 MiB Lua heap delta).
        big_payload = (b"BALDUR_GATE_EET_SAVE_PAYLOAD_0123456789ABCDEF" * 24000)[:1024 * 1024]
        big_sav = _make_sav(big_payload, level=6)
        for label, RT in (("lua55", Lua55), ("luajit21", LuaJit21)):
            if RT is None:
                continue
            lr_m = RT(unpack_returned_tuples=True)
            lr_m.execute((LUA_DIR / "CBRIRN.lua").read_text(encoding="utf-8"))
            # R25: 1 MiB DEFLATE entry validation uses bounded sliding window (< 512 KiB peak Lua heap with GC stopped).
            lr_m.execute("collectgarbage('collect'); collectgarbage('collect'); collectgarbage('stop')")
            before_kb = lr_m.eval("collectgarbage('count')")
            self.assertTrue(lr_m.globals()["CBRIRN"]._validateSavBytes(big_sav), label)
            peak_kb = lr_m.eval("collectgarbage('count')")
            lr_m.execute("collectgarbage('restart'); collectgarbage('collect'); collectgarbage('collect')")
            after_kb = lr_m.eval("collectgarbage('count')")
            self.assertLess(peak_kb - before_kb, 512.0, f"{label} peak={peak_kb - before_kb:.1f} KiB")
            self.assertLess(after_kb - before_kb, 128.0, f"{label} retained={after_kb - before_kb:.1f} KiB")

        # R04: Zero-filled GAMEV2.0 header with appended token is rejected.
        env = _make_runtime()
        irn, chm, crt, run, lua, g = env["irn"], env["chm"], env["crt"], env["run"], env["lua"], env["g"]
        zero_gam = bytearray(0xB4 + 84)
        zero_gam[0:8] = b"GAMEV2.0"
        zero_gam.extend(b"<CEBGTOK:run-z#1#1>")
        self.assertFalse(irn._validateGamBytes(bytes(zero_gam)))
        self.assertTrue(irn._validateGamBytes(_make_valid_gam(10, b"<CEBGTOK:run-z#1#1>")))

        # R02: QuitGame defers until checkpoint commit succeeds; failure arms 15s explicit quit-without-saving.
        with tempfile.TemporaryDirectory(prefix="cbr-r15-") as raw:
            root = Path(raw)
            (root / "save" / "000000001--Quick-Save").mkdir(parents=True)
            s1 = root / "save" / "000000001--Quick-Save"
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(1))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"init"))

            def _make_fs15(clk_ref, tick_ref):
                lr = Lua55(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
                gg = lr.globals()
                gg["_py_clk15"] = lambda: clk_ref[0]
                gg["_py_tick15"] = lambda: tick_ref[0]
                gg["_py_exists15"] = lambda p: Path(str(p)).is_file()
                gg["_py_direx15"] = lambda d: Path(str(d)).is_dir()
                gg["_py_mkdir15"] = lambda d: (Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
                gg["_py_rmf15"] = lambda p: (Path(str(p)).unlink(missing_ok=True), True)[-1]
                gg["_py_mv15"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
                gg["_py_cp15"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
                gg["_py_rmd15"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
                gg["_py_list15"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table_from([])
                def _w15(path, content):
                    pp = Path(str(path))
                    pp.parent.mkdir(parents=True, exist_ok=True)
                    pp.write_bytes(content.encode("utf-8") if isinstance(content, str) else bytes(content))
                    return True
                gg["_py_w15"] = _w15
                lr.execute((LUA_DIR / "CBRIRN.lua").read_text(encoding="utf-8"))
                lr.execute((LUA_DIR / "CBRCRT.lua").read_text(encoding="utf-8"))
                lr.execute((LUA_DIR / "CBRCHM.lua").read_text(encoding="utf-8"))
                ii = gg["CBRIRN"]
                ii["_profileRootOverride"] = str(root)
                lr.execute("""
                CBRCAP = { isEet = true, hasBg2Content = true, hasToBBalthazar = true, hasSodBridge = true, hasBaeloth = true,
                           hasStaticStrictPotions330 = false, hasDragonsHook = true, hasEmotionHook = true,
                           hasStrictPotionsHook = true, hasBackTravelHook = true, hasBaelothHook = true,
                           hasXpCapsConfig = true, hasXpCapsPolicy = true }
                CBRARN = { SetConfig = function() end }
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
                CBRIRN._clockOverride = function() return _py_clk15() end
                CBRIRN._fileExistsOverride = function(p) return _py_exists15(p) end
                CBRIRN._dirExistsOverride = function(d) return _py_direx15(d) end
                CBRIRN._mkdirOverride = function(d) return _py_mkdir15(d) end
                CBRIRN._removeFileOverride = function(p) return _py_rmf15(p) end
                CBRIRN._moveDirOverride = function(s, d) return _py_mv15(s, d) end
                CBRIRN._copyDirOverride = function(s, d) return _py_cp15(s, d) end
                CBRIRN._removeDirOverride = function(d) return _py_rmd15(d) end
                CBRIRN._writeOverride = function(p, c) return _py_w15(p, c) end
                CBRIRN._listDirOverride = function(d) return _py_list15(d) end
                CBRCHM._getWorldTick = function() return _py_tick15() end
                CBRCHM._isPlayer1Resolved = function() return true end
                """)
                return lr, ii, gg["CBRCHM"], gg["CBRCRT"], gg

            clk15, tick15 = [1000], [100]
            lr_q, irn_q, chm_q, crt_q, gg_q = _make_fs15(clk15, tick15)
            quit_calls = []
            gg_q["_py_quit15"] = lambda: quit_calls.append(True)
            gg_q["_py_qs15"] = lambda _f: False
            lr_q.execute("""
            optionsScreen = { QuitGame = function() _py_quit15() end, SaveGame = function() end, LoadGame = function() end }
            worldScreen = { OnQuickSaveButtonClick = function(self, f) return _py_qs15(f) end, OnRestButtonClick = function() end }
            storeScreen = { OnRentRoomButtonClick = function() end }
            saveScreen = { SaveGame = function() end }
            loadScreen = { LoadGame = function() end }
            startEngine = { OnContinueGame = function() end }
            Infinity_PushMenu = function() end
            """)
            irn_q.InstallMenuGuards()
            p_q = lr_q.table_from({"runId": "r15-quit", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            chm_q["_state"]["profile"] = p_q
            irn_q.SyncOnLoad(p_q)
            gg_q["optionsScreen"]["QuitGame"](gg_q["optionsScreen"])
            self.assertEqual([], quit_calls)
            # Second quit within 15s explicitly confirms quit without saving.
            gg_q["optionsScreen"]["QuitGame"](gg_q["optionsScreen"])
            self.assertEqual([True], quit_calls)

            # R03: Foreign untagged multiplayer quicksave is never adopted while waiting for expected token.
            lr_3, irn_3, chm_3, _, gg_3 = _make_fs15(clk15, tick15)
            s2 = root / "save" / "000000001--Quick-Save-2"
            s2.mkdir(parents=True, exist_ok=True)
            (s2 / "BALDUR.GAM").write_bytes(_make_valid_gam(5))
            (s2 / "BALDUR.SAV").write_bytes(_make_sav(b"s2-old"))
            gg_3["_py_qs3"] = lambda _f: True
            lr_3.execute("worldScreen = { OnQuickSaveButtonClick = function(self, f) return _py_qs3(f) end }")
            p_3 = lr_3.table_from({"runId": "r15-r03", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_3.SyncOnLoad(p_3)
            self.assertTrue(irn_3.RequestCheckpoint(p_3, "interval", 1, "BG2600"))
            (s2 / "BALDUR.GAM").write_bytes(_make_valid_gam(99))
            (s2 / "BALDUR.SAV").write_bytes(_make_sav(b"foreign-mp-untagged"))
            tick15[0] += 10
            irn_3._pollPendingCheckpoint(p_3, False)
            self.assertEqual(0, irn_3.LoadJournal("r15-r03")[0]["activeSnapshotSeq"])
            self.assertIsNotNone(irn_3["_state"]["pendingCheckpoint"])

            # R05: Cold load of existing seq-5 Ironman save without either journal marks journalContinuityLost.
            lr_5, irn_5, _, _, _ = _make_fs15(clk15, tick15)
            p_5 = lr_5.table_from({
                "runId": "r15-r05", "ironman": 1, "deaths": 0, "emergencyReloads": 0,
                "consoleInterventions": 0, "activeSnapshotSeq": 5,
                "stagedSnapshotSeq": 6, "stagedCheckpointToken": "<CEBGTOK:r15-r05#6#1>",
            })
            j_5 = irn_5.SyncOnLoad(p_5)
            self.assertEqual(1, j_5["journalContinuityLost"])
            self.assertTrue(p_5["journalContinuityLost"])
            self.assertFalse(irn_5.IsJournalVerified(p_5))

            # R06: Semantic journal validation rejects ironman=0 on Ironman load, mismatched token run/seq/nonce, and bare seq>0.
            jp_6 = Path(irn_5.GetJournalPath("r15-r06"))
            bad_journals = [
                {"schema": 2, "runId": "r15-r06", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0,
                 "activeSnapshotSeq": 4, "lastIssuedNonce": 8, "committedToken": "<CEBGTOK:other#4#8>"},
                {"schema": 2, "runId": "r15-r06", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0,
                 "activeSnapshotSeq": 4, "lastIssuedNonce": 8, "committedToken": "<CEBGTOK:r15-r06#8#8>"},
                {"schema": 2, "runId": "r15-r06", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0,
                 "activeSnapshotSeq": 4, "lastIssuedNonce": 2, "committedToken": "<CEBGTOK:r15-r06#4#8>"},
                {"schema": 2, "runId": "r15-r06", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0,
                 "activeSnapshotSeq": 4, "lastIssuedNonce": 0, "committedToken": ""},
                {"schema": 2, "runId": "r15-r06", "ironman": 2, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0,
                 "activeSnapshotSeq": 0, "lastIssuedNonce": 0},
            ]
            for bj in bad_journals:
                jp_6.write_text(json.dumps(bj), encoding="utf-8")
                self.assertEqual("read_error", irn_5.LoadJournal("r15-r06")[1], bj)

            # R07: Stale loaded world B cannot reserve seq 7 after A committed seq 6.
            lr_a7, irn_a7, _, _, gg_a7 = _make_fs15(clk15, tick15)
            lr_b7, irn_b7, _, _, gg_b7 = _make_fs15(clk15, tick15)
            gg_a7["_py_save7"] = lambda prof, r, ch, ar, seq, tok: (
                (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(int(seq), str(tok).encode("ascii"))),
                (s1 / "BALDUR.SAV").write_bytes(_make_sav(f"a7-{seq}".encode("ascii"))),
                str(s1),
            )[-1]
            lr_a7.execute("CBRIRN._requestSaveOverride = function(...) return _py_save7(...) end")
            pa7 = lr_a7.table_from({"runId": "r15-r07", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            pb7 = lr_b7.table_from({"runId": "r15-r07", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_a7.SyncOnLoad(pa7)
            irn_b7.SyncOnLoad(pb7)
            self.assertTrue(irn_a7.RequestCheckpoint(pa7, "interval", 1, "BG2600"))
            self.assertEqual(1, irn_a7.LoadJournal("r15-r07")[0]["activeSnapshotSeq"])
            self.assertFalse(irn_b7.IsJournalVerified(pb7))
            self.assertFalse(irn_b7.RequestCheckpoint(pb7, "interval", 1, "BG2600"))
            self.assertEqual(1, irn_b7.LoadJournal("r15-r07")[0]["activeSnapshotSeq"])
            self.assertGreaterEqual(irn_b7.LoadJournal("r15-r07")[0]["emergencyReloads"], 1)

            # R08: Checkpoint timeout sets manualSaveFallbackUsed=1 and withholds Unbroken.
            lr_8, irn_8, _, _, gg_8 = _make_fs15(clk15, tick15)
            gg_8["_py_qs8"] = lambda _f: True
            lr_8.execute("worldScreen = { OnQuickSaveButtonClick = function(self, f) return _py_qs8(f) end }")
            p_8 = lr_8.table_from({"runId": "r15-r08", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_8.SyncOnLoad(p_8)
            self.assertTrue(irn_8.RequestCheckpoint(p_8, "interval", 1, "BG2600"))
            clk15[0] += 20; tick15[0] += 20
            irn_8._pollPendingCheckpoint(p_8, False)
            self.assertEqual(1, p_8["manualSaveFallbackUsed"])
            self.assertFalse(irn_8.IsJournalVerified(p_8))

            # R09: Missing marshal payload on existing Silver Ironman save recovers tier/Ironman & withholds official cert.
            env9 = _make_runtime()
            env9["globals"].update({"CEBG_RUN_PROFILE_V": 1, "CEBG_RUN_TIER": 2, "CEBG_RUN_IRONMAN": 1})
            env9["chm"]["_state"]["profile"] = None
            env9["chm"]["_state"]["marshalledProfile"] = None
            p9 = env9["chm"].GetRunProfile()
            self.assertEqual(1, p9["ironman"])
            self.assertTrue(p9["marshalIdentityLost"])
            self.assertEqual(3, p9["tier"])

            # R10: Imported tier=1 profile with r_Enabled=0 reconciles down to Custom (tier=3).
            env10 = _make_runtime()
            p10 = env10["lua"].table_from({
                "runId": "r15-r10", "tier": 1, "world": 2, "ironman": 0, "ddEligible": 0,
                "rules": env10["lua"].table_from({"Enabled": 0}),
            })
            self.assertEqual(3, env10["chm"].ReconcileProfileTier(p10))
            self.assertEqual(3, p10["tier"])

            # R11: Standalone 370 without companion providers withholds Gold/Silver.
            env11 = _make_runtime()
            env11["lua"].execute("CZCombatQuickLoot = nil; CBMEWP = nil; CBMBAE = nil")
            p11 = env11["run"].ApplyPendingSelection() if False else env11["lua"].table_from({
                "runId": "r15-r11", "tier": 1, "world": 2, "ironman": 0, "ddEligible": 0,
                "rules": env11["run"].BuildDefaultRulesForTier(1),
            })
            self.assertEqual(3, env11["chm"].ReconcileProfileTier(p11))

            # R12: Persisted cirVerified=1 is ignored after reload; session-local verification required.
            env12 = _make_runtime()
            m_data = env12["lua"].table_from({
                "v": 1, "runId": "r15-r12", "tier": 1, "world": 1, "requestedWorld": 1,
                "ironman": 0, "cirVerified": 1, "capturedRevision": "a" * 64, "r_Enabled": 1,
            })
            env12["marshal"]["CEBG_RunProfile"][1](env12["p0"], m_data)
            p12 = env12["chm"]["_state"]["profile"]
            self.assertFalse(p12["_sessionCirVerified"])

            # R14 & R15: Failed JSON export rolls back HTML cleanly; incomplete cert JSON/HTML rejected.
            lr_c, irn_c, chm_c, crt_c, gg_c = _make_fs15(clk15, tick15)
            p_c = lr_c.table_from({
                "runId": "r15-r14", "tier": 1, "world": 2, "ironman": 0, "ddEligible": 0,
                "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0,
                "rules": lr_c.table_from({"Enabled": 1, "NoCombatQuickLoot": 1, "OncePerSpellLearnXP": 1,
                    "ChapterXpCaps": 1, "PhysicalResCap": 1, "StoreVigilance": 1, "EmotionNoStack": 1,
                    "LethalDragonMelee": 1, "BridgeSequencers": 1, "StrictPotions": 1, "BackTravelClosed": 1,
                    "BaelothSpellbook": 1, "BlockTraps": 1, "BlockWishMulti": 1, "BlockTimeStopChain": 1,
                    "LockReformInCombat": 1, "SyncArenaLocks": 1, "BlockBalthazarBargain": 1}),
                "emittedCampaigns": lr_c.table(),
            })
            chm_c["_state"]["profile"] = p_c
            gold_c = crt_c.EmitCampaign("SNAPSHOT", p_c, False)
            self.assertEqual(1, gold_c["tier"])
            cert_dir = root / "Certificates"
            html_before = (cert_dir / "r15-r14-SNAPSHOT.html").read_text(encoding="utf-8")
            json_before = (cert_dir / "r15-r14-SNAPSHOT.json").read_text(encoding="utf-8")
            orig_w15 = gg_c["_py_w15"]
            gg_c["_py_w15"] = lambda p, c: False if str(p).endswith("r15-r14-SNAPSHOT.json") else orig_w15(p, c)
            p_c["tier"] = 3
            p_c["rules"]["Enabled"] = 0
            failed_c, err_c = crt_c.EmitCampaign("SNAPSHOT", p_c, True)
            self.assertIsNone(failed_c)
            self.assertEqual("write_failed", err_c)
            self.assertEqual(html_before, (cert_dir / "r15-r14-SNAPSHOT.html").read_text(encoding="utf-8"))
            self.assertEqual(json_before, (cert_dir / "r15-r14-SNAPSHOT.json").read_text(encoding="utf-8"))
            gg_c["_py_w15"] = orig_w15
            # R15: Incomplete cert JSON + empty HTML fails milestone validation.
            (cert_dir / "r15-r15-BG1.json").write_text('{"runId":"r15-r15","campaign":"BG1"}', encoding="utf-8")
            (cert_dir / "r15-r15-BG1.html").write_text("", encoding="utf-8")
            p_15 = lr_c.table_from({
                "runId": "r15-r15", "tier": 3, "world": 2, "ironman": 0, "ddEligible": 0,
                "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0,
                "rules": lr_c.table_from({"Enabled": 0}), "emittedCampaigns": lr_c.table(),
            })
            chm_c["_state"]["profile"] = p_15
            repaired = crt_c.EmitCampaign("BG1", p_15, False)
            self.assertIsNotNone(repaired)
            self.assertIn("tierName", repaired)

            # R18: Startup .rot_txn.json reconciliation restores curOld -> cur when uncommitted.
            lr_18, irn_18, _, _, _ = _make_fs15(clk15, tick15)
            p_18 = lr_18.table_from({"runId": "r15-r18", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_18.SyncOnLoad(p_18)
            broot_18 = Path(irn_18.GetRunBackupRoot("r15-r18"))
            cur_old_18 = broot_18 / "interval-cur.op1.old"
            cur_old_18.mkdir(parents=True, exist_ok=True)
            (cur_old_18 / "BALDUR.GAM").write_bytes(_make_valid_gam(1, b"<CEBGTOK:r15-r18#1#1>"))
            (cur_old_18 / "BALDUR.SAV").write_bytes(_make_sav(b"orig-cur"))
            (broot_18 / ".rot_txn.json").write_text(json.dumps({
                "schema": 2, "runId": "r15-r18", "prevSeq": 0, "pendingSeq": 2,
                "pendingToken": "<CEBGTOK:r15-r18#2#2>", "origCurToken": "<CEBGTOK:r15-r18#1#1>",
                "curOld": "interval-cur.op1.old", "prevOld": "", "chDst": "", "chOld": "",
                "curStaging": "", "prevStaging": "", "chStaging": "",
            }), encoding="utf-8")
            irn_18.ResetSession()
            irn_18.SyncOnLoad(p_18)
            self.assertTrue((broot_18 / "interval-cur" / "BALDUR.SAV").is_file())
            self.assertEqual(_make_sav(b"orig-cur"), (broot_18 / "interval-cur" / "BALDUR.SAV").read_bytes())
            self.assertFalse((broot_18 / ".rot_txn.json").exists())

            # R21: Replaced menu functions are detected by AreAllMenuGuardsInstalled and re-wrapped on InstallMenuGuards.
            self.assertTrue(irn_q.AreAllMenuGuardsInstalled())
            lr_q.execute("Infinity_PushMenu = function(n) return 'replaced:' .. tostring(n) end")
            self.assertFalse(irn_q.AreAllMenuGuardsInstalled())
            irn_q.InstallMenuGuards()
            self.assertTrue(irn_q.AreAllMenuGuardsInstalled())

    def test_rereview16_all_p1_p2_invariants(self):
        Lua55 = LuaRuntime
        with tempfile.TemporaryDirectory(prefix="cbr-r16-") as raw:
            root = Path(raw)
            s1 = root / "save" / "000000001--Quick-Save"
            s1.mkdir(parents=True)
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(1))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"init16"))
            clk, tick = [2000], [100]

            def _make_fs16():
                lr = Lua55(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
                gg = lr.globals()
                gg["_py_clk16"] = lambda: clk[0]
                gg["_py_tick16"] = lambda: tick[0]
                gg["_py_ex16"] = lambda p: Path(str(p)).is_file()
                gg["_py_de16"] = lambda d: Path(str(d)).is_dir()
                gg["_py_ls16"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table()
                gg["_py_mk16"] = lambda d: (Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
                gg["_py_cp16"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
                gg["_py_mv16"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
                gg["_py_rm16"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
                gg["_py_rmf16"] = lambda p: (Path(str(p)).unlink(missing_ok=True), True)[-1]
                def _w16(p, c):
                    pp = Path(str(p)); pp.parent.mkdir(parents=True, exist_ok=True)
                    tmp = pp.with_name(pp.name + ".pytmp")
                    tmp.write_bytes(c.encode("utf-8") if isinstance(c, str) else bytes(c))
                    tmp.replace(pp)
                    return True
                gg["_py_w16"] = _w16
                for mod in ("CBRIRN", "CBRCRT", "CBRRUN", "CBRCHM"):
                    lr.execute((LUA_DIR / f"{mod}.lua").read_text(encoding="utf-8"))
                irn = gg["CBRIRN"]
                irn["_profileRootOverride"] = str(root)
                lr.execute("""
                CBRCAP = { isEet = true, hasBg2Content = true, hasToBBalthazar = true, hasSodBridge = true, hasBaeloth = true,
                           hasStaticStrictPotions330 = false, hasDragonsHook = true, hasEmotionHook = true,
                           hasStrictPotionsHook = true, hasBackTravelHook = true, hasBaelothHook = true,
                           hasXpCapsConfig = true, hasXpCapsPolicy = true }
                CBRARN = { SetConfig = function() end }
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
                EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_worldTime = { m_gameTime = 0 } } } }
                CBRCHM._getWorldTick = function() return _py_tick16() end
                CBRCHM._isSaveActive = function() return true end
                CBRCHM._isPlayer1Resolved = function() return true end
                CBRCHM._notify = function() end
                worldScreen = { OnQuickSaveButtonClick = function() return true end }
                optionsScreen = { SaveGame = function() end, LoadGame = function() end, QuitGame = function() _G._r16_quit_cnt = (_G._r16_quit_cnt or 0) + 1 end }
                saveScreen = { SaveGame = function() end }
                loadScreen = { LoadGame = function() end }
                storeScreen = { OnRentRoomButtonClick = function() end }
                startEngine = { OnContinueGame = function() end }
                Infinity_PushMenu = function() end
                CBRIRN._clockOverride = function() return _py_clk16() end
                CBRIRN._fileExistsOverride = function(p) return _py_ex16(p) end
                CBRIRN._dirExistsOverride = function(d) return _py_de16(d) end
                CBRIRN._listDirOverride = function(d) return _py_ls16(d) end
                CBRIRN._mkdirOverride = function(d) return _py_mk16(d) end
                CBRIRN._copyDirOverride = function(s, d) return _py_cp16(s, d) end
                CBRIRN._moveDirOverride = function(s, d) return _py_mv16(s, d) end
                CBRIRN._removeDirOverride = function(d) return _py_rm16(d) end
                CBRIRN._removeFileOverride = function(p) return _py_rmf16(p) end
                CBRIRN._writeOverride = function(p, c) return _py_w16(p, c) end
                CBRIRN.InstallMenuGuards()
                """)
                return lr, irn, gg["CBRCHM"], gg["CBRCRT"], gg["CBRRUN"], gg

            def _gold_rules(lr):
                return lr.table_from({
                    "Enabled": 1, "NoCombatQuickLoot": 1, "OncePerSpellLearnXP": 1,
                    "ChapterXpCaps": 1, "PhysicalResCap": 1, "StoreVigilance": 1, "EmotionNoStack": 1,
                    "LethalDragonMelee": 1, "BridgeSequencers": 1, "StrictPotions": 1, "BackTravelClosed": 1,
                    "BaelothSpellbook": 1, "BlockTraps": 1, "BlockWishMulti": 1, "BlockTimeStopChain": 1,
                    "LockReformInCombat": 1, "SyncArenaLocks": 1, "BlockBalthazarBargain": 1,
                })

            # P1-01: 2nd and 3rd checkpoints succeed when BALDUR.GAM carries both committed + staged tokens; foreign 3rd token fails.
            lr1, irn1, _, _, _, _ = _make_fs16()
            p1 = lr1.table_from({"runId": "r16-p01", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn1.SyncOnLoad(p1)
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(10)); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p01-1a"))
            self.assertTrue(irn1.RequestCheckpoint(p1, "interval", 1, "BG2600"))
            t1 = str(p1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(11, t1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p01-1b"))
            tick[0] += 10; irn1._pollPendingCheckpoint(p1, False)
            self.assertEqual(1, p1["activeSnapshotSeq"])
            # Checkpoint 2 carries committed t1 + staged t2.
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(20, t1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p01-2a"))
            self.assertTrue(irn1.RequestCheckpoint(p1, "interval", 1, "BG2600"))
            t2 = str(p1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(21, (t1 + t2).encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p01-2b"))
            tick[0] += 10; irn1._pollPendingCheckpoint(p1, False)
            self.assertEqual(2, p1["activeSnapshotSeq"])
            # Checkpoint 3 carries committed t2 + staged t3.
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(30, t2.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p01-3a"))
            self.assertTrue(irn1.RequestCheckpoint(p1, "interval", 1, "BG2600"))
            t3 = str(p1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(31, (t2 + t3).encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p01-3b"))
            tick[0] += 10; irn1._pollPendingCheckpoint(p1, False)
            self.assertEqual(3, p1["activeSnapshotSeq"])
            # Foreign token alongside staged t4 is rejected by _pollPendingCheckpoint.
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(40, t3.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p01-4a"))
            self.assertTrue(irn1.RequestCheckpoint(p1, "interval", 1, "BG2600"))
            t4 = str(p1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(41, (t3 + t4 + "<CEBGTOK:other#9#9>").encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p01-4b"))
            tick[0] += 10; irn1._pollPendingCheckpoint(p1, False)
            self.assertEqual(3, p1["activeSnapshotSeq"])
            self.assertIsNotNone(irn1["_state"]["pendingCheckpoint"])

            # P1-02: GAM validation reads journal count at 0x4C (not reputation at 0x54).
            good_gam = _make_valid_gam(1, b"x" * 400)
            self.assertEqual(100, struct.unpack_from("<I", good_gam, 0x54)[0])
            self.assertTrue(irn1._validateGamBytes(good_gam))
            bad_gam = bytearray(_make_valid_gam(1))
            struct.pack_into("<II", bad_gam, 0x4C, 1000, 0x400)
            struct.pack_into("<I", bad_gam, 0x54, 0)
            self.assertFalse(irn1._validateGamBytes(bytes(bad_gam)))

            # P1-03: .rot_txn.json with escaping/external path refuses to delete outside backup root.
            outside_dir = root / "OUTSIDE_PROFILE"
            outside_dir.mkdir(parents=True, exist_ok=True)
            (outside_dir / "keep.txt").write_text("precious", encoding="utf-8")
            lr3, irn3, _, _, _, _ = _make_fs16()
            p3 = lr3.table_from({"runId": "r16-p03", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn3.SyncOnLoad(p3)
            br3 = Path(irn3.GetRunBackupRoot("r16-p03"))
            br3.mkdir(parents=True, exist_ok=True)
            (br3 / ".rot_txn.json").write_text(json.dumps({
                "schema": 2, "runId": "r16-p03", "prevSeq": 0, "pendingSeq": 1,
                "pendingToken": "<CEBGTOK:r16-p03#1#1>", "curOld": str(outside_dir),
                "prevOld": "..\\..\\OUTSIDE_PROFILE", "chDst": "", "chOld": "",
                "curStaging": "", "prevStaging": "", "chStaging": "",
            }), encoding="utf-8")
            irn3.ResetSession(); irn3.SyncOnLoad(p3)
            self.assertTrue((outside_dir / "keep.txt").is_file())
            self.assertTrue((br3 / ".rot_txn.json").is_file())

            # P1-04: Interrupted uncommitted rotation restores cur=ckpt2 AND prev=ckpt1 (does not lose ckpt1).
            lr4, irn4, _, _, _, _ = _make_fs16()
            p4 = lr4.table_from({"runId": "r16-p04", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn4.SyncOnLoad(p4)
            br4 = Path(irn4.GetRunBackupRoot("r16-p04"))
            for dname, wt, tok_b, sv_b in (
                ("interval-cur", 3, b"<CEBGTOK:r16-p04#3#3>", b"ckpt3"),
                ("interval-prev", 2, b"<CEBGTOK:r16-p04#2#2>", b"ckpt2"),
                ("interval-cur.op4.old", 2, b"<CEBGTOK:r16-p04#2#2>", b"ckpt2"),
                ("interval-prev.op4.old", 1, b"<CEBGTOK:r16-p04#1#1>", b"ckpt1"),
            ):
                dd = br4 / dname; dd.mkdir(parents=True, exist_ok=True)
                (dd / "BALDUR.GAM").write_bytes(_make_valid_gam(wt, tok_b))
                (dd / "BALDUR.SAV").write_bytes(_make_sav(sv_b))
            (br4 / ".rot_txn.json").write_text(json.dumps({
                "schema": 2, "runId": "r16-p04", "prevSeq": 2, "pendingSeq": 3,
                "pendingToken": "<CEBGTOK:r16-p04#3#3>", "origCurToken": "<CEBGTOK:r16-p04#2#2>",
                "hadCur": True, "hadPrev": True, "origPrevToken": "<CEBGTOK:r16-p04#1#1>",
                "curOld": "interval-cur.op4.old", "prevOld": "interval-prev.op4.old",
                "chDst": "", "chOld": "", "curStaging": "", "prevStaging": "", "chStaging": "",
            }), encoding="utf-8")
            irn4.ResetSession(); irn4.SyncOnLoad(p4)
            self.assertEqual(_make_sav(b"ckpt2"), (br4 / "interval-cur" / "BALDUR.SAV").read_bytes())
            self.assertEqual(_make_sav(b"ckpt1"), (br4 / "interval-prev" / "BALDUR.SAV").read_bytes())
            self.assertFalse((br4 / ".rot_txn.json").exists())

            # P1-05 & P1-06: Emergency backup reload charges 1 reload & allows continuation; stale concurrent session gets fenced & blocked from Gold Unbroken.
            lr_a, irn_a, _, _, _, _ = _make_fs16()
            lr_b, irn_b, chm_b, crt_b, _, _ = _make_fs16()
            pa = lr_a.table_from({"runId": "r16-p05", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr_a)})
            pb = lr_b.table_from({"runId": "r16-p05", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr_b)})
            chm_b["_state"]["profile"] = pb
            irn_a.SyncOnLoad(pa); irn_b.SyncOnLoad(pb)
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(10)); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p05-1a"))
            self.assertTrue(irn_a.RequestCheckpoint(pa, "interval", 1, "BG2600"))
            ta1 = str(pa["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(11, ta1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p05-1b"))
            tick[0] += 10; irn_a._pollPendingCheckpoint(pa, False)
            # P1-06: Stale session B cannot emit Gold Unbroken!
            self.assertFalse(irn_b.IsJournalVerified(pb))
            c_b, err_b = crt_b.EmitCurrent()
            self.assertIsNone(c_b)
            self.assertEqual("journal_unavailable", err_b)
            # P1-05 (concurrent stale B): charges 1 reload once, fences session, unlocks IsIronmanLocked().
            self.assertFalse(irn_b.RequestCheckpoint(pb, "interval", 1, "BG2600"))
            self.assertTrue(irn_b["_state"]["staleSessionFenced"])
            self.assertFalse(irn_b.IsIronmanLocked())
            self.assertEqual(1, irn_b.LoadJournal("r16-p05")[0]["emergencyReloads"])
            self.assertFalse(irn_b.RequestCheckpoint(pb, "interval", 1, "BG2600"))
            self.assertEqual(1, irn_b.LoadJournal("r16-p05")[0]["emergencyReloads"])
            # P1-05 (legitimate emergency recovery load at seq 0 while journal is seq 1): charges +1 (total 2) and allows seq 2!
            p_rec = lr_b.table_from({"runId": "r16-p05", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr_b)})
            irn_b.ResetSession(); irn_b.SyncOnLoad(p_rec)
            self.assertEqual(2, irn_b.LoadJournal("r16-p05")[0]["emergencyReloads"])
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(20)); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p05-2a"))
            self.assertTrue(irn_b.RequestCheckpoint(p_rec, "interval", 1, "BG2600"))
            tr2 = str(p_rec["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(21, tr2.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p05-2b"))
            tick[0] += 10; irn_b._pollPendingCheckpoint(p_rec, False)
            self.assertEqual(2, p_rec["activeSnapshotSeq"])
            self.assertEqual(2, irn_b.LoadJournal("r16-p05")[0]["emergencyReloads"])

            # P2-03: Reinstalled quicksave guard with external forwarding wrapper does not recurse.
            lr_qs, irn_qs, chm_qs, _, _, gg_qs = _make_fs16()
            p_qs = lr_qs.table_from({"runId": "r16-p23", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            chm_qs["_state"]["profile"] = p_qs
            irn_qs.SyncOnLoad(p_qs)
            lr_qs.execute("local _prev = worldScreen.OnQuickSaveButtonClick; worldScreen.OnQuickSaveButtonClick = function(self, ...) return _prev(self, ...) end")
            irn_qs.InstallMenuGuards()
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(30)); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"qs-30"))
            gg_qs["worldScreen"].OnQuickSaveButtonClick(gg_qs["worldScreen"], False)
            self.assertEqual(1, irn_qs.LoadJournal("r16-p23")[0]["lastIssuedNonce"])

            # P2-04: Expired Quit prompt never fires 65s later when an interval checkpoint commits.
            lr_q, irn_q, chm_q, _, _, gg_q = _make_fs16()
            p_q = lr_q.table_from({"runId": "r16-p24", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            chm_q["_state"]["profile"] = p_q
            irn_q.SyncOnLoad(p_q)
            lr_q.execute("CBRCHM._isInCombat = function() return true end; _G._r16_quit_cnt = 0")
            gg_q["optionsScreen"].QuitGame(gg_q["optionsScreen"])
            self.assertEqual(0, gg_q["_r16_quit_cnt"] or 0)
            self.assertIsNotNone(irn_q["_state"]["unsavedQuitConfirm"])
            self.assertIsNone(irn_q["_state"]["pendingQuit"])
            clk[0] += 65; tick[0] += 100
            lr_q.execute("CBRCHM._isInCombat = function() return false end")
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(40)); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"q-40"))
            self.assertTrue(irn_q.RequestCheckpoint(p_q, "interval", 1, "BG2600"))
            tq1 = str(p_q["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(41, tq1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"q-41"))
            tick[0] += 10; irn_q._pollPendingCheckpoint(p_q, False)
            self.assertEqual(0, gg_q["_r16_quit_cnt"] or 0)

            # P2-05: SAV member filename validation rejects unterminated, all-NUL, slash, and colon.
            def _raw_sav(nm: bytes) -> bytes:
                body = zlib.compress(b"ok")
                return b"SAV V1.0" + struct.pack("<I", len(nm)) + nm + struct.pack("<II", 2, len(body)) + body
            for bad_nm in (b"BALDUR.ARE", b"\x00\x00\x00", b"A/B.ARE\x00", b"C:X.ARE\x00"):
                self.assertFalse(irn1._validateSavBytes(_raw_sav(bad_nm)), bad_nm)

            # P2-06: Same-session foreign combat lease expires after 20s even when world tick stays paused.
            lr_c1, irn_c1, _, _, _, _ = _make_fs16()
            lr_c2, irn_c2, chm_c2, _, _, _ = _make_fs16()
            pc1 = lr_c1.table_from({"runId": "r16-p26", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            pc2 = lr_c2.table_from({"runId": "r16-p26", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            chm_c2["_state"]["profile"] = pc2
            irn_c1.OnTick(pc1, True, False, 1, "BG2600")
            irn_c2.OnTick(pc2, False, False, 1, "BG2600")
            self.assertEqual(1, irn_c2.LoadJournal("r16-p26")[0]["dirtyCombat"])
            clk[0] += 20  # world tick intentionally unchanged (paused game)
            chm_c2.OnTick()
            irn_c2.OnTick(pc2, False, False, 1, "BG2600")
            self.assertEqual(0, irn_c2.LoadJournal("r16-p26")[0]["dirtyCombat"])
            self.assertEqual(1, irn_c2.LoadJournal("r16-p26")[0]["emergencyReloads"])

            # P2-07: Checkpoint timeout persists manualSaveFallbackUsed=1 to disk journal across reload.
            lr_t, irn_t, _, _, _, _ = _make_fs16()
            pt = lr_t.table_from({"runId": "r16-p27", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_t.SyncOnLoad(pt)
            self.assertTrue(irn_t.RequestCheckpoint(pt, "interval", 1, "BG2600"))
            clk[0] += 20; tick[0] += 20
            irn_t._pollPendingCheckpoint(pt, False)
            self.assertEqual(1, irn_t.LoadJournal("r16-p27")[0]["manualSaveFallbackUsed"])
            pt_reload = lr_t.table_from({"runId": "r16-p27", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_t.ResetSession(); irn_t.SyncOnLoad(pt_reload)
            self.assertFalse(irn_t.IsJournalVerified(pt_reload))

            # P2-08: Certificate pair validation rejects mismatched campaign/death counters between JSON and HTML.
            lr_m, _, chm_m, crt_m, _, _ = _make_fs16()
            p_m = lr_m.table_from({"runId": "r16-p28", "tier": 1, "world": 2, "ironman": 0, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "rules": _gold_rules(lr_m)})
            d_bg1 = crt_m.BuildCertificateData("BG1", p_m)
            d_soa = crt_m.BuildCertificateData("SOA", lr_m.table_from({"runId": "r16-p28", "tier": 1, "world": 2, "ironman": 0, "deaths": 7, "emergencyReloads": 0, "consoleInterventions": 0, "rules": _gold_rules(lr_m)}))
            d_soa["campaignLabel"] = "Shadows of Amn"
            html_soa = crt_m.RenderHtml(d_soa)
            cert_dir16 = root / "Certificates"; cert_dir16.mkdir(parents=True, exist_ok=True)
            (cert_dir16 / "r16-p28-BG1.json").write_text(lr_m.globals()["CBRIRN"].EncodeJson(d_bg1), encoding="utf-8")
            (cert_dir16 / "r16-p28-BG1.html").write_text(html_soa, encoding="utf-8")
            rebuilt_m = crt_m.EmitCampaign("BG1", p_m, False)
            self.assertEqual(0, rebuilt_m["deaths"])
            self.assertIn("Deaths: 0", (cert_dir16 / "r16-p28-BG1.html").read_text(encoding="utf-8"))

            # P2-09: hasXpCapsPolicy=false rejects Gold even when CBMBank_OnCapToggleChanged exists.
            lr_p9, _, chm_p9, _, _, _ = _make_fs16()
            lr_p9.execute("CBRCAP.hasXpCapsPolicy = false")
            self.assertFalse(chm_p9.IsRuleProviderAvailable("ChapterXpCaps"))

            # P2-10: Standalone BG:EE qualifies for Gold & Silver; toggling BackTravelClosed outside EET stays Gold; static 330 disqualifies Silver & reports ON.
            lr_10, _, chm_10, crt_10, _, _ = _make_fs16()
            lr_10.execute("CBRCAP = { isEet = false, hasBg2Content = false, hasToBBalthazar = false, hasSodBridge = false, hasBaeloth = true, hasStaticStrictPotions330 = false, hasXpCapsPolicy = true }; CBRCHM.OPTION_DEFAULTS = CBRCHM.OPTION_DEFAULTS")
            p_bgee = lr_10.table_from({"runId": "r16-bgee", "tier": 1, "world": 2, "ironman": 0, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "rules": _gold_rules(lr_10)})
            self.assertEqual(1, chm_10.ReconcileProfileTier(p_bgee))
            chm_10["_state"]["profile"] = p_bgee
            chm_10.SetOption("BackTravelClosed", 0)
            self.assertEqual(1, p_bgee["tier"])
            lr_330, _, chm_330, crt_330, _, _ = _make_fs16()
            lr_330.execute("CBRCAP.hasStaticStrictPotions330 = true; CBRCAP.hasStrictPotionsHook = false")
            p_s330 = lr_330.table_from({"runId": "r16-s330", "tier": 2, "world": 2, "ironman": 0, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "rules": _gold_rules(lr_330)})
            p_s330["rules"]["StrictPotions"] = 0
            self.assertEqual(3, chm_330.ReconcileProfileTier(p_s330))
            self.assertIn("StrictPotions", list(crt_330.BuildCertificateData("BG1", p_s330)["rulesOn"].values()))

            # P2-11 & P2-12: Manifest-only and flpr_r04=65536 return nil; non-official active CIR preset stays world=1 with seed.
            lr_11, _, chm_11, crt_11, run_11, gg_11 = _make_fs16()
            rev_c = "c" * 64
            lr_11.execute(f'FLPR = {{ Host = {{ core = {{ manifest = {{ revision = "{rev_c}" }} }} }} }}')
            self.assertIsNone(run_11.GetCommittedCirRevision())
            lr_11.execute('EEex_GameState_GetGlobalInt = function(k) if k == "flpr_r04" then return 65536 end if k == "flpr_state" then return 2 end if k == "flpr_seed" then return 123 end if k:match("^flpr_r") then return 0xcccc end return 0 end')
            self.assertIsNone(run_11.GetCommittedCirRevision())
            lr_11.execute(f'EEex_GameState_GetGlobalInt = function(k) if k == "flpr_state" then return 2 end if k == "flpr_seed" then return 123 end if k:match("^flpr_r") then return 0xcccc end return 0 end')
            lr_11.execute(f'CBRRUN._loadLuaOverride = function(p) if p:find("{rev_c}", 1, true) then return {{ revision = "{rev_c}", original_template_id = "custom-preset" }} end return nil end')
            self.assertEqual(rev_c, run_11.GetCommittedCirRevision())
            p_cust = lr_11.table_from({"v": 2, "runId": "r16-p12", "tier": 3, "world": 1, "requestedWorld": 1, "capturedRevision": rev_c, "ironman": 0, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "rules": _gold_rules(lr_11)})
            chm_11._verifyProfileCirNow(p_cust)
            self.assertEqual(3, p_cust["tier"])
            self.assertEqual(1, p_cust["world"])
            self.assertEqual("123", crt_11.BuildCertificateData("BG1", p_cust)["seed"])

    def test_rereview17_all_p1_p2_p3_invariants(self):
        Lua55 = LuaRuntime
        with tempfile.TemporaryDirectory(prefix="cbr-r17-") as raw:
            root = Path(raw)
            s1 = root / "save" / "000000001--Quick-Save"
            s1.mkdir(parents=True)
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(1))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"init17"))
            clk, tick = [3000], [100]

            def _make_fs17():
                lr = Lua55(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
                gg = lr.globals()
                gg["_py_clk17"] = lambda: clk[0]
                gg["_py_tick17"] = lambda: tick[0]
                gg["_py_ex17"] = lambda p: Path(str(p)).is_file()
                gg["_py_de17"] = lambda d: Path(str(d)).is_dir()
                gg["_py_ls17"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table()
                gg["_py_mk17"] = lambda d: (Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
                gg["_py_cp17"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
                gg["_py_mv17"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
                gg["_py_rm17"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
                gg["_py_rmf17"] = lambda p: (Path(str(p)).unlink(missing_ok=True), True)[-1]
                def _w17(p, c):
                    pp = Path(str(p)); pp.parent.mkdir(parents=True, exist_ok=True)
                    tmp = pp.with_name(pp.name + ".pytmp")
                    tmp.write_bytes(c.encode("utf-8") if isinstance(c, str) else bytes(c))
                    tmp.replace(pp)
                    return True
                gg["_py_w17"] = _w17
                def _rb17(p):
                    pp = Path(str(p))
                    return pp.read_bytes() if pp.is_file() else None
                gg["_py_rb17"] = _rb17
                for mod in ("CBRIRN", "CBRCRT", "CBRRUN", "CBRCHM"):
                    lr.execute((LUA_DIR / f"{mod}.lua").read_text(encoding="utf-8"))
                irn = gg["CBRIRN"]
                irn["_profileRootOverride"] = str(root)
                lr.execute("""
                CBRCAP = { isEet = true, isSod = false, hasBg2Content = true, hasToBBalthazar = true, hasSodBridge = true, hasBaeloth = true,
                           hasStaticStrictPotions330 = false, hasDragonsHook = true, hasEmotionHook = true,
                           hasStrictPotionsHook = true, hasBackTravelHook = true, hasBaelothHook = true,
                           hasXpCapsConfig = true, hasXpCapsPolicy = true }
                CBRARN = { SetConfig = function() end }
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
                EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_worldTime = { m_gameTime = 0 } } } }
                CBRCHM._getWorldTick = function() return _py_tick17() end
                CBRCHM._isSaveActive = function() return true end
                CBRCHM._isPlayer1Resolved = function() return true end
                CBRCHM._notify = function() end
                worldScreen = { OnQuickSaveButtonClick = function() return true end }
                optionsScreen = { SaveGame = function() end, LoadGame = function() end, QuitGame = function() end }
                saveScreen = { SaveGame = function() end }
                loadScreen = { LoadGame = function() end }
                storeScreen = { OnRentRoomButtonClick = function() end }
                startEngine = { OnContinueGame = function() end }
                Infinity_PushMenu = function() end
                CBRIRN._clockOverride = function() return _py_clk17() end
                CBRIRN._fileExistsOverride = function(p) return _py_ex17(p) end
                CBRIRN._dirExistsOverride = function(d) return _py_de17(d) end
                CBRIRN._listDirOverride = function(d) return _py_ls17(d) end
                CBRIRN._mkdirOverride = function(d) return _py_mk17(d) end
                CBRIRN._copyDirOverride = function(s, d) return _py_cp17(s, d) end
                CBRIRN._moveDirOverride = function(s, d) return _py_mv17(s, d) end
                CBRIRN._removeDirOverride = function(d) return _py_rm17(d) end
                CBRIRN._removeFileOverride = function(p) return _py_rmf17(p) end
                CBRIRN._writeOverride = function(p, c) return _py_w17(p, c) end
                CBRIRN._readOverride = function(p) return _py_rb17(p) end
                CBRIRN.InstallMenuGuards()
                """)
                return lr, irn, gg["CBRCHM"], gg["CBRCRT"], gg["CBRRUN"], gg

            def _gold_rules(lr):
                return lr.table_from({
                    "Enabled": 1, "NoCombatQuickLoot": 1, "OncePerSpellLearnXP": 1,
                    "ChapterXpCaps": 1, "PhysicalResCap": 1, "StoreVigilance": 1, "EmotionNoStack": 1,
                    "LethalDragonMelee": 1, "BridgeSequencers": 1, "StrictPotions": 1, "BackTravelClosed": 1,
                    "BaelothSpellbook": 1, "BlockTraps": 1, "BlockWishMulti": 1, "BlockTimeStopChain": 1,
                    "LockReformInCombat": 1, "SyncArenaLocks": 1, "BlockBalthazarBargain": 1,
                })

            # P1-1: Stale session cannot clear staleSessionFenced via counter-write retry.
            lr_a, irn_a, _, _, _, _ = _make_fs17()
            lr_b, irn_b, _, _, _, gg_b = _make_fs17()
            pa = lr_a.table_from({"runId": "r17-p11", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr_a)})
            pb = lr_b.table_from({"runId": "r17-p11", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr_b)})
            irn_a.SyncOnLoad(pa); irn_b.SyncOnLoad(pb)
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(10)); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"s17-1a"))
            self.assertTrue(irn_a.RequestCheckpoint(pa, "interval", 1, "BG2600"))
            ta1 = str(pa["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(11, ta1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"s17-1b"))
            tick[0] += 10; irn_a._pollPendingCheckpoint(pa, False)
            self.assertEqual(1, pa["activeSnapshotSeq"])
            orig_wb = gg_b["_py_w17"]
            gg_b["_py_w17"] = lambda p, c: False if Path(str(p)).name == "r17-p11.json" else orig_wb(p, c)
            self.assertFalse(irn_b.RequestCheckpoint(pb, "interval", 1, "BG2600"))
            self.assertTrue(irn_b["_state"]["staleSessionFenced"])
            gg_b["_py_w17"] = orig_wb
            irn_b.SyncOnLoad(pb)
            self.assertTrue(irn_b["_state"]["staleSessionFenced"])
            self.assertFalse(irn_b.RequestCheckpoint(pb, "interval", 1, "BG2600"))
            self.assertEqual(1, irn_a.LoadJournal("r17-p11")[0]["activeSnapshotSeq"])

            # P1-2: Transient read failure on interval-prev/BALDUR.GAM preserves .old and .rot_txn.json.
            lr2, irn2, _, _, _, gg2 = _make_fs17()
            p2 = lr2.table_from({"runId": "r17-p12", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn2.SyncOnLoad(p2)
            br2 = Path(irn2.GetRunBackupRoot("r17-p12"))
            for dname, wt, tok_b, sv_b in (
                ("interval-cur", 2, b"<CEBGTOK:r17-p12#2#2>", b"c2"),
                ("interval-prev", 2, b"<CEBGTOK:r17-p12#2#2>", b"c2"),
                ("interval-prev.op2.old", 1, b"<CEBGTOK:r17-p12#1#1>", b"c1"),
            ):
                dd = br2 / dname; dd.mkdir(parents=True, exist_ok=True)
                (dd / "BALDUR.GAM").write_bytes(_make_valid_gam(wt, tok_b))
                (dd / "BALDUR.SAV").write_bytes(_make_sav(sv_b))
            (br2 / ".rot_txn.json").write_text(json.dumps({
                "schema": 2, "runId": "r17-p12", "prevSeq": 2, "pendingSeq": 3,
                "pendingToken": "<CEBGTOK:r17-p12#3#3>", "origCurToken": "<CEBGTOK:r17-p12#2#2>",
                "hadCur": True, "hadPrev": True, "origPrevToken": "<CEBGTOK:r17-p12#1#1>",
                "curOld": "", "prevOld": "interval-prev.op2.old",
                "chDst": "", "chOld": "", "curStaging": "", "prevStaging": "", "chStaging": "",
            }), encoding="utf-8")
            orig_r2 = gg2["_py_rb17"]
            gg2["_py_rb17"] = lambda p: None if ("interval-prev\\" in str(p) or "interval-prev/" in str(p)) and str(p).lower().endswith("baldur.gam") else orig_r2(p)
            irn2.ResetSession(); irn2.SyncOnLoad(p2)
            self.assertTrue((br2 / "interval-prev.op2.old").is_dir())
            self.assertTrue((br2 / ".rot_txn.json").is_file())
            gg2["_py_rb17"] = orig_r2

            # P1-3: Unfinished recovery blocks subsequent RequestCheckpoint instead of deleting .rot_txn.json.
            lr3, irn3, _, _, _, gg3 = _make_fs17()
            p3 = lr3.table_from({"runId": "r17-p13", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn3.SyncOnLoad(p3)
            br3 = Path(irn3.GetRunBackupRoot("r17-p13"))
            for dname, wt, tok_b, sv_b in (
                ("interval-cur", 3, b"<CEBGTOK:r17-p13#3#3>", b"c3"),
                ("interval-prev", 2, b"<CEBGTOK:r17-p13#2#2>", b"c2"),
                ("interval-prev.op3.old", 1, b"<CEBGTOK:r17-p13#1#1>", b"c1"),
            ):
                dd = br3 / dname; dd.mkdir(parents=True, exist_ok=True)
                (dd / "BALDUR.GAM").write_bytes(_make_valid_gam(wt, tok_b))
                (dd / "BALDUR.SAV").write_bytes(_make_sav(sv_b))
            (br3 / ".rot_txn.json").write_text(json.dumps({
                "schema": 2, "runId": "r17-p13", "prevSeq": 2, "pendingSeq": 3,
                "pendingToken": "<CEBGTOK:r17-p13#3#3>", "origCurToken": "<CEBGTOK:r17-p13#2#2>",
                "hadCur": True, "hadPrev": True, "origPrevToken": "<CEBGTOK:r17-p13#1#1>",
                "curOld": "", "prevOld": "interval-prev.op3.old",
                "chDst": "", "chOld": "", "curStaging": "", "prevStaging": "", "chStaging": "",
            }), encoding="utf-8")
            orig_rm3 = gg3["_py_rm17"]
            gg3["_py_rm17"] = lambda d: False if Path(str(d)).name == "interval-prev" else orig_rm3(d)
            irn3.ResetSession(); irn3.SyncOnLoad(p3)
            self.assertTrue((br3 / ".rot_txn.json").is_file())
            self.assertFalse(irn3.RequestCheckpoint(p3, "interval", 1, "BG2600"))
            self.assertTrue((br3 / ".rot_txn.json").is_file())
            self.assertTrue((br3 / "interval-prev.op3.old").is_dir())
            gg3["_py_rm17"] = orig_rm3

            # P1-4: Malformed curStaging="chapter-01" must never delete valid chapter-01 directory.
            lr4, irn4, _, _, _, _ = _make_fs17()
            p4 = lr4.table_from({"runId": "r17-p14", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn4.SyncOnLoad(p4)
            br4 = Path(irn4.GetRunBackupRoot("r17-p14"))
            ch4 = br4 / "chapter-01"; ch4.mkdir(parents=True, exist_ok=True)
            (ch4 / "BALDUR.GAM").write_bytes(_make_valid_gam(1)); (ch4 / "BALDUR.SAV").write_bytes(_make_sav(b"precious-ch1"))
            (br4 / ".rot_txn.json").write_text(json.dumps({
                "schema": 2, "runId": "r17-p14", "prevSeq": 0, "pendingSeq": 1,
                "pendingToken": "<CEBGTOK:r17-p14#1#1>", "curOld": "", "prevOld": "",
                "chDst": "", "chOld": "", "curStaging": "chapter-01", "prevStaging": "", "chStaging": "",
            }), encoding="utf-8")
            irn4.ResetSession(); irn4.SyncOnLoad(p4)
            self.assertEqual(_make_sav(b"precious-ch1"), (ch4 / "BALDUR.SAV").read_bytes())
            self.assertTrue((br4 / ".rot_txn.json").is_file())

            # P2-1: Paused checkpoint expires on wall clock even when world tick stays constant.
            lr21, irn21, _, _, _, _ = _make_fs17()
            p21 = lr21.table_from({"runId": "r17-p21", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn21.SyncOnLoad(p21)
            self.assertTrue(irn21.RequestCheckpoint(p21, "interval", 1, "BG2600"))
            irn21._pollPendingCheckpoint(p21, False)
            clk[0] += 30  # world tick intentionally frozen
            irn21._pollPendingCheckpoint(p21, False)
            self.assertEqual(1, irn21.LoadJournal("r17-p21")[0]["manualSaveFallbackUsed"])

            # P2-2: Already-loaded watcher sees live foreign lease, denies write on expiry, retries cleanly,
            # charges exactly 1 reload and clears dirtyCombat with no double-charge on subsequent reload.
            lr22a, irn22a, _, _, _, _ = _make_fs17()
            lr22b, irn22b, _, _, _, gg22b = _make_fs17()
            p22a = lr22a.table_from({"runId": "r17-p22", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            p22b = lr22b.table_from({"runId": "r17-p22", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn22b.SyncOnLoad(p22b)
            irn22a.OnTick(p22a, True, False, 1, "BG2600")
            # Session B observes the active foreign combat lease before expiry.
            irn22b.ResetSession(); irn22b.SyncOnLoad(p22b)
            clk[0] += 25
            orig_w22 = gg22b["_py_w17"]
            gg22b["_py_w17"] = lambda p, c: False if Path(str(p)).name == "r17-p22.json" else orig_w22(p, c)
            irn22b.OnTick(p22b, False, False, 1, "BG2600")
            self.assertEqual(1, irn22b.LoadJournal("r17-p22")[0]["dirtyCombat"])
            self.assertEqual(0, irn22b.LoadJournal("r17-p22")[0]["emergencyReloads"])
            gg22b["_py_w17"] = orig_w22
            clk[0] += 6
            irn22b.OnTick(p22b, False, False, 1, "BG2600")
            j22 = irn22b.LoadJournal("r17-p22")[0]
            self.assertEqual(0, j22["dirtyCombat"])
            self.assertEqual(1, j22["emergencyReloads"])
            p22c = lr22b.table_from({"runId": "r17-p22", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn22b.ResetSession(); irn22b.SyncOnLoad(p22c)
            self.assertEqual(1, irn22b.LoadJournal("r17-p22")[0]["emergencyReloads"])

            # P2-3: Quicksave forwarding to saveScreen:SaveGame allocates only 1 nonce (no recursion).
            lr23, irn23, chm23, _, _, gg23 = _make_fs17()
            p23 = lr23.table_from({"runId": "r17-p23", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            chm23["_state"]["profile"] = p23
            irn23.SyncOnLoad(p23)
            lr23.execute("worldScreen.OnQuickSaveButtonClick = function(self) return saveScreen:SaveGame(1) end")
            irn23.InstallMenuGuards()
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(50)); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"qs50"))
            gg23["worldScreen"].OnQuickSaveButtonClick(gg23["worldScreen"])
            self.assertEqual(1, irn23.LoadJournal("r17-p23")[0]["lastIssuedNonce"])

            # P2-4: Certificate recovery reconciles interrupted HTML replacement over an existing pair.
            lr24, irn24, chm24, crt24, _, gg24 = _make_fs17()
            p24 = lr24.table_from({"runId": "r17-p24", "tier": 1, "world": 2, "ironman": 0, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "rules": _gold_rules(lr24), "emittedCampaigns": lr24.table()})
            chm24["_state"]["profile"] = p24
            self.assertIsNotNone(crt24.EmitCampaign("SNAPSHOT", p24, False))
            cert_dir24 = root / "Certificates"
            old_html = (cert_dir24 / "r17-p24-SNAPSHOT.html").read_text(encoding="utf-8")
            old_json = (cert_dir24 / "r17-p24-SNAPSHOT.json").read_text(encoding="utf-8")
            (cert_dir24 / "r17-p24-SNAPSHOT.html.old").write_text(old_html, encoding="utf-8")
            (cert_dir24 / "r17-p24-SNAPSHOT.html").write_text("CORRUPT-PARTIAL", encoding="utf-8")
            (cert_dir24 / "r17-p24-SNAPSHOT.cert_txn.json").write_text(json.dumps({
                "runId": "r17-p24", "campaign": "SNAPSHOT",
                "hadPrevHtml": True, "prevHtml": old_html,
                "hadPrevJson": True, "prevJson": old_json,
                "nextHtml": "NEW-HTML", "nextJson": "NEW-JSON",
            }), encoding="utf-8")
            # Force new JSON write to fail first so rollback MUST restore the original HTML/JSON pair (P3-4).
            orig_w24 = gg24["_py_w17"]
            gg24["_py_w17"] = lambda p, c: False if str(p).endswith("r17-p24-SNAPSHOT.json") else orig_w24(p, c)
            p24["deaths"] = 1
            res24_fail, err24_fail = crt24.EmitCampaign("SNAPSHOT", p24, True)
            self.assertIsNone(res24_fail)
            self.assertEqual("write_failed", err24_fail)
            self.assertEqual(old_html, (cert_dir24 / "r17-p24-SNAPSHOT.html").read_text(encoding="utf-8"))
            self.assertEqual(old_json, (cert_dir24 / "r17-p24-SNAPSHOT.json").read_text(encoding="utf-8"))
            self.assertFalse((cert_dir24 / "r17-p24-SNAPSHOT.cert_txn.json").exists())
            gg24["_py_w17"] = orig_w24
            rebuilt24 = crt24.EmitCampaign("SNAPSHOT", p24, True)
            self.assertIsNotNone(rebuilt24)
            self.assertIn("Deaths: 1", (cert_dir24 / "r17-p24-SNAPSHOT.html").read_text(encoding="utf-8"))
            self.assertFalse((cert_dir24 / "r17-p24-SNAPSHOT.cert_txn.json").exists())

            # P2-6 & P2-7: Standalone SoD rejects Gold when bridge unattached; standalone BG:EE legacy stays Gold & missing-marshal recovery syncs consistently.
            lr26, _, chm26, _, _, _ = _make_fs17()
            lr26.execute("CBRCAP = { isEet = false, isSod = true, hasBg2Content = false, hasToBBalthazar = false, hasSodBridge = false, hasBaeloth = true, hasStaticStrictPotions330 = false, hasXpCapsPolicy = true }")
            p26 = lr26.table_from({"runId": "r17-p26", "tier": 1, "world": 2, "ironman": 0, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "rules": _gold_rules(lr26)})
            self.assertEqual(3, chm26.ReconcileProfileTier(p26))
            lr27, _, chm27, _, _, _ = _make_fs17()
            lr27.execute("""
            EEex_Sprite_GetInPortrait = function(i) return i == 0 and { m_id = 1 } or nil end
            CBRCHM._getStrictPlayer1 = function() return { m_id = 1 } end
            CBRCAP = { isEet = false, isSod = false, hasBg2Content = false, hasToBBalthazar = false, hasSodBridge = false, hasBaeloth = true, hasStaticStrictPotions330 = false, hasXpCapsPolicy = true }
            _g27 = { CEBG_RUN_PROFILE_V = 0, CEBG_CHALLENGE_TAINTED = 0, CEBG_CHALLENGE_ACTIVE = 1, CBR_CHM_BACKTRAVEL_OPEN = 0 }
            EEex_GameState_GetGlobalInt = function(k) return _g27[k] or 0 end
            EEex_GameState_SetGlobalInt = function(k, v) _g27[k] = v end
            Infinity_GetINIValue = function(s, k, d) if k == "BackTravelClosed" then return 0 end if k == "Enabled" then return 1 end return 1 end
            """)
            chm27._syncSaveGlobals(True)
            self.assertEqual(1, chm27["_state"]["profile"]["tier"])
            # Missing-marshal recovery syncs rule globals from recovered profile on first pass.
            lr27m, _, chm27m, _, _, gg27m = _make_fs17()
            lr27m.execute("""
            EEex_Sprite_GetInPortrait = function(i) return i == 0 and { m_id = 1 } or nil end
            CBRCHM._getStrictPlayer1 = function() return { m_id = 1 } end
            CBRCAP = { isEet = true, isSod = false, hasBg2Content = true, hasToBBalthazar = true, hasSodBridge = true, hasBaeloth = true, hasStaticStrictPotions330 = false, hasXpCapsPolicy = true }
            _g27m = { CEBG_RUN_PROFILE_V = 1, CEBG_CHALLENGE_ACTIVE = 0, CBR_CHM_NO_BALTH_ALLY = 1, CBR_CHM_CAPS_PAUSED = 1, CBR_CHM_BRIDGE_SEQ_OFF = 1, CBR_CHM_BACKTRAVEL_OPEN = 1 }
            EEex_GameState_GetGlobalInt = function(k) return _g27m[k] or 0 end
            EEex_GameState_SetGlobalInt = function(k, v) _g27m[k] = v end
            Infinity_GetINIValue = function(s, k, d) return 1 end
            """)
            chm27m._syncSaveGlobals(True)
            self.assertEqual(0, gg27m["_g27m"]["CEBG_CHALLENGE_ACTIVE"])
            self.assertEqual(0, gg27m["_g27m"]["CBR_CHM_NO_BALTH_ALLY"])
            self.assertEqual(1, gg27m["_g27m"]["CBR_CHM_CAPS_PAUSED"])

            # P3-1: SAV member validator rejects ., .., trailing dot/space, wildcards, and Windows reserved names.
            def _raw_sav17(nm: bytes) -> bytes:
                body = zlib.compress(b"ok")
                return b"SAV V1.0" + struct.pack("<I", len(nm)) + nm + struct.pack("<II", 2, len(body)) + body
            for bad_nm in (b".\x00", b"..\x00", b"a.\x00", b"a \x00", b"*\x00", b"a?.are\x00", b"CON\x00", b"NUL.are\x00"):
                self.assertFalse(irn_a._validateSavBytes(_raw_sav17(bad_nm)), bad_nm)

            # P3-2: Interrupted ckpt 2 with hadPrev=false cleans duplicate interval-prev even when prevOld is populated.
            lr32, irn32, _, _, _, _ = _make_fs17()
            p32 = lr32.table_from({"runId": "r17-p32", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn32.SyncOnLoad(p32)
            br32 = Path(irn32.GetRunBackupRoot("r17-p32"))
            for dname, wt, tok_b, sv_b in (
                ("interval-cur", 2, b"<CEBGTOK:r17-p32#2#2>", b"c2"),
                ("interval-prev", 1, b"<CEBGTOK:r17-p32#1#1>", b"c1"),
                ("interval-cur.op2.old", 1, b"<CEBGTOK:r17-p32#1#1>", b"c1"),
            ):
                dd = br32 / dname; dd.mkdir(parents=True, exist_ok=True)
                (dd / "BALDUR.GAM").write_bytes(_make_valid_gam(wt, tok_b))
                (dd / "BALDUR.SAV").write_bytes(_make_sav(sv_b))
            (br32 / ".rot_txn.json").write_text(json.dumps({
                "schema": 2, "runId": "r17-p32", "prevSeq": 1, "pendingSeq": 2,
                "pendingToken": "<CEBGTOK:r17-p32#2#2>", "origCurToken": "<CEBGTOK:r17-p32#1#1>",
                "hadCur": True, "hadPrev": False, "origPrevToken": "",
                "curOld": "interval-cur.op2.old", "prevOld": "interval-prev.op2.old",
                "chDst": "", "chOld": "", "curStaging": "", "prevStaging": "", "chStaging": "",
            }), encoding="utf-8")
            irn32.ResetSession(); irn32.SyncOnLoad(p32)
            self.assertFalse((br32 / "interval-prev").exists())
            self.assertFalse((br32 / ".rot_txn.json").exists())

            # P3-3: Cards report applicable rule count and static 330 note.
            lr33, _, _, _, run33, _ = _make_fs17()
            lr33.execute("CBRCAP = { isEet = false, isSod = false, hasBg2Content = false, hasToBBalthazar = false, hasSodBridge = false, hasBaeloth = true, hasStaticStrictPotions330 = true, hasStrictPotionsHook = false, hasXpCapsPolicy = true }")
            self.assertNotIn("17", str(run33.GetGoldDescText()))
            self.assertIn("330", str(run33.GetSilverDescText()))

    def test_rereview18_all_p1_p2_p3_invariants(self):
        Lua55 = LuaRuntime
        with tempfile.TemporaryDirectory(prefix="cbr-r18-") as raw:
            root = Path(raw)
            s1 = root / "save" / "000000001--Quick-Save"
            s1.mkdir(parents=True)
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(1))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"init18"))
            clk, tick = [4000], [200]

            def _make_fs18():
                lr = Lua55(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
                gg = lr.globals()
                gg["_py_clk18"] = lambda: clk[0]
                gg["_py_tick18"] = lambda: tick[0]
                gg["_py_ex18"] = lambda p: Path(str(p)).is_file()
                gg["_py_de18"] = lambda d: Path(str(d)).is_dir()
                gg["_py_ls18"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table()
                gg["_py_mk18"] = lambda d: (Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
                gg["_py_cp18"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
                gg["_py_mv18"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
                gg["_py_rm18"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
                gg["_py_rmf18"] = lambda p: (Path(str(p)).unlink(missing_ok=True), True)[-1]
                def _w18(p, c):
                    pp = Path(str(p)); pp.parent.mkdir(parents=True, exist_ok=True)
                    tmp = pp.with_name(pp.name + ".pytmp")
                    tmp.write_bytes(c.encode("utf-8") if isinstance(c, str) else bytes(c))
                    tmp.replace(pp)
                    return True
                gg["_py_w18"] = _w18
                gg["_py_rb18"] = lambda p: Path(str(p)).read_bytes() if Path(str(p)).is_file() else None
                for mod in ("CBRIRN", "CBRCRT", "CBRRUN", "CBRCHM"):
                    lr.execute((LUA_DIR / f"{mod}.lua").read_text(encoding="utf-8"))
                irn = gg["CBRIRN"]
                irn["_profileRootOverride"] = str(root)
                lr.execute("""
                CBRCAP = { isEet = true, isSod = false, hasBg2Content = true, hasToBBalthazar = true, hasSodBridge = true, hasBaeloth = true,
                           hasStaticStrictPotions330 = false, hasDragonsHook = true, hasEmotionHook = true,
                           hasStrictPotionsHook = true, hasBackTravelHook = true, hasBaelothHook = true,
                           hasXpCapsConfig = true, hasXpCapsPolicy = true }
                CBRARN = { SetConfig = function() end }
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
                EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_worldTime = { m_gameTime = 0 } } } }
                CBRCHM._getWorldTick = function() return _py_tick18() end
                CBRCHM._isSaveActive = function() return true end
                CBRCHM._isPlayer1Resolved = function() return true end
                CBRCHM._notify = function() end
                worldScreen = { OnQuickSaveButtonClick = function() return true end }
                optionsScreen = { SaveGame = function() end, LoadGame = function() end, QuitGame = function() end }
                saveScreen = { SaveGame = function() end }
                loadScreen = { LoadGame = function() end }
                storeScreen = { OnRentRoomButtonClick = function() end }
                startEngine = { OnContinueGame = function() end }
                Infinity_PushMenu = function() end
                CBRIRN._clockOverride = function() return _py_clk18() end
                CBRIRN._fileExistsOverride = function(p) return _py_ex18(p) end
                CBRIRN._dirExistsOverride = function(d) return _py_de18(d) end
                CBRIRN._listDirOverride = function(d) return _py_ls18(d) end
                CBRIRN._mkdirOverride = function(d) return _py_mk18(d) end
                CBRIRN._copyDirOverride = function(s, d) return _py_cp18(s, d) end
                CBRIRN._moveDirOverride = function(s, d) return _py_mv18(s, d) end
                CBRIRN._removeDirOverride = function(d) return _py_rm18(d) end
                CBRIRN._removeFileOverride = function(p) return _py_rmf18(p) end
                CBRIRN._writeOverride = function(p, c) return _py_w18(p, c) end
                CBRIRN._readOverride = function(p) return _py_rb18(p) end
                """)
                return lr, irn, gg["CBRCHM"], gg["CBRCRT"], gg["CBRRUN"], gg

            def _gold_rules(lr):
                return lr.table_from({
                    "Enabled": 1, "NoCombatQuickLoot": 1, "OncePerSpellLearnXP": 1,
                    "ChapterXpCaps": 1, "PhysicalResCap": 1, "StoreVigilance": 1, "EmotionNoStack": 1,
                    "LethalDragonMelee": 1, "BridgeSequencers": 1, "StrictPotions": 1, "BackTravelClosed": 1,
                    "BaelothSpellbook": 1, "BlockTraps": 1, "BlockWishMulti": 1, "BlockTimeStopChain": 1,
                    "LockReformInCombat": 1, "SyncArenaLocks": 1, "BlockBalthazarBargain": 1,
                })

            # P1-1: Transient read failure on interval-cur/BALDUR.GAM after _dirExists succeeds aborts ckpt 2 and preserves ckpt 1.
            lr1, irn1, _, _, _, gg1 = _make_fs18()
            p1 = lr1.table_from({"runId": "r18-p11", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn1.SyncOnLoad(p1)
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(10)); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"r18-c1"))
            self.assertTrue(irn1.RequestCheckpoint(p1, "interval", 1, "BG2600"))
            t1 = str(p1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(11, t1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"r18-c1b"))
            tick[0] += 10; irn1._pollPendingCheckpoint(p1, False)
            self.assertEqual(1, p1["activeSnapshotSeq"])
            br1 = Path(irn1.GetRunBackupRoot("r18-p11"))
            orig_r1 = gg1["_py_rb18"]
            cur_reads = [0]
            def _rb_deny_2nd(p):
                ps = str(p)
                if ("interval-cur\\" in ps or "interval-cur/" in ps) and ps.lower().endswith("baldur.gam"):
                    cur_reads[0] += 1
                    if cur_reads[0] >= 2:
                        return None
                return orig_r1(p)
            gg1["_py_rb18"] = _rb_deny_2nd
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(20, t1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"r18-c2"))
            self.assertTrue(irn1.RequestCheckpoint(p1, "interval", 1, "BG2600"))
            t2 = str(p1["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(21, (t1 + t2).encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"r18-c2b"))
            tick[0] += 10; irn1._pollPendingCheckpoint(p1, False)
            self.assertEqual(1, p1["activeSnapshotSeq"])
            self.assertTrue((br1 / "interval-cur" / "BALDUR.SAV").is_file())
            gg1["_py_rb18"] = orig_r1
            self.assertEqual(_make_sav(b"r18-c1b"), (br1 / "interval-cur" / "BALDUR.SAV").read_bytes())

            # P1-2: Unreadable curOld / failed removal preserves .old and .rot_txn.json.
            lr2, irn2, _, _, _, gg2 = _make_fs18()
            p2 = lr2.table_from({"runId": "r18-p12", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn2.SyncOnLoad(p2)
            br2 = Path(irn2.GetRunBackupRoot("r18-p12"))
            for dn, wt, tb, sv in (("interval-cur", 2, b"<CEBGTOK:r18-p12#2#2>", b"c2"), ("interval-cur.op2.old", 1, b"<CEBGTOK:r18-p12#1#1>", b"c1")):
                dd = br2 / dn; dd.mkdir(parents=True, exist_ok=True)
                (dd / "BALDUR.GAM").write_bytes(_make_valid_gam(wt, tb)); (dd / "BALDUR.SAV").write_bytes(_make_sav(sv))
            (br2 / ".rot_txn.json").write_text(json.dumps({
                "schema": 2, "runId": "r18-p12", "prevSeq": 1, "pendingSeq": 2,
                "pendingToken": "<CEBGTOK:r18-p12#2#2>", "origCurToken": "<CEBGTOK:r18-p12#1#1>",
                "hadCur": True, "hadPrev": False, "curOld": "interval-cur.op2.old", "prevOld": "",
                "chDst": "", "chOld": "", "curStaging": "", "prevStaging": "", "chStaging": "",
            }), encoding="utf-8")
            orig_r2 = gg2["_py_rb18"]
            gg2["_py_rb18"] = lambda p: None if "interval-cur.op2.old" in str(p) and str(p).lower().endswith("baldur.gam") else orig_r2(p)
            irn2.ResetSession(); irn2.SyncOnLoad(p2)
            self.assertTrue((br2 / "interval-cur.op2.old").is_dir())
            self.assertTrue((br2 / ".rot_txn.json").is_file())
            gg2["_py_rb18"] = orig_r2

            # P1-3: Concurrent commit during VerifyStorageWritable leaves stale session B authorized only at seq 1.
            lr3a, irn3a, _, _, _, _ = _make_fs18()
            lr3b, irn3b, _, _, _, gg3b = _make_fs18()
            pa3 = lr3a.table_from({"runId": "r18-p13", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn3a.SyncOnLoad(pa3)
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(30)); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p13-1"))
            self.assertTrue(irn3a.RequestCheckpoint(pa3, "interval", 1, "BG2600"))
            ta1 = str(pa3["stagedCheckpointToken"])
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(31, ta1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p13-1b"))
            tick[0] += 10; irn3a._pollPendingCheckpoint(pa3, False)
            self.assertEqual(1, pa3["activeSnapshotSeq"])
            pb3 = lr3b.table_from({"runId": "r18-p13", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1, "committedCheckpointToken": ta1})
            orig_verify = irn3b["VerifyStorageWritable"]
            committed_race = [False]
            def _race_verify(prof):
                if not committed_race[0]:
                    committed_race[0] = True
                    (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(40, ta1.encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p13-2"))
                    assert irn3a.RequestCheckpoint(pa3, "interval", 1, "BG2600")
                    ta2 = str(pa3["stagedCheckpointToken"])
                    (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(41, (ta1 + ta2).encode("ascii"))); (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"p13-2b"))
                    tick[0] += 10; irn3a._pollPendingCheckpoint(pa3, False)
                    assert pa3["activeSnapshotSeq"] == 2
                return orig_verify(prof)
            irn3b["VerifyStorageWritable"] = _race_verify
            irn3b.SyncOnLoad(pb3)
            self.assertEqual(1, irn3b["_state"]["authorizedJournalSeq"])
            self.assertFalse(irn3b.RequestCheckpoint(pb3, "interval", 1, "BG2600"))
            self.assertTrue(irn3b["_state"]["staleSessionFenced"])
            self.assertEqual(2, irn3a.LoadJournal("r18-p13")[0]["activeSnapshotSeq"])

            # P2: Initial penalty retry persists 1 charge AND authorizes journal seq 2 (no double-charge on next ckpt).
            lr_pr, irn_pr, _, _, _, gg_pr = _make_fs18()
            p_pr = lr_pr.table_from({"runId": "r18-p13", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 1, "committedCheckpointToken": ta1})
            orig_wpr = gg_pr["_py_w18"]
            gg_pr["_py_w18"] = lambda p, c: False if Path(str(p)).name == "r18-p13.json" else orig_wpr(p, c)
            self.assertIsNone(irn_pr.SyncOnLoad(p_pr))
            gg_pr["_py_w18"] = orig_wpr
            clk[0] += 35
            self.assertIsNotNone(irn_pr.SyncOnLoad(p_pr))
            self.assertEqual(2, irn_pr["_state"]["authorizedJournalSeq"])
            reloads_after_retry = irn_pr.LoadJournal("r18-p13")[0]["emergencyReloads"]
            self.assertTrue(irn_pr.RequestCheckpoint(p_pr, "interval", 1, "BG2600"))
            self.assertEqual(reloads_after_retry, irn_pr.LoadJournal("r18-p13")[0]["emergencyReloads"])

            # P2: Renewed combat lease (heartbeat bumped before lock) is NOT expired.
            lr_ra, irn_ra, _, _, _, _ = _make_fs18()
            lr_rb, irn_rb, _, _, _, gg_rb = _make_fs18()
            pra = lr_ra.table_from({"runId": "r18-lease", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            prb = lr_rb.table_from({"runId": "r18-lease", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn_ra.OnTick(pra, True, False, 1, "BG2600")
            hb_tag = irn_ra["_sessionSalt"]
            j_old = irn_rb.LoadJournal("r18-lease")[0]
            j_renew = irn_rb.LoadJournal("r18-lease")[0]
            old_hb = j_old["combatHeartbeats"][hb_tag]
            j_renew["combatHeartbeats"][hb_tag] = old_hb + 18
            (root / "Ironman" / "r18-lease.json").write_text(irn_rb.EncodeJson(j_renew), encoding="utf-8")
            clk[0] = old_hb + 25  # old_hb expired, old_hb+18 still fresh (7s old)
            ok_ren = irn_rb.SaveJournal(j_old, False, False, None, False, lr_rb.table_from({
                "clearCombatSnapshot": lr_rb.table_from({hb_tag: lr_rb.table_from({"seq": 1, "hb": old_hb})}),
                "applyLeaseReloadInLock": True,
            }))
            self.assertTrue(ok_ren)
            j_after = irn_rb.LoadJournal("r18-lease")[0]
            self.assertEqual(1, j_after["dirtyCombat"])
            self.assertEqual(0, j_after["emergencyReloads"])

            # P2: Certificate rollback aborts cleanly on ambiguous HTML read error (preserves original HTML/JSON pair).
            lr_cb, _, chm_cb, crt_cb, _, gg_cb = _make_fs18()
            p_cb = lr_cb.table_from({"runId": "r18-cert", "tier": 1, "world": 2, "ironman": 0, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "rules": _gold_rules(lr_cb), "emittedCampaigns": lr_cb.table()})
            chm_cb["_state"]["profile"] = p_cb
            self.assertIsNotNone(crt_cb.EmitCampaign("SNAPSHOT", p_cb, False))
            cdir18 = root / "Certificates"
            snap_h = (cdir18 / "r18-cert-SNAPSHOT.html").read_text(encoding="utf-8")
            snap_j = (cdir18 / "r18-cert-SNAPSHOT.json").read_text(encoding="utf-8")
            orig_rcb = gg_cb["_py_rb18"]
            gg_cb["_py_rb18"] = lambda p: None if str(p).endswith("r18-cert-SNAPSHOT.html") else orig_rcb(p)
            p_cb["deaths"] = 2
            f_cb, err_cb = crt_cb.EmitCampaign("SNAPSHOT", p_cb, True)
            self.assertIsNone(f_cb)
            self.assertEqual("write_failed", err_cb)
            self.assertEqual(snap_h, (cdir18 / "r18-cert-SNAPSHOT.html").read_text(encoding="utf-8"))
            self.assertEqual(snap_j, (cdir18 / "r18-cert-SNAPSHOT.json").read_text(encoding="utf-8"))
            gg_cb["_py_rb18"] = orig_rcb

            # P2: Expired foreign combat lease is flushed BEFORE stamping BG1 Ironman cert (no false Unbroken).
            lr_ub_a, irn_ub_a, _, _, _, _ = _make_fs18()
            lr_ub_b, irn_ub_b, chm_ub_b, crt_ub_b, _, _ = _make_fs18()
            pub_a = lr_ub_a.table_from({"runId": "r18-ub", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr_ub_a), "emittedCampaigns": lr_ub_a.table()})
            pub_b = lr_ub_b.table_from({"runId": "r18-ub", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr_ub_b), "emittedCampaigns": lr_ub_b.table()})
            chm_ub_b["_state"]["profile"] = pub_b
            irn_ub_b.SyncOnLoad(pub_b)
            irn_ub_a.OnTick(pub_a, True, False, 1, "BG2600")
            clk[0] += 25  # Lease expired BEFORE OnTick 5s poll!
            self.assertFalse(irn_ub_b.IsJournalVerified(pub_b))
            cert_ub = crt_ub_b.EmitCampaign("BG1", pub_b, True)
            self.assertIsNotNone(cert_ub)
            self.assertEqual(1, cert_ub["emergencyReloads"])
            self.assertFalse(cert_ub["unbroken"])

            # P3-1: Superscript digits COM¹/LPT² rejected in both Latin-1 and UTF-8.
            def _raw_sav18(nm: bytes) -> bytes:
                body = zlib.compress(b"ok")
                return b"SAV V1.0" + struct.pack("<I", len(nm)) + nm + struct.pack("<II", 2, len(body)) + body
            for bad_nm in (b"COM\xb9.ARE\x00", b"LPT\xb2.ARE\x00", "COM¹.ARE\x00".encode("utf-8"), "LPT².ARE\x00".encode("utf-8")):
                self.assertFalse(irn1._validateSavBytes(_raw_sav18(bad_nm)), bad_nm)

            # P3-2: Static component 330 disables Silver availability and SelectPreset(2, ...).
            lr_s, _, _, _, run_s, _ = _make_fs18()
            lr_s.execute("CBRCAP.hasStaticStrictPotions330 = true; CBRCAP.hasStrictPotionsHook = false")
            self.assertFalse(run_s.IsSilverAvailable())
            self.assertIsNone(run_s.SelectPreset(2, 2))
            self.assertIn('clickable lua "CBRRUN.IsSilverAvailable()"', (LUA_DIR / "CBRRUN.menu").read_text(encoding="utf-8"))

    # Round 19 regressions (P1 #1, P1 #2, P2 #1, P2 #2, P3 #1, P3 #2, P3 #3, P3 #5).
    def test_rereview19_all_p1_p2_p3_invariants(self):
        with tempfile.TemporaryDirectory(prefix="cbr-r19-") as raw:
            root = Path(raw)
            s1 = root / "save" / "000000001--Quick-Save"
            s1.mkdir(parents=True)
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(1))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"init19"))
            clk, tick = [5000], [200]

            def _make_fs19(salt: str = "sess19"):
                lr = LuaRuntime(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
                gg = lr.globals()
                gg["_py_clk19"] = lambda: clk[0]
                gg["_py_tick19"] = lambda: tick[0]
                gg["_py_ex19"] = lambda p: Path(str(p)).is_file()
                gg["_py_de19"] = lambda d: Path(str(d)).is_dir()
                gg["_py_ls19"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table()
                gg["_py_mk19"] = lambda d: (Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
                gg["_py_cp19"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
                gg["_py_mv19"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
                gg["_py_rm19"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
                gg["_py_rmf19"] = lambda p: (Path(str(p)).unlink(missing_ok=True), True)[-1]
                def _w19(p, c):
                    pp = Path(str(p)); pp.parent.mkdir(parents=True, exist_ok=True)
                    tmp = pp.with_name(pp.name + ".pytmp")
                    tmp.write_bytes(c.encode("utf-8") if isinstance(c, str) else bytes(c))
                    tmp.replace(pp)
                    return True
                gg["_py_w19"] = _w19
                gg["_py_rb19"] = lambda p: Path(str(p)).read_bytes() if Path(str(p)).is_file() else None
                for mod in ("CBRIRN", "CBRCRT", "CBRRUN", "CBRCHM"):
                    lr.execute((LUA_DIR / f"{mod}.lua").read_text(encoding="utf-8"))
                irn = gg["CBRIRN"]
                irn["_profileRootOverride"] = str(root)
                irn["_sessionSalt"] = salt
                lr.execute("""
                CBRCAP = { isEet = true, isSod = false, hasBg2Content = true, hasToBBalthazar = true, hasSodBridge = true, hasBaeloth = true,
                           hasStaticStrictPotions330 = false, hasDragonsHook = true, hasEmotionHook = true,
                           hasStrictPotionsHook = true, hasBackTravelHook = true, hasBaelothHook = true,
                           hasXpCapsConfig = true, hasXpCapsPolicy = true }
                CBRARN = { SetConfig = function() end }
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
                EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_worldTime = { m_gameTime = 0 } } } }
                CBRCHM._getWorldTick = function() return _py_tick19() end
                CBRCHM._isSaveActive = function() return true end
                CBRCHM._isPlayer1Resolved = function() return true end
                CBRCHM._notify = function() end
                worldScreen = { OnQuickSaveButtonClick = function() return true end }
                optionsScreen = { SaveGame = function() end, LoadGame = function() end, QuitGame = function() end }
                saveScreen = { SaveGame = function() end }
                loadScreen = { LoadGame = function() end }
                storeScreen = { OnRentRoomButtonClick = function() end }
                startEngine = { OnContinueGame = function() end }
                Infinity_PushMenu = function() end
                CBRIRN._clockOverride = function() return _py_clk19() end
                CBRIRN._fileExistsOverride = function(p) return _py_ex19(p) end
                CBRIRN._dirExistsOverride = function(d) return _py_de19(d) end
                CBRIRN._listDirOverride = function(d) return _py_ls19(d) end
                CBRIRN._mkdirOverride = function(d) return _py_mk19(d) end
                CBRIRN._copyDirOverride = function(s, d) return _py_cp19(s, d) end
                CBRIRN._moveDirOverride = function(s, d) return _py_mv19(s, d) end
                CBRIRN._removeDirOverride = function(d) return _py_rm19(d) end
                CBRIRN._removeFileOverride = function(p) return _py_rmf19(p) end
                CBRIRN._writeOverride = function(p, c) return _py_w19(p, c) end
                CBRIRN._readOverride = function(p) return _py_rb19(p) end
                """)
                return lr, irn, gg["CBRCRT"], gg

            def _ckpt(irn, prof, wt, prev_toks: bytes, tag: bytes):
                (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(wt, prev_toks))
                (s1 / "BALDUR.SAV").write_bytes(_make_sav(tag))
                self.assertTrue(irn.RequestCheckpoint(prof, "interval", 1, "BG2600"))
                tok = str(prof["stagedCheckpointToken"])
                (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(wt + 1, prev_toks + tok.encode("ascii")))
                (s1 / "BALDUR.SAV").write_bytes(_make_sav(tag + b"b"))
                tick[0] += 10
                irn._pollPendingCheckpoint(prof, False)
                return tok.encode("ascii")

            # P1 #1: Rollback keeps checkpoint 2 or its .old + txn marker when one GAM read fails.
            lr1, irn1, _, gg1 = _make_fs19("s19a")
            p1 = lr1.table_from({"runId": "r19-p11", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn1.SyncOnLoad(p1)
            t1 = _ckpt(irn1, p1, 10, b"", b"c1")
            t2 = _ckpt(irn1, p1, 20, t1, b"c2")
            self.assertEqual(2, p1["activeSnapshotSeq"])
            br1 = Path(irn1.GetRunBackupRoot("r19-p11"))
            gam2 = (br1 / "interval-cur" / "BALDUR.GAM").read_bytes()
            jpath1 = root / "Ironman" / "r19-p11.json"
            orig_w1, orig_r1 = gg1["_py_w19"], gg1["_py_rb19"]
            arm_deny = [0]
            j_write_denied = [False]
            gam_read_denied = [False]
            def _rb1(p):
                ps = str(p)
                if arm_deny[0] > 0 and ("interval-cur\\" in ps or "interval-cur/" in ps) and ps.lower().endswith("baldur.gam"):
                    arm_deny[0] -= 1
                    gam_read_denied[0] = True
                    return None
                return orig_r1(p)
            def _w1(p, c):
                if Path(str(p)) == jpath1:
                    arm_deny[0] = 1
                    j_write_denied[0] = True
                    return False
                return orig_w1(p, c)
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(30, t1 + t2))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"c3"))
            self.assertTrue(irn1.RequestCheckpoint(p1, "interval", 1, "BG2600"))
            t3 = str(p1["stagedCheckpointToken"]).encode("ascii")
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(31, t2 + t3))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"c3b"))
            # Fail only the commit SaveJournal write during backup promotion, then deny one GAM read during rollback.
            gg1["_py_rb19"] = _rb1
            gg1["_py_w19"] = _w1
            tick[0] += 10
            irn1._pollPendingCheckpoint(p1, False)
            gg1["_py_rb19"] = orig_r1
            gg1["_py_w19"] = orig_w1
            self.assertTrue(j_write_denied[0])
            self.assertTrue(gam_read_denied[0])
            self.assertEqual(2, p1["activeSnapshotSeq"])
            cur_g = (br1 / "interval-cur" / "BALDUR.GAM").read_bytes()
            has_old = any(p.is_dir() and ".old" in p.name for p in br1.iterdir())
            self.assertTrue(cur_g == gam2 or (has_old and (br1 / ".rot_txn.json").is_file()))

            # P1 #2 + P3 #1: First transient read failure on chapter-01 preserves original chapter backup & cleans staging.
            lr2, irn2, _, gg2 = _make_fs19("s19b")
            p2 = lr2.table_from({"runId": "r19-p12", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn2.SyncOnLoad(p2)
            t21 = _ckpt(irn2, p2, 10, b"", b"ch1a")
            br2 = Path(irn2.GetRunBackupRoot("r19-p12"))
            orig_ch1 = (br2 / "chapter-01" / "BALDUR.GAM").read_bytes()
            orig_r2 = gg2["_py_rb19"]
            ch_deny = [1]
            def _rb2(p):
                ps = str(p)
                if ch_deny[0] > 0 and ("chapter-01\\" in ps or "chapter-01/" in ps) and ps.lower().endswith("baldur.gam"):
                    ch_deny[0] -= 1
                    return None
                return orig_r2(p)
            gg2["_py_rb19"] = _rb2
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(20, t21))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"ch1b"))
            self.assertTrue(irn2.RequestCheckpoint(p2, "interval", 1, "BG2600"))
            t22 = str(p2["stagedCheckpointToken"]).encode("ascii")
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(21, t21 + t22))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"ch1bb"))
            tick[0] += 10
            irn2._pollPendingCheckpoint(p2, False)
            gg2["_py_rb19"] = orig_r2
            self.assertEqual(orig_ch1, (br2 / "chapter-01" / "BALDUR.GAM").read_bytes())
            if p2["activeSnapshotSeq"] == 1:
                self.assertFalse(any(".staging" in p.name for p in br2.iterdir()))

            # P2 #1: Session B initial load charges 0 reloads if Session A renews its combat heartbeat before B saves.
            clk[0] = 4000
            lrA, irnA, _, _ = _make_fs19("sessA19")
            pA = lrA.table_from({"runId": "r19-p21", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irnA.SyncOnLoad(pA)
            irnA.OnTick(pA, True, False, 1, "BG2600")
            clk[0] = 4025
            lrB, irnB, _, ggB = _make_fs19("sessB19")
            pB = lrB.table_from({"runId": "r19-p21", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            jpath3 = root / "Ironman" / "r19-p21.json"
            orig_rB = ggB["_py_rb19"]
            j_reads = [0]
            def _rB_renew(p):
                if Path(str(p)) == jpath3:
                    j_reads[0] += 1
                    if j_reads[0] == 2:
                        # Renew session A after SyncOnLoad observed expiry, before SaveJournal merges under lock.
                        jl = json.loads(jpath3.read_text(encoding="utf-8"))
                        jl["combatHeartbeats"]["sessA19"] = 4025
                        jpath3.write_text(json.dumps(jl), encoding="utf-8")
                return orig_rB(p)
            ggB["_py_rb19"] = _rB_renew
            jB = irnB.SyncOnLoad(pB)
            ggB["_py_rb19"] = orig_rB
            self.assertEqual(0, jB["emergencyReloads"])
            # Round 21 P2 #3: renewed foreign combat session stays monitored and charges 1 reload after expiry.
            clk[0] = 4030
            irnB.OnTick(pB, False, False, 1, "BG2600")
            clk[0] = 4041
            irnB.OnTick(pB, False, False, 1, "BG2600")
            clk[0] = 4065
            irnB.OnTick(pB, False, False, 1, "BG2600")
            jB_exp = irnB.LoadJournal("r19-p21")[0]
            self.assertEqual(0, jB_exp["dirtyCombat"])
            self.assertEqual(1, jB_exp["emergencyReloads"])

            # P2 #2: Incomplete cert_txn missing hadPrev* fields never deletes valid certificate pair.
            clk[0] = 7000
            lr4, _, crt4, gg4 = _make_fs19("s19c")
            p4 = lr4.table_from({"runId": "r19-p22", "ironman": 0, "tier": 1, "world": 2, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "rules": lr4.table(), "emittedCampaigns": lr4.table()})
            gg4["CBRCHM"]["_state"]["profile"] = p4
            crt4.EmitCampaign("BG1", p4, False)
            cdir = root / "Certificates"
            hp4, jp4, tp4 = cdir / "r19-p22-BG1.html", cdir / "r19-p22-BG1.json", cdir / "r19-p22-BG1.cert_txn.json"
            orig_h4, orig_j4 = hp4.read_bytes(), jp4.read_bytes()
            tp4.write_text(json.dumps({"runId": "r19-p22", "campaign": "BG1", "nextHtml": "X", "nextJson": "Y"}), encoding="utf-8")
            out4, err4 = crt4.EmitCampaign("BG1", p4, False)
            self.assertIsNone(out4)
            self.assertEqual("write_failed", err4)
            self.assertEqual(orig_h4, hp4.read_bytes())
            self.assertEqual(orig_j4, jp4.read_bytes())
            self.assertTrue(tp4.is_file())

            # P3 #3: Failed cert txn marker removal keeps backoff, leaves emitted false, and retries via CheckMilestones.
            clk[0] = 7100
            lr5, _, crt5, gg5 = _make_fs19("s19d")
            lr5.execute("function EEex_GameState_GetGlobalInt(k) return (k == 'ENDOFBG1') and 1 or 0 end")
            p5 = lr5.table_from({"runId": "r19-p33", "ironman": 0, "tier": 1, "world": 2, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "rules": lr5.table(), "emittedCampaigns": lr5.table()})
            gg5["CBRCHM"]["_state"]["profile"] = p5
            tp5 = cdir / "r19-p33-BG1.cert_txn.json"
            orig_rmf5 = gg5["_py_rmf19"]
            gg5["_py_rmf19"] = lambda p: False if Path(str(p)) == tp5 else orig_rmf5(p)
            out5 = crt5.EmitCampaign("BG1", p5, False)
            self.assertIsNotNone(out5)
            self.assertFalse(bool(crt5["_state"]["emitted"]["r19-p33:BG1"]))
            self.assertTrue(tp5.is_file())
            gg5["_py_rmf19"] = orig_rmf5
            clk[0] += 35
            tick[0] += 460
            crt5.CheckMilestones(p5)
            self.assertFalse(tp5.is_file())
            # Round 21 P2 #4: pendingTxnCleanup is cleared once reuse reconciles the marker (no repeated EmitCampaign calls).
            self.assertIsNone(crt5["_state"]["pendingTxnCleanup"]["r19-p33:BG1"])
            calls5 = [0]
            orig_emit5 = crt5["EmitCampaign"]
            gg5["_py_emit5"] = lambda *a: (calls5.__setitem__(0, calls5[0] + 1), orig_emit5(*a))[-1]
            lr5.execute("function CBRCRT.EmitCampaign(...) return _py_emit5(...) end")
            for _ in range(4):
                clk[0] += 35
                tick[0] += 460
                crt5.CheckMilestones(p5)
            self.assertEqual(0, calls5[0])

            # Round 20 P2 #2: Incomplete cert_txn with hadPrev*=false and missing next* never deletes valid certificate pair.
            clk[0] = 7200
            lr6, _, crt6, gg6 = _make_fs19("s20c")
            p6 = lr6.table_from({"runId": "r20-p22", "ironman": 0, "tier": 1, "world": 2, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "rules": lr6.table(), "emittedCampaigns": lr6.table()})
            gg6["CBRCHM"]["_state"]["profile"] = p6
            crt6.EmitCampaign("BG1", p6, False)
            hp6, jp6, tp6 = cdir / "r20-p22-BG1.html", cdir / "r20-p22-BG1.json", cdir / "r20-p22-BG1.cert_txn.json"
            orig_h6, orig_j6 = hp6.read_bytes(), jp6.read_bytes()
            tp6.write_text(json.dumps({"runId": "r20-p22", "campaign": "BG1", "hadPrevHtml": False, "hadPrevJson": False}), encoding="utf-8")
            out6, err6 = crt6.EmitCampaign("BG1", p6, False)
            self.assertIsNone(out6)
            self.assertEqual("write_failed", err6)
            self.assertEqual(orig_h6, hp6.read_bytes())
            self.assertEqual(orig_j6, jp6.read_bytes())
            self.assertTrue(tp6.is_file())

            # P3 #2: CONIN$ and CONOUT$ rejected by _validateSavBytes.
            def _raw_sav19(nm: bytes) -> bytes:
                body = zlib.compress(b"ok")
                return b"SAV V1.0" + struct.pack("<I", len(nm)) + nm + struct.pack("<II", 2, len(body)) + body
            for dev in (b"CONIN$.ARE\x00", b"CONOUT$.ARE\x00", b"CONIN$\x00", b"CONOUT$\x00"):
                self.assertFalse(irn1._validateSavBytes(_raw_sav19(dev)), dev)

            # P3 #5: Hash formatting works for values > 2^31 across all runtimes (including Lua 5.2).
            import importlib
            lr52 = importlib.import_module("lupa.lua52").LuaRuntime(unpack_returned_tuples=True)
            self.assertEqual("10:3594042373", lr52.eval('string.format("%d:%.0f", 10, 3594042373)'))

            # Round 20 P2 #1: First checkpoint (hasOld=false) retains .rot_txn.json on failed commit + single rollback read failure.
            clk[0] = 7300
            lr7, irn7, _, gg7 = _make_fs19("s20a")
            p7 = lr7.table_from({"runId": "r20-p21", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn7.SyncOnLoad(p7)
            br7 = Path(irn7.GetRunBackupRoot("r20-p21"))
            jp7 = root / "Ironman" / "r20-p21.json"
            orig_w7, orig_r7 = gg7["_py_w19"], gg7["_py_rb19"]
            deny7 = [0]
            fired_w7, fired_r7 = [False], [False]
            def _rb7(p):
                ps = str(p)
                if deny7[0] > 0 and ("interval-cur\\" in ps or "interval-cur/" in ps) and ps.lower().endswith("baldur.gam"):
                    deny7[0] -= 1
                    fired_r7[0] = True
                    return None
                return orig_r7(p)
            def _w7(p, c):
                if Path(str(p)) == jp7:
                    deny7[0] = 1
                    fired_w7[0] = True
                    return False
                return orig_w7(p, c)
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(40, b""))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"r20a"))
            self.assertTrue(irn7.RequestCheckpoint(p7, "interval", 1, "BG2600"))
            t7 = str(p7["stagedCheckpointToken"]).encode("ascii")
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(41, t7))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"r20ab"))
            gg7["_py_rb19"] = _rb7
            gg7["_py_w19"] = _w7
            tick[0] += 10
            irn7._pollPendingCheckpoint(p7, False)
            gg7["_py_rb19"] = orig_r7
            gg7["_py_w19"] = orig_w7
            self.assertTrue(fired_w7[0] and fired_r7[0])
            self.assertEqual(0, p7["activeSnapshotSeq"])
            self.assertTrue((br7 / ".rot_txn.json").is_file())

            # Round 20 P3 #2: Second read failure on interval-cur/BALDUR.GAM cleans staging dirs on abort.
            clk[0] = 7400
            lr8, irn8, _, gg8 = _make_fs19("s20b")
            p8 = lr8.table_from({"runId": "r20-p32", "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0})
            irn8.SyncOnLoad(p8)
            t81 = _ckpt(irn8, p8, 50, b"", b"r20b1")
            br8 = Path(irn8.GetRunBackupRoot("r20-p32"))
            orig_r8 = gg8["_py_rb19"]
            cur_cnt8 = [0]
            def _rb8(p):
                ps = str(p)
                if ("interval-cur\\" in ps or "interval-cur/" in ps) and ps.lower().endswith("baldur.gam"):
                    cur_cnt8[0] += 1
                    if cur_cnt8[0] == 2:
                        return None
                return orig_r8(p)
            gg8["_py_rb19"] = _rb8
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(60, t81))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"r20b2"))
            self.assertTrue(irn8.RequestCheckpoint(p8, "interval", 2, "BG2600"))
            t82 = str(p8["stagedCheckpointToken"]).encode("ascii")
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(61, t81 + t82))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"r20b2b"))
            tick[0] += 10
            irn8._pollPendingCheckpoint(p8, False)
            gg8["_py_rb19"] = orig_r8
            self.assertEqual(1, p8["activeSnapshotSeq"])
            self.assertFalse(any(".staging" in p.name for p in br8.iterdir()))

    # Round 22 regressions (P1 #1, P2 #1-#6, P3 #1).
    def test_rereview22_all_p1_p2_p3_invariants(self):
        def _gold_rules(lr):
            return lr.table_from({
                "Enabled": 1, "NoCombatQuickLoot": 1, "OncePerSpellLearnXP": 1,
                "ChapterXpCaps": 1, "PhysicalResCap": 1, "StoreVigilance": 1, "EmotionNoStack": 1,
                "LethalDragonMelee": 1, "BridgeSequencers": 1, "StrictPotions": 1, "BackTravelClosed": 1,
                "BaelothSpellbook": 1, "BlockTraps": 1, "BlockWishMulti": 1, "BlockTimeStopChain": 1,
                "LockReformInCombat": 1, "SyncArenaLocks": 1, "BlockBalthazarBargain": 1,
            })

        # P2 #6: standalone SoD applicability uses GAME_INCLUDES ~sod~ (not unsupported GAME_IS ~sod~).
        cm_tpa = (ROOT / "chriz-bg-rebalance/lib/challenge_mode_runtime.tpa").read_text(encoding="utf-8")
        self.assertIn("GAME_INCLUDES ~sod~", cm_tpa)
        self.assertNotIn("GAME_IS ~sod~", cm_tpa)
        self.assertNotIn("GAME_IS ~sod eet~", cm_tpa)
        self.assertNotIn("GAME_IS ~bgee sod eet~", cm_tpa)

        # P2 #1: Player1 profile ignores invalid m_id=0 and retains queued id=42 while wrapper m_id is missing.
        env_p1 = _make_runtime()
        lr_p1, chm_p1 = env_p1["lua"], env_p1["chm"]
        lr_p1.execute("""
        local _spA = { m_id = 0, m_name = "A" }
        local _spB = { m_id = 0, m_name = "B" }
        local _spHero = { m_id = 42, m_name = "Hero" }
        local _spWrapNoId = { m_name = "HeroWrap" }
        _G._r22_cur = nil
        EngineGlobals = EngineGlobals or {}
        EngineGlobals.g_pBaldurChitin = EngineGlobals.g_pBaldurChitin or {}
        EngineGlobals.g_pBaldurChitin.m_pObjectGame = {
            m_worldTime = { m_gameTime = 0 },
            m_characters = { get = function(_, i) return (i == 0 and _G._r22_cur) and 42 or 0 end },
        }
        EEex_GameObject_Get = function(id) return (id == 42) and _G._r22_cur or nil end
        _G._r22_spA, _G._r22_spB, _G._r22_spHero, _G._r22_spWrap = _spA, _spB, _spHero, _spWrapNoId
        """)
        exp_p1, imp_p1 = env_p1["marshal"]["CEBG_RunProfile"]
        chm_p1["_state"]["profile"] = None
        chm_p1["_state"]["marshalledProfile"] = None
        chm_p1["_state"]["marshalCandidates"] = lr_p1.table()
        prof_a = lr_p1.table_from({"v": 2, "runId": "run-r22-zero", "tier": 2, "world": 2, "ironman": 0, "rules": _gold_rules(lr_p1)})
        imp_p1(lr_p1.globals()["_r22_spA"], lr_p1.table_from({"v": 2, "runId": "run-r22-zero", "tier": 2, "world": 2, "ironman": 0}))
        self.assertEqual(0, len(exp_p1(lr_p1.globals()["_r22_spB"])))
        # Queued id=42 survives wrapper with missing m_id, then resolves once m_id=42 returns.
        chm_p1["_state"]["marshalCandidates"] = lr_p1.table()
        imp_p1(lr_p1.globals()["_r22_spHero"], lr_p1.table_from({"v": 2, "runId": "run-r22-42", "tier": 1, "world": 2, "ironman": 1}))
        lr_p1.execute("_G._r22_cur = _G._r22_spWrap")
        self.assertFalse(chm_p1._resolveMarshalledCandidates())
        self.assertEqual(1, len(chm_p1["_state"]["marshalCandidates"]))
        lr_p1.execute("_G._r22_cur = _G._r22_spHero")
        self.assertTrue(chm_p1._resolveMarshalledCandidates())
        self.assertEqual("run-r22-42", chm_p1["_state"]["profile"]["runId"])

        # P2 #5: menu load returning false + push failing falls through to launch action (no stranded pendingLaunchFn).
        env_m = _make_runtime()
        lr_m, run_m = env_m["lua"], env_m["run"]
        launched = [0]
        lr_m.globals()["_py_r22_launch"] = lambda: launched.__setitem__(0, launched[0] + 1)
        lr_m.execute("""
        _G._r22_load_ret = false
        _G._r22_push_fail = false
        EEex_Menu_LoadFile = function() return _G._r22_load_ret end
        Infinity_PushMenu = function() if _G._r22_push_fail then error("push_boom") end return true end
        local _ref = {}
        local _fns = { [_ref] = function() _py_r22_launch() end }
        EEex_Menu_GetItemFunction = function(r) return _fns[r] end
        EEex_Menu_SetItemFunction = function(r, f) _fns[r] = f end
        local _item = { type = 1, text = { text = "NEW_GAME_BUTTON" }, reference_action = _ref, next = nil }
        local _menu = { items = _item, reference_onOpen = {} }
        EEex_Menu_Find = function(n) return (n == "START_SP") and _menu or nil end
        EEex_Menu_GetItemVariant = function(v) return v end
        CBRRUN._state.menusLoaded = false
        CBRRUN._wrappedKeys = {}
        CBRRUN.InstallMenuHooks()
        _G._r22_fire = function() return _fns[_ref]() end
        """)
        lr_m.execute("_G._r22_fire()")
        self.assertEqual(1, launched[0])
        self.assertFalse(bool(run_m["_state"]["menusLoaded"]))
        self.assertIsNone(run_m["_state"]["pendingLaunchFn"])
        lr_m.execute("_G._r22_load_ret = true; _G._r22_push_fail = true; _G._r22_fire()")
        self.assertEqual(2, launched[0])
        self.assertFalse(bool(run_m["_state"]["menusLoaded"]))
        self.assertIsNone(run_m["_state"]["pendingLaunchFn"])

        # P2 #2: Pre-tick EmitCurrent() with rolled-back save + expired foreign combat lease charges 1 reload (not 2).
        env_d = _make_runtime()
        chm_d, crt_d, irn_d, lr_d = env_d["chm"], env_d["crt"], env_d["irn"], env_d["lua"]
        pr_d = chm_d.ApplyPendingRunSelection(env_d["run"].SelectPreset(1, 2))
        pr_d["ironman"] = 1
        irn_d.SyncOnLoad(pr_d)
        jp_d = irn_d.GetJournalPath(pr_d["runId"])
        d_d = json.loads(env_d["files"][jp_d])
        d_d["activeSnapshotSeq"] = 5
        d_d["lastIssuedNonce"] = max(int(d_d.get("lastIssuedNonce", 0)), 1)
        d_d["committedToken"] = f"<CEBGTOK:{pr_d['runId']}#5#1>"
        d_d["combatSessions"] = {"deadPeer": 1}
        d_d["combatHeartbeats"] = {"deadPeer": 1}
        d_d["dirtyCombat"] = 1
        env_d["files"][jp_d] = json.dumps(d_d)
        exp_d, imp_d = env_d["marshal"]["CEBG_RunProfile"]
        saved_d = exp_d(env_d["p0"])
        irn_d.ResetSession()
        chm_d["_state"]["profile"] = None
        chm_d["_state"]["marshalledProfile"] = None
        imp_d(env_d["p0"], saved_d)
        cert_d, err_d = crt_d.EmitCurrent()
        self.assertIsNone(cert_d)
        self.assertEqual("journal_unavailable", err_d)
        self.assertEqual(1, irn_d.LoadJournal(pr_d["runId"])[0]["emergencyReloads"])

        with tempfile.TemporaryDirectory(prefix="cbr-r22-") as raw:
            root = Path(raw)
            s1 = root / "save" / "000000001--Quick-Save"
            s1.mkdir(parents=True)
            (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(1))
            (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"init22"))
            clk, tick = [8000], [500]

            def _make_fs22(salt: str = "s22"):
                lr = LuaRuntime(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
                gg = lr.globals()
                gg["_py_clk22"] = lambda: clk[0]
                gg["_py_tick22"] = lambda: tick[0]
                gg["_py_ex22"] = lambda p: Path(str(p)).is_file()
                gg["_py_de22"] = lambda d: Path(str(d)).is_dir()
                gg["_py_ls22"] = lambda d: lr.table_from([x.name for x in Path(str(d)).iterdir() if x.is_dir()]) if Path(str(d)).is_dir() else lr.table()
                gg["_py_mk22"] = lambda d: (Path(str(d)).mkdir(parents=True, exist_ok=True), True)[-1]
                gg["_py_cp22"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.copytree(str(s), str(d)), True)[-1]
                gg["_py_mv22"] = lambda s, d: (shutil.rmtree(str(d), ignore_errors=True), shutil.move(str(s), str(d)), True)[-1]
                gg["_py_rm22"] = lambda d: (shutil.rmtree(str(d), ignore_errors=True), True)[-1]
                gg["_py_rmf22"] = lambda p: (Path(str(p)).unlink(missing_ok=True), True)[-1]
                def _w22(p, c):
                    pp = Path(str(p)); pp.parent.mkdir(parents=True, exist_ok=True)
                    tmp = pp.with_name(pp.name + ".pytmp")
                    tmp.write_bytes(c.encode("utf-8") if isinstance(c, str) else bytes(c))
                    tmp.replace(pp)
                    return True
                gg["_py_w22"] = _w22
                gg["_py_rb22"] = lambda p: Path(str(p)).read_bytes() if Path(str(p)).is_file() else None
                for mod in ("CBRIRN", "CBRCRT", "CBRRUN", "CBRCHM"):
                    lr.execute((LUA_DIR / f"{mod}.lua").read_text(encoding="utf-8"))
                irn = gg["CBRIRN"]
                irn["_profileRootOverride"] = str(root)
                irn["_sessionSalt"] = salt
                lr.execute("""
                CBRCAP = { isEet = true, isSod = false, hasBg2Content = true, hasToBBalthazar = true, hasSodBridge = true, hasBaeloth = true,
                           hasStaticStrictPotions330 = false, hasDragonsHook = true, hasEmotionHook = true,
                           hasStrictPotionsHook = true, hasBackTravelHook = true, hasBaelothHook = true,
                           hasXpCapsConfig = true, hasXpCapsPolicy = true }
                CBRARN = { SetConfig = function() end }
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
                EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_worldTime = { m_gameTime = 0 } } } }
                CBRCHM._getWorldTick = function() return _py_tick22() end
                CBRCHM._isSaveActive = function() return true end
                CBRCHM._isPlayer1Resolved = function() return true end
                CBRCHM._notify = function() end
                _G._r22_globals = {}
                EEex_GameState_GetGlobalInt = function(k) return _G._r22_globals[k] or 0 end
                worldScreen = { OnQuickSaveButtonClick = function() return true end }
                optionsScreen = { SaveGame = function() end, LoadGame = function() end, QuitGame = function() end }
                saveScreen = { SaveGame = function() end }
                loadScreen = { LoadGame = function() end }
                storeScreen = { OnRentRoomButtonClick = function() end }
                startEngine = { OnContinueGame = function() end }
                Infinity_PushMenu = function() end
                CBRIRN._clockOverride = function() return _py_clk22() end
                CBRIRN._fileExistsOverride = function(p) return _py_ex22(p) end
                CBRIRN._dirExistsOverride = function(d) return _py_de22(d) end
                CBRIRN._listDirOverride = function(d) return _py_ls22(d) end
                CBRIRN._mkdirOverride = function(d) return _py_mk22(d) end
                CBRIRN._copyDirOverride = function(s, d) return _py_cp22(s, d) end
                CBRIRN._moveDirOverride = function(s, d) return _py_mv22(s, d) end
                CBRIRN._removeDirOverride = function(d) return _py_rm22(d) end
                CBRIRN._removeFileOverride = function(p) return _py_rmf22(p) end
                CBRIRN._writeOverride = function(p, c) return _py_w22(p, c) end
                CBRIRN._readOverride = function(p) return _py_rb22(p) end
                """)
                return lr, irn, gg["CBRCRT"], gg["CBRCHM"], gg

            def _ckpt22(irn, prof, wt, prev_toks: bytes, tag: bytes):
                (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(wt, prev_toks))
                (s1 / "BALDUR.SAV").write_bytes(_make_sav(tag))
                self.assertTrue(irn.RequestCheckpoint(prof, "interval", 1, "BG2600"))
                tok = str(prof["stagedCheckpointToken"])
                (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(wt + 1, prev_toks + tok.encode("ascii")))
                (s1 / "BALDUR.SAV").write_bytes(_make_sav(tag + b"b"))
                tick[0] += 10
                irn._pollPendingCheckpoint(prof, False)
                return tok.encode("ascii")

            # P1 #1: damaged interval-cur/BALDUR.SAV (valid GAM + token) does not block checkpoints 3 and 4.
            lr1, irn1, _, _, _ = _make_fs22("r22-p1")
            p1 = lr1.table_from({"runId": "r22-bak", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr1)})
            irn1.SyncOnLoad(p1)
            t1 = _ckpt22(irn1, p1, 10, b"", b"a1")
            t2 = _ckpt22(irn1, p1, 20, t1, b"a2")
            self.assertEqual(2, p1["activeSnapshotSeq"])
            cur_sav = Path(irn1.GetRunBackupRoot("r22-bak")) / "interval-cur" / "BALDUR.SAV"
            cur_sav.unlink()
            clk[0] += 40
            t3 = _ckpt22(irn1, p1, 30, t2, b"a3")
            self.assertEqual(3, p1["activeSnapshotSeq"])
            t4 = _ckpt22(irn1, p1, 40, t3, b"a4")
            self.assertEqual(4, p1["activeSnapshotSeq"])

            # P2 #3: peer combat lease appearing in journal AFTER clean sync is discovered and charged after expiry.
            lr_wa, irn_wa, _, _, _ = _make_fs22("peerA")
            lr_wb, irn_wb, _, _, _ = _make_fs22("peerB")
            pwa = lr_wa.table_from({"runId": "r22-watch", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr_wa)})
            pwb = lr_wb.table_from({"runId": "r22-watch", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr_wb)})
            irn_wb.SyncOnLoad(pwb)
            irn_wa.SyncOnLoad(pwa)
            irn_wa.OnTick(pwa, True, False, 1, "BG2600")
            clk[0] += 6
            tick[0] += 90
            irn_wb.OnTick(pwb, False, False, 1, "BG2600")
            self.assertIn("peerA", dict(irn_wb["_state"]["foreignCombatWatch"].items()))
            self.assertEqual(0, irn_wb.LoadJournal("r22-watch")[0]["emergencyReloads"])
            clk[0] += 25
            tick[0] += 90
            irn_wb.OnTick(pwb, False, False, 1, "BG2600")
            self.assertEqual(1, irn_wb.LoadJournal("r22-watch")[0]["emergencyReloads"])

            # P2 #4: active foreign combat session 1s after crash defers BG1 cert until resolved (no false Unbroken).
            lr_ua, irn_ua, _, _, _ = _make_fs22("ubA")
            lr_ub, irn_ub, crt_ub, chm_ub, _ = _make_fs22("ubB")
            pua = lr_ua.table_from({"runId": "r22-ub", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr_ua), "emittedCampaigns": lr_ua.table()})
            pub = lr_ub.table_from({"runId": "r22-ub", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr_ub), "emittedCampaigns": lr_ub.table()})
            chm_ub["_state"]["profile"] = pub
            irn_ub.SyncOnLoad(pub)
            irn_ua.OnTick(pua, True, False, 1, "BG2600")
            clk[0] += 1  # Still inside COMBAT_LEASE_SECONDS!
            self.assertFalse(irn_ub.IsJournalVerified(pub))
            c_def, err_def = crt_ub.EmitCampaign("BG1", pub, True)
            self.assertIsNone(c_def)
            self.assertEqual("journal_unavailable", err_def)
            clk[0] += 35  # Lease now expired and cert backoff passed.
            c_fin = crt_ub.EmitCampaign("BG1", pub, True)
            self.assertIsNotNone(c_fin)
            self.assertEqual(1, c_fin["emergencyReloads"])
            self.assertFalse(c_fin["unbroken"])

            # P3 #1: leftover BG1 and SNAPSHOT .cert_txn.json markers recover automatically after Lua restart.
            lr_c1, irn_c1, crt_c1, chm_c1, gg_c1 = _make_fs22("txnC1")
            pc1 = lr_c1.table_from({"runId": "r22-txn", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr_c1), "emittedCampaigns": lr_c1.table()})
            chm_c1["_state"]["profile"] = pc1
            irn_c1.SyncOnLoad(pc1)
            orig_rm1 = gg_c1["_py_rmf22"]
            gg_c1["_py_rmf22"] = lambda p: False if str(p).endswith(".cert_txn.json") else orig_rm1(p)
            self.assertIsNotNone(crt_c1.EmitCampaign("BG1", pc1, False))
            self.assertIsNotNone(crt_c1.EmitCampaign("SNAPSHOT", pc1, False))
            cdir = Path(crt_c1.GetCertificatesDir())
            bg1_txn = cdir / "r22-txn-BG1.cert_txn.json"
            snap_txn = cdir / "r22-txn-SNAPSHOT.cert_txn.json"
            self.assertTrue(bg1_txn.is_file() and snap_txn.is_file())
            # Restart Lua state cleanly (emittedCampaigns.BG1 already persisted).
            lr_c2, irn_c2, crt_c2, chm_c2, _ = _make_fs22("txnC2")
            pc2 = lr_c2.table_from({"runId": "r22-txn", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules(lr_c2), "emittedCampaigns": lr_c2.table_from({"BG1": True})})
            chm_c2["_state"]["profile"] = pc2
            irn_c2.SyncOnLoad(pc2)
            crt_c2.CheckMilestones(pc2)
            self.assertFalse(bg1_txn.is_file())
            self.assertFalse(snap_txn.is_file())

    def test_rereview23_all_p1_p2_invariants(self):
        # Verify R P1 #2, P1 #3, P2 #1, P2 #2, P2 #8 (Lua), and P2 #10 (Lua) on all 6 runtimes.
        def _gold_rules23(lr):
            return lr.table_from({k: 1 for k in [
                "Enabled", "BlockTraps", "BlockWishMulti", "BlockTimeStopChain",
                "LockReformInCombat", "SyncArenaLocks", "BlockBalthazarBargain",
                "NoCombatQuickLoot", "OncePerSpellLearnXP", "PhysicalResCap",
                "StoreVigilance", "EmotionNoStack", "LethalDragonMelee",
                "ChapterXpCaps", "BridgeSequencers", "StrictPotions",
                "BackTravelClosed", "BaelothSpellbook",
            ]})

        from lupa import lua51, lua52, lua53, lua54, lua55, luajit21
        for rt_name, factory in [
            ("lua51", lua51.LuaRuntime), ("lua52", lua52.LuaRuntime),
            ("lua53", lua53.LuaRuntime), ("lua54", lua54.LuaRuntime),
            ("lua55", lua55.LuaRuntime), ("luajit21", luajit21.LuaRuntime),
        ]:
            with self.subTest(runtime=rt_name):
                with tempfile.TemporaryDirectory(prefix=f"cbr-r23-{rt_name}-") as td:
                    root = Path(td)
                    s1 = root / "save" / "000000001--Quick-Save"
                    s1.mkdir(parents=True)
                    (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(1))
                    (s1 / "BALDUR.SAV").write_bytes(_make_sav(b"init23"))
                    clk = [2000]
                    tick = [100]

                    def _make_fs23(salt: str):
                        lr = factory(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
                        gg = lr.globals()
                        gg["CBR_R23_ROOT"] = str(root)
                        gg["CBR_R23_SALT"] = salt
                        gg["_py_clk23"] = lambda: clk[0]
                        gg["_py_tick23"] = lambda: tick[0]
                        gg["_py_mkd23"] = lambda p: (Path(str(p)).mkdir(parents=True, exist_ok=True), True)[-1]
                        gg["_py_de23"] = lambda p: Path(str(p)).is_dir()
                        gg["_py_fe23"] = lambda p: Path(str(p)).is_file()
                        gg["_py_ls23"] = lambda p: lr.table_from([x.name for x in sorted(Path(str(p)).iterdir()) if x.is_dir()]) if Path(str(p)).is_dir() else lr.table()
                        def _mv23(a, b):
                            try:
                                shutil.rmtree(str(b), ignore_errors=True)
                                shutil.move(str(a), str(b))
                                return True
                            except OSError:
                                return False
                        def _rmd23(p):
                            shutil.rmtree(str(p), ignore_errors=True)
                            return not Path(str(p)).exists()
                        def _rmf23(p):
                            Path(str(p)).unlink(missing_ok=True)
                            return not Path(str(p)).exists()
                        def _w23(p, c):
                            pp = Path(str(p)); pp.parent.mkdir(parents=True, exist_ok=True)
                            tmp = pp.with_name(pp.name + ".pytmp")
                            tmp.write_bytes(c.encode("utf-8") if isinstance(c, str) else bytes(c))
                            tmp.replace(pp)
                            return True
                        def _rb23(p):
                            pp = Path(str(p))
                            return pp.read_bytes() if pp.is_file() else None
                        gg["_py_mv23"] = _mv23
                        gg["_py_rmd23"] = _rmd23
                        gg["_py_rmf23"] = _rmf23
                        gg["_py_w23"] = _w23
                        gg["_py_rb23"] = _rb23
                        def _cp23(a, b):
                            ap, bp = Path(a), Path(b)
                            if not ap.is_dir(): return False
                            if bp.exists(): shutil.rmtree(bp)
                            shutil.copytree(ap, bp)
                            return True
                        gg["_py_cp23"] = _cp23
                        for fn in ("CBRIRN.lua", "CBRCRT.lua", "CBRRUN.lua", "CBRCHM.lua"):
                            lr.execute((LUA_DIR / fn).read_text(encoding="utf-8"))
                        irn = gg["CBRIRN"]
                        irn["_sessionSalt"] = salt
                        lr.execute("""
                        CBRCAP = { isEet = true, isSod = false, hasBg2Content = true, hasToBBalthazar = true,
                                   hasBalthazarGate = true, hasSodBridge = true, hasBaeloth = true,
                                   hasStaticStrictPotions330 = false, hasDragonsHook = true, hasEmotionHook = true,
                                   hasStrictPotionsHook = true, hasBackTravelHook = true, hasBaelothHook = true,
                                   hasXpCapsConfig = true, hasXpCapsPolicy = true }
                        CBRARN = { SetConfig = function() end }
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
                        CBRCHM._getWorldTick = function() return _py_tick23() end
                        CBRCHM._isSaveActive = function() return true end
                        CBRCHM._notify = function() end
                        worldScreen = { OnQuickSaveButtonClick = function() return true end }
                        optionsScreen = { SaveGame = function() end, LoadGame = function() end, QuitGame = function() end }
                        saveScreen = { SaveGame = function() end }
                        loadScreen = { LoadGame = function() end }
                        storeScreen = { OnRentRoomButtonClick = function() end }
                        startEngine = { OnContinueGame = function() end }
                        Infinity_PushMenu = function() end
                        CBRIRN._clockOverride = function() return _py_clk23() end
                        CBRIRN._profileRootOverride = CBR_R23_ROOT
                        CBRIRN._mkdirOverride = function(p) return _py_mkd23(p) end
                        CBRIRN._copyDirOverride = function(a, b) return _py_cp23(a, b) end
                        CBRIRN._dirExistsOverride = function(p) return _py_de23(p) end
                        CBRIRN._fileExistsOverride = function(p) return _py_fe23(p) end
                        CBRIRN._listDirOverride = function(p) return _py_ls23(p) end
                        CBRIRN._moveDirOverride = function(a, b) return _py_mv23(a, b) end
                        CBRIRN._removeDirOverride = function(p) return _py_rmd23(p) end
                        CBRIRN._removeFileOverride = function(p) return _py_rmf23(p) end
                        CBRIRN._writeOverride = function(p, c) return _py_w23(p, c) end
                        CBRIRN._readOverride = function(p) return _py_rb23(p) end
                        """)
                        return lr, irn, gg["CBRCRT"], gg["CBRCHM"], gg["CBRRUN"], gg

                    # P1 #2: wrapper missing m_id or reporting mismatched m_id (99 != 42) is unresolved;
                    # originalHero retains runId on export and manual cert is deferred.
                    lr_id, irn_id, crt_id, chm_id, _, gg_id = _make_fs23("r23-id")
                    lr_id.execute("""
                    _m_handlers = {}
                    EEex_Sprite_AddMarshalHandlers = function(k, m, u) _m_handlers[k] = {m=m, u=u} end
                    origHero = { m_id = 42 }
                    slotWrap = origHero
                    EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_characters = { get = function(_, i) return i == 0 and 42 or nil end } } } }
                    EEex_GameObject_Get = function(id) return id == 42 and slotWrap or nil end
                    """)
                    chm_id._RegisterMarshalHandler()
                    p_id = lr_id.table_from({"runId": "r23-run-42", "tier": 1, "world": 2, "ironman": 0, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules23(lr_id)})
                    chm_id["_state"]["profile"] = p_id
                    self.assertTrue(chm_id._isPlayer1Resolved())
                    # Wrapper missing m_id:
                    gg_id["slotWrap"] = lr_id.table_from({})
                    self.assertFalse(chm_id._isPlayer1Resolved())
                    exp_missing = gg_id["_m_handlers"]["CEBG_RunProfile"]["m"](gg_id["origHero"])
                    self.assertEqual("r23-run-42", exp_missing["runId"])
                    c_miss, e_miss = crt_id.EmitCampaign("SNAPSHOT", p_id, True)
                    self.assertIsNone(c_miss)
                    self.assertEqual("profile_unresolved", e_miss)
                    # Wrapper reporting mismatched m_id=99:
                    gg_id["slotWrap"] = lr_id.table_from({"m_id": 99})
                    self.assertFalse(chm_id._isPlayer1Resolved())
                    c_bad, e_bad = crt_id.EmitCampaign("SNAPSHOT", p_id, True)
                    self.assertIsNone(c_bad)
                    self.assertEqual("profile_unresolved", e_bad)
                    # Queued candidate retained and exported across missing m_id wrapper:
                    chm_id["_state"]["profile"] = None
                    chm_id["_state"]["knownPlayer1Id"] = None
                    chm_id["_state"]["knownPlayer1Sprite"] = None
                    chm_id["_state"]["marshalCandidates"] = lr_id.table_from([
                        lr_id.table_from({"sprite": gg_id["origHero"], "id": 42, "profile": p_id})
                    ])
                    gg_id["slotWrap"] = lr_id.table_from({})
                    exp_cand = gg_id["_m_handlers"]["CEBG_RunProfile"]["m"](gg_id["origHero"])
                    self.assertEqual("r23-run-42", exp_cand["runId"])

                    # P1 #3: incomplete interval-cur + interrupted checkpoint 3 rotation right before journal commit
                    # recovers cleanly, preserves interval-prev, and allows 3 subsequent checkpoints.
                    lr_rot, irn_rot, _, _, _, gg_rot = _make_fs23("r23-rot")
                    lr_rot.execute("CBRCHM._isPlayer1Resolved = function() return true end")
                    p_rot = lr_rot.table_from({"runId": "r23-rot-run", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules23(lr_rot)})
                    irn_rot.SyncOnLoad(p_rot)

                    def _ckpt23(irn, prof, wt, prev_tok: bytes, tag: bytes):
                        (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(wt, prev_tok))
                        (s1 / "BALDUR.SAV").write_bytes(_make_sav(tag))
                        self.assertTrue(irn.RequestCheckpoint(prof, "interval", 1, "BG2600"))
                        tok = str(prof["stagedCheckpointToken"])
                        (s1 / "BALDUR.GAM").write_bytes(_make_valid_gam(wt + 1, prev_tok + tok.encode("ascii")))
                        (s1 / "BALDUR.SAV").write_bytes(_make_sav(tag + b"b"))
                        tick[0] += 10
                        irn._pollPendingCheckpoint(prof, False)
                        return tok.encode("ascii")

                    t1 = _ckpt23(irn_rot, p_rot, 10, b"", b"c1")
                    t2 = _ckpt23(irn_rot, p_rot, 20, t1, b"c2")
                    self.assertEqual(2, p_rot["activeSnapshotSeq"])
                    broot = Path(irn_rot.GetRunBackupRoot("r23-rot-run"))
                    prev_gam_before = (broot / "interval-prev" / "BALDUR.GAM").read_bytes()
                    # Corrupt interval-cur by deleting BALDUR.SAV, then simulate crash right after staging promotion
                    # before journal commit by leaving .rot_txn.json + invalid .old directory and fresh Lua state.
                    (broot / "interval-cur" / "BALDUR.SAV").unlink()
                    old_dir = broot / "interval-cur.crash23.old"
                    shutil.copytree(broot / "interval-cur", old_dir)
                    (broot / ".rot_txn.json").write_text(json.dumps({
                        "schema": 2,
                        "runId": "r23-rot-run",
                        "prevSeq": 2,
                        "pendingSeq": 3,
                        "pendingToken": f"<CEBGTOK:r23-rot-run#3#999>",
                        "prevAllowedToken": t2.decode("ascii"),
                        "hadCur": True,
                        "curWasValid": False,
                        "curWasCommitted": False,
                        "origCurToken": "",
                        "origCurPrevToken": "",
                        "hadPrev": True,
                        "origPrevToken": t1.decode("ascii"),
                        "origPrevPrevToken": "",
                        "hadCh": False,
                        "origChToken": "",
                        "origChPrevToken": "",
                        "curOld": "interval-cur.crash23.old",
                        "prevOld": "interval-prev.crash23.old",
                        "chDst": "",
                        "chOld": "",
                        "curStaging": "interval-cur.crash23.staging",
                        "prevStaging": "",
                        "chStaging": "",
                    }), encoding="utf-8")
                    # Restart with checkpoint 2's committed token and confirm 3 subsequent checkpoints succeed.
                    lr_rot2, irn_rot2, _, _, _, _ = _make_fs23("r23-rot2")
                    lr_rot2.execute("CBRCHM._isPlayer1Resolved = function() return true end")
                    p_rot2 = lr_rot2.table_from({
                        "runId": "r23-rot-run", "tier": 1, "world": 2, "ironman": 1,
                        "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0,
                        "activeSnapshotSeq": 2, "committedCheckpointToken": t2.decode("ascii"),
                        "rules": _gold_rules23(lr_rot2),
                    })
                    irn_rot2.SyncOnLoad(p_rot2)
                    self.assertEqual(prev_gam_before, (broot / "interval-prev" / "BALDUR.GAM").read_bytes())
                    clk[0] += 60
                    t3 = _ckpt23(irn_rot2, p_rot2, 30, t2, b"c3")
                    self.assertEqual(3, p_rot2["activeSnapshotSeq"])
                    self.assertFalse((broot / ".rot_txn.json").exists())
                    self.assertFalse(old_dir.exists())
                    clk[0] += 60
                    t4 = _ckpt23(irn_rot2, p_rot2, 40, t3, b"c4")
                    self.assertEqual(4, p_rot2["activeSnapshotSeq"])
                    clk[0] += 60
                    _ckpt23(irn_rot2, p_rot2, 50, t4, b"c5")
                    self.assertEqual(5, p_rot2["activeSnapshotSeq"])

                    # P2 #1: interrupted BG1 marker cleanup on earlier save (ENDOFBG1=0) does NOT mint BG1 cert.
                    lr_m, irn_m, crt_m, chm_m, _, gg_m = _make_fs23("r23-bg1")
                    pm = lr_m.table_from({"runId": "r23-bg1-run", "tier": 1, "world": 2, "ironman": 1, "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0, "activeSnapshotSeq": 0, "rules": _gold_rules23(lr_m), "emittedCampaigns": lr_m.table()})
                    chm_m["_state"]["profile"] = pm
                    irn_m.SyncOnLoad(pm)
                    cdir = Path(crt_m.GetCertificatesDir())
                    cdir.mkdir(parents=True, exist_ok=True)
                    bg1_txn = cdir / "r23-bg1-run-BG1.cert_txn.json"
                    bg1_html = cdir / "r23-bg1-run-BG1.html"
                    bg1_json = cdir / "r23-bg1-run-BG1.json"
                    bg1_txn.write_text(json.dumps({
                        "runId": "r23-bg1-run", "campaign": "BG1",
                        "hadPrevHtml": False, "prevHtml": "", "hadPrevJson": False, "prevJson": "",
                        "nextHtml": "<!DOCTYPE html><html>partial</html>", "nextJson": "{\"runId\":\"r23-bg1-run\"}",
                    }), encoding="utf-8")
                    bg1_html.write_text("<!DOCTYPE html><html>partial</html>", encoding="utf-8")
                    lr_m.execute("""
                    EEex_GameState_GetGlobalInt = function(k) return 0 end
                    EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_characters = { get = function(_, i) return i == 0 and 42 or nil end } } } }
                    EEex_GameObject_Get = function(i) return i == 42 and { m_id = 42 } or nil end
                    """)
                    crt_m.CheckMilestones(pm)
                    self.assertFalse(bg1_txn.exists())
                    self.assertFalse(bg1_html.exists())
                    self.assertFalse(bg1_json.exists())
                    self.assertIsNone(pm["emittedCampaigns"]["BG1"])

                    # P2 #2: throwing Infinity_DoFile("CBRIRN") refuses Ironman instead of silently accepting it.
                    lr_b = factory(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
                    gb = lr_b.globals()
                    gb["EEex_Active"] = True
                    def _dofile_throw(name):
                        if name == "CBRIRN":
                            raise RuntimeError("boom cbrirn")
                        lr_b.execute((LUA_DIR / f"{name}.lua").read_text(encoding="utf-8"))
                    gb["_py_dofile_throw"] = _dofile_throw
                    lr_b.execute("Infinity_DoFile = function(name) return _py_dofile_throw(name) end")
                    lr_b.execute((LUA_DIR / "M_CBRCHM.lua").read_text(encoding="utf-8"))
                    self.assertIsNone(gb["CBRIRN"])
                    self.assertIn("boom cbrirn", str(gb["CBRCHM"]["ironmanRefused"]))
                    self.assertFalse(gb["CBRCHM"].IsIronmanSubsystemAvailable())
                    self.assertFalse(gb["CBRRUN"].IsIronmanAvailable())
                    self.assertFalse(gb["CBRRUN"].ToggleIronman())
                    p_ref = gb["CBRCHM"].ApplyPendingRunSelection(lr_b.table_from({"tier": 1, "world": 2, "ironman": 1, "rules": _gold_rules23(lr_b)}))
                    self.assertEqual(0, p_ref["ironman"])
                    self.assertIsNotNone(p_ref["ironmanRefused"])

                    # P2 #8 (Lua) & P2 #10 (Lua): applicability stays independent of gate failure, and HOOK_ACTIVE=false fails provider checks.
                    gb_chm = lr_b.globals()["CBRCHM"]
                    gb_chm["CBRCAP"] = None
                    gb["CBRCAP"] = lr_b.table_from({
                        "isEet": False, "hasBg2Content": True, "hasToBBalthazar": True,
                        "hasBalthazarGate": False, "hasStaticStrictPotions330": False,
                    })
                    self.assertTrue(gb_chm.IsRuleApplicable("BlockBalthazarBargain"))
                    self.assertFalse(gb_chm.IsRuleProviderAvailable("BlockBalthazarBargain"))
                    p_balth = lr_b.table_from({"tier": 1, "rules": _gold_rules23(lr_b)})
                    self.assertEqual(3, gb_chm.ReconcileProfileTier(p_balth))
                    p_balth_s = lr_b.table_from({"tier": 2, "rules": _gold_rules23(lr_b)})
                    self.assertEqual(3, gb_chm.ReconcileProfileTier(p_balth_s))
                    gb["CBREMO"] = lr_b.table_from({"HOOK_ACTIVE": False})
                    gb["CBRPGU"] = lr_b.table_from({"HOOK_ACTIVE": False})
                    self.assertFalse(gb_chm.IsRuleProviderAvailable("EmotionNoStack"))
                    self.assertFalse(gb_chm.IsRuleProviderAvailable("StrictPotions"))

                    # Round 24 P1 #1: reverse wrapper ordering (p1 resolved to 42 first, then ID-less importWrap unmarshals).
                    lr_rev = factory(unpack_returned_tuples=True, attribute_handlers=(_safe_getattr, setattr))
                    gr = lr_rev.globals()
                    gr["EEex_Active"] = True
                    gr["CBRCAP"] = lr_rev.table_from({"isEet": False, "hasBg2Content": True, "hasToBBalthazar": True, "hasBalthazarGate": True, "hasStaticStrictPotions330": False})
                    lr_rev.execute("""
                    saved_m, saved_u = nil, nil
                    EEex_Sprite_AddMarshalHandlers = function(_, m, u) saved_m = m; saved_u = u end
                    p1_live = { m_id = 42 }
                    import_wrap = { m_id = nil }
                    EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = {
                        m_characters = { get = function(_, i) return i == 0 and 42 or nil end },
                        m_party = { get = function(_, i) return i == 0 and 42 or nil end },
                    } } }
                    EEex_GameObject_Get = function(i) return i == 42 and p1_live or nil end
                    EEex_Sprite_GetInPortrait = function(i) return i == 0 and p1_live or nil end
                    local gs = {}
                    EEex_GameState_GetGlobalInt = function(k) return gs[k] or 0 end
                    EEex_GameState_SetGlobalInt = function(k, v) gs[k] = v end
                    """)
                    lr_rev.execute((LUA_DIR / "CBRCHM.lua").read_text(encoding="utf-8"))
                    gr["CBRCHM"]._RegisterMarshalHandler()
                    gr["saved_u"](gr["import_wrap"], lr_rev.table_from({"v": 1, "runId": "orig-rev-42", "tier": 1, "world": 2, "ironman": 0, "rules": _gold_rules23(lr_rev)}))
                    self.assertEqual(1, len(gr["CBRCHM"]["_state"]["marshalCandidates"]))
                    # Intervening save via authoritative p1_live preserves pending payload.
                    mid_exp = gr["saved_m"](gr["p1_live"])
                    self.assertEqual("orig-rev-42", mid_exp["runId"])
                    # Sync before ID resolves must not mint a replacement runId.
                    gr["CBRCHM"]._syncSaveGlobals(True)
                    self.assertIsNone(gr["CBRCHM"]["_state"]["profile"])
                    # Once import_wrap.m_id populates to 42, sync resolves and keeps original runId.
                    gr["import_wrap"]["m_id"] = 42
                    gr["CBRCHM"]._syncSaveGlobals(True)
                    self.assertEqual("orig-rev-42", gr["CBRCHM"]["_state"]["profile"]["runId"])

                    # Round 24 P3 #1: repeated OnTick calls with unavailable CBRIRN print refusal at most once.
                    prints_r24 = []
                    gr_p = lr_rev.globals()
                    gr_p["_py_print_r24"] = lambda msg: prints_r24.append(str(msg))
                    gr_p["CBRIRN"] = None
                    gr_p["CBRCHM"]["ironmanRefused"] = None
                    gr_p["CBRCHM"]["_ironmanRefusalLogged"] = None
                    lr_rev.execute("print = function(...) _py_print_r24(table.concat({...}, ' ')) end")
                    for _ in range(10):
                        gr_p["CBRCHM"].OnTick()
                    refusal_prints = [m for m in prints_r24 if "Ironman refused:" in m]
                    self.assertEqual(1, len(refusal_prints))

                    # Round 24 P1 #3: damaged interval-prev and damaged chapter-01 survive interrupted checkpoint 3 without blocking future checkpoints.
                    for dmg_label in ("interval-prev", "chapter-01"):
                        lr_d, irn_d, _, _, _, _ = _make_fs23(f"r24-{dmg_label}")
                        lr_d.execute("CBRCHM._isPlayer1Resolved = function() return true end")
                        pd = lr_d.table_from({
                            "runId": f"r24-{dmg_label}-run", "tier": 1, "world": 2, "ironman": 1,
                            "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0,
                            "activeSnapshotSeq": 0, "rules": _gold_rules23(lr_d),
                        })
                        irn_d.SyncOnLoad(pd)
                        clk[0] += 60
                        td1 = _ckpt23(irn_d, pd, 10, b"", b"d1")
                        clk[0] += 60
                        td2 = _ckpt23(irn_d, pd, 20, td1, b"d2")
                        broot_d = Path(irn_d.GetRunBackupRoot(pd["runId"]))
                        if dmg_label == "interval-prev":
                            (broot_d / "interval-prev" / "BALDUR.SAV").unlink()
                            prev_old = broot_d / "interval-prev.crash24.old"
                            prev_old.mkdir(parents=True, exist_ok=True)
                            (prev_old / "BALDUR.GAM").write_bytes((broot_d / "interval-prev" / "BALDUR.GAM").read_bytes())
                            txn_d = {
                                "schema": 2, "runId": pd["runId"], "prevSeq": 2, "pendingSeq": 3,
                                "pendingToken": f"<CEBGTOK:{pd['runId']}#3#30>", "prevAllowedToken": td2.decode("ascii"),
                                "hadCur": True, "curWasValid": True, "curWasCommitted": True,
                                "origCurToken": td2.decode("ascii"), "origCurPrevToken": td1.decode("ascii"),
                                "hadPrev": True, "prevWasValid": False, "origPrevToken": "", "origPrevPrevToken": "",
                                "hadCh": False, "chWasValid": False, "origChToken": "", "origChPrevToken": "",
                                "curOld": "", "prevOld": "interval-prev.crash24.old", "chDst": "", "chOld": "",
                                "curStaging": "", "prevStaging": "", "chStaging": "",
                            }
                        else:
                            (broot_d / "chapter-01" / "BALDUR.SAV").unlink()
                            ch_old = broot_d / "chapter-01.crash24.old"
                            ch_old.mkdir(parents=True, exist_ok=True)
                            (ch_old / "BALDUR.GAM").write_bytes((broot_d / "chapter-01" / "BALDUR.GAM").read_bytes())
                            txn_d = {
                                "schema": 2, "runId": pd["runId"], "prevSeq": 2, "pendingSeq": 3,
                                "pendingToken": f"<CEBGTOK:{pd['runId']}#3#30>", "prevAllowedToken": td2.decode("ascii"),
                                "hadCur": True, "curWasValid": True, "curWasCommitted": True,
                                "origCurToken": td2.decode("ascii"), "origCurPrevToken": td1.decode("ascii"),
                                "hadPrev": True, "prevWasValid": True, "origPrevToken": td1.decode("ascii"), "origPrevPrevToken": "",
                                "hadCh": True, "chWasValid": False, "origChToken": "", "origChPrevToken": "",
                                "curOld": "", "prevOld": "", "chDst": "chapter-01", "chOld": "chapter-01.crash24.old",
                                "curStaging": "", "prevStaging": "", "chStaging": "",
                            }
                        (broot_d / ".rot_txn.json").write_text(json.dumps(txn_d), encoding="utf-8")
                        lr_d2, irn_d2, _, _, _, _ = _make_fs23(f"r24-{dmg_label}-2")
                        lr_d2.execute("CBRCHM._isPlayer1Resolved = function() return true end")
                        pd2 = lr_d2.table_from({
                            "runId": pd["runId"], "tier": 1, "world": 2, "ironman": 1,
                            "deaths": 0, "emergencyReloads": 0, "consoleInterventions": 0,
                            "activeSnapshotSeq": 2, "committedCheckpointToken": td2.decode("ascii"),
                            "rules": _gold_rules23(lr_d2),
                        })
                        irn_d2.SyncOnLoad(pd2)
                        clk[0] += 60
                        td3 = _ckpt23(irn_d2, pd2, 30, td2, b"d3")
                        self.assertEqual(3, pd2["activeSnapshotSeq"])
                        self.assertFalse((broot_d / ".rot_txn.json").exists())
                        clk[0] += 60
                        td4 = _ckpt23(irn_d2, pd2, 40, td3, b"d4")
                        self.assertEqual(4, pd2["activeSnapshotSeq"])
                        clk[0] += 60
                        _ckpt23(irn_d2, pd2, 50, td4, b"d5")
                        self.assertEqual(5, pd2["activeSnapshotSeq"])

    def test_ui_menus_native_bounds_no_middledot_and_custom_stack(self):
        import re as _re
        lua_dir = Path(__file__).resolve().parent.parent / "chriz-bg-rebalance" / "lua"
        # BG2:EE bitmap fonts lack U+00B7 (renders as empty box []).
        for p in sorted(list(lua_dir.glob("*.lua")) + list(lua_dir.glob("*.menu"))):
            text = p.read_text(encoding="utf-8")
            self.assertNotIn("\u00b7", text, f"Unsupported U+00B7 middle-dot found in {p.name}")

        limits = {
            ("mosaic", "GUIERR6"): (657, 234),
            ("mosaic", "GUIERR7"): (900, 234),
            ("mosaic", "GUICREDT"): (1024, 768),
            ("bam", "GUIOSTCL"): (304, 48),
            ("bam", "GUIOSTUL"): (240, 48),
            ("bam", "GUIOSTUR"): (240, 48),
        }
        for name in ("CBRRUN.menu", "CBRCRT.menu"):
            src = (lua_dir / name).read_text(encoding="utf-8")
            for block in _re.finditer(r"\{([^{}]+)\}", src):
                body = block.group(1)
                area_m = _re.search(r"\barea\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)", body)
                if not area_m:
                    continue
                _, _, w, h = (int(x) for x in area_m.groups())
                for kind in ("mosaic", "bam"):
                    asset_m = _re.search(rf"\b{kind}\s+['\"]?([A-Za-z0-9_]+)['\"]?", body)
                    if asset_m:
                        asset = asset_m.group(1).upper()
                        key = (kind, asset)
                        if key in limits:
                            max_w, max_h = limits[key]
                            if asset == "GUICREDT":
                                self.assertEqual((1024, 768), (w, h), f"{name}: {asset} must be 1024x768, got {w}x{h}")
                            else:
                                self.assertLessEqual(w, max_w, f"{name}: {asset} width {w} > {max_w}")
                                self.assertLessEqual(h, max_h, f"{name}: {asset} height {h} > {max_h}")

        # OpenCustomMenu pops CBRRUN_MENU to avoid bleed-through; BackFromCustomMenu restores it.
        env = _make_runtime()
        run = env["run"]
        run.OpenMainMenu()
        self.assertIn("CBRRUN_MENU", env["menu_stack"])
        run.ToggleIronman()
        self.assertEqual(1, run["_state"]["ironman"])
        run.OpenCustomMenu()
        self.assertNotIn("CBRRUN_MENU", env["menu_stack"])
        self.assertIn("CBRRUN_CUSTOM_MENU", env["menu_stack"])
        run.BackFromCustomMenu()
        self.assertNotIn("CBRRUN_CUSTOM_MENU", env["menu_stack"])
        self.assertIn("CBRRUN_MENU", env["menu_stack"])
        self.assertEqual(1, run["_state"]["ironman"])
        # CloseCustomMenu stays non-reopening (used by ConfirmCustomRun / CancelRunSelection).
        run.OpenCustomMenu()
        run.CloseCustomMenu()
        self.assertNotIn("CBRRUN_CUSTOM_MENU", env["menu_stack"])
        self.assertNotIn("CBRRUN_MENU", env["menu_stack"])
        # ROUNDBUT frames and nil-safe CBRCRT.GetModalBody().
        self.assertEqual(2, run.GetIronmanToggleFrame())
        self.assertEqual(2, run.GetCustomCirToggleFrame())
        self.assertEqual(0, run.GetDoubleDamageToggleFrame())
        run.ToggleDoubleDamage()
        self.assertEqual(2, run.GetDoubleDamageToggleFrame())
        crt = env["crt"]
        env["lua"].execute('CBRCRT._state.lastCert = { title = "Gold", campaignLabel = "BG1" }')
        body = str(crt.GetModalBody())
        self.assertIn("Charname", body)
        self.assertIn("Deaths: 0", body)


if __name__ == "__main__":
    unittest.main()
