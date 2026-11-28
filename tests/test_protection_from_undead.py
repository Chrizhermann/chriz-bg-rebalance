"""Real WeiDU + lupa tests for Component 227 (Protection from Undead 3-Stage HD + Scarcity)."""
from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from lupa import LuaRuntime

from tests.ie_formats import ItmFile, SplAbility, SplEffect, SplFile
from tests.test_challenge_arrows_scarcity import _are, _are_items, _cre, _cre_items
from tests.test_cloud_forms import Game, ROOT
from tests.test_emotion_hope_courage_installer import _store, _store_entries
from tests.test_improved_haste_gaps import _itm_ab
from tests.test_release_components import run_public


LUA_DIR = ROOT / "chriz-bg-rebalance/lua"

IDS_SPLSTATE = "IDS V1.0\n101 SCROLL_OF_PROTECTION_FROM_UNDEAD\n"
IDS_SPECIFIC = "IDS V1.0\n0 NORMAL\n70 SKELETAL_WARRIOR\n"


def _undead_cre(hd: int, *, spec: int = 0, gen: int = 4, ea: int = 255, cls: int = 255, l2: int = 0, l3: int = 0, flags: int = 0, items=()):
    raw = bytearray(_cre(list(items), ea=ea))
    struct.pack_into("<I", raw, 0x10, flags)
    raw[0x234] = hd
    raw[0x235] = l2
    raw[0x236] = l3
    raw[0x271] = gen
    raw[0x273] = cls
    raw[0x274] = spec
    return bytes(raw)


def _scroll_scrl09():
    hdr = bytearray(0x72)
    struct.pack_into("<H", hdr, 0x1c, 11)  # Scroll
    return ItmFile(
        abilities=(_itm_ab(target=1, projectile=1, effects=(
            SplEffect(opcode=146, target=2, parameter1=15, timing=1, resource="DW#PROUN"),
            SplEffect(opcode=141, target=2, parameter2=14, timing=1),
            SplEffect(opcode=174, target=2, timing=1, resource="EFF_M02"),
        )),),
        header_raw=bytes(hdr),
    ).to_bytes()


class _IdsMap:
    def __init__(self, data=()):
        self._data = dict(data)

    def get(self, *args):
        idx = args[-1] if args else 0
        return self._data.get(idx, 0)


def _parse_ids_map(text: str) -> dict[str, int]:
    out = {}
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[0].lstrip("-").isdigit():
            out[parts[1].upper()] = int(parts[0])
    return out


class ProtectionFromUndeadTests(unittest.TestCase):
    def _game(self, resources):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-pu-")
        self.addCleanup(tmp.cleanup)
        g = Game(Path(tmp.name), resources, public=True)
        (g.root / "WeiDU.log").write_text("")
        return g

    def _base_resources(self):
        return {
            "SPELL.IDS": b"IDS V1.0\n",
            "SPLSTATE.IDS": IDS_SPLSTATE.encode("ascii"),
            "SPECIFIC.IDS": IDS_SPECIFIC.encode("ascii"),
            "TRIGGER.IDS": b"IDS V1.0\n0x4001 True()\n",
            "ACTION.IDS": b"IDS V1.0\n82 CreateItem(S:ResRef*,I:Usage1*,I:Usage2*,I:Usage3*)\n",
            "OBJECT.IDS": b"IDS V1.0\n0 Nothing\n",
            "DW#PROUN.SPL": SplFile(
                abilities=(SplAbility(required_level=1, target=1, projectile=1, effects=(
                    SplEffect(opcode=100, target=2, parameter1=4, parameter2=3, duration=600),
                )),),
                header_raw=(lambda b: (b.__setitem__(0x27, 31), bytes(b))[1])(bytearray(b"SPL V1  " + b"\0" * 0x6a)),
            ).to_bytes(),
            "SCRL09.ITM": _scroll_scrl09(),
            # Undead creatures across HD bands, SPECIFIC values & BioWare level2=30 garbage
            "ZOMBIE01.CRE": _undead_cre(2, l2=30, l3=1, cls=255, spec=0),
            "SKELWA02.CRE": _undead_cre(9, l2=30, l3=1, cls=135, spec=0),
            "BDLITLA.CRE": _undead_cre(9, l2=11, l3=0, cls=13, flags=0x2, spec=0),
            "DW#MULSK.CRE": _undead_cre(5, spec=70),
            "MUMMY01.CRE": _undead_cre(7, spec=0),
            "DW#DIASK.CRE": _undead_cre(9, spec=70),
            "LICH01.CRE": _undead_cre(29, spec=99),
            "GRTMMY.CRE": _undead_cre(14, spec=0),
            # Inventory scarcity
            "DRIENN.CRE": _undead_cre(1, gen=1, ea=128, items=[("SCRL09", 1, 0)]),
            "NAAMAN.CRE": _undead_cre(12, gen=1, ea=255, items=[("SCRL09", 1, 0)]),
            "KULTIST.CRE": _undead_cre(10, gen=1, ea=255, items=[("SCRL09", 1, 0)]),
            "SHOP08.STO": _store((
                ("SCRL09", struct.pack("<HHHIII", 0, 0, 0, 0, 5, 1)[:12] + struct.pack("<II", 5, 1)),
                ("POTN08", b"\x00" * 20),
            )),
            "TEMPLE01.STO": _store((
                ("SCRL09", b"\x00" * 20),
                ("POTN08", b"\x01" * 20),
            )),
            "OH4210.ARE": _are([("SCRL09", 3)]),
            "OH7000.ARE": _are([("SCRL09", 0)]),
            "BG0603.ARE": _are([("SCRL09", 1)]),
            "AR0800.ARE": _are([("SCRL09", 1)]),
            "FL26T1.BCS": (
                b'SC\nCR\nCO\nTR\n16385 0 0 0 0 "" "" OB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\nTR\nCO\nRS\nRE\n100AC\n'
                b'82OB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\nOB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\n'
                b'OB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\n'
                b'1 0 0 0 0"scrl09" "" AC\nRE\nRS\nCR\nSC\n'
            ),
        }

    def test_weidu_install_tiers_scarcity_and_uninstall(self):
        g = self._game(self._base_resources())
        code, out = run_public(g, 227)
        self.assertEqual(0, code, out)
        self.assertIn("SUCCESSFULLY INSTALLED", out)
        self.assertNotIn("INSTALLED WITH WARNINGS", out)

        snap = g.snapshot()
        splstates = _parse_ids_map(snap["SPLSTATE.IDS"].decode("ascii"))
        specifics = _parse_ids_map(snap["SPECIFIC.IDS"].decode("ascii"))
        self.assertIn("CBR_PROT_UNDEAD", splstates)
        self.assertIn("CBR_UNDEAD_LOW", specifics)
        self.assertIn("CBR_UNDEAD_MID", specifics)
        low_id = specifics["CBR_UNDEAD_LOW"]
        mid_id = specifics["CBR_UNDEAD_MID"]
        prot_state = splstates["CBR_PROT_UNDEAD"]

        # Undead tagging preserves non-zero SPECIFIC while ignoring single-class level2=30 garbage
        self.assertEqual(low_id, snap["ZOMBIE01.CRE"][0x274])
        self.assertEqual(mid_id, snap["SKELWA02.CRE"][0x274])
        self.assertEqual(0, snap["BDLITLA.CRE"][0x274])  # real multiclass 9/11 -> 11 HD Stage 3
        self.assertEqual(70, snap["DW#MULSK.CRE"][0x274])
        self.assertEqual(mid_id, snap["MUMMY01.CRE"][0x274])
        self.assertEqual(70, snap["DW#DIASK.CRE"][0x274])
        self.assertEqual(0, snap["GRTMMY.CRE"][0x274])
        self.assertEqual(99, snap["LICH01.CRE"][0x274])

        # Ward spell structure (DW#PROUN updated + CBRPROUN created, sectype preserved)
        ward = SplFile.from_bytes(snap["DW#PROUN.SPL"])
        self.assertEqual(31, ward.header_raw[0x27])
        fxs = ward.abilities[0].effects
        self.assertTrue(any(e.opcode == 100 and e.parameter1 == low_id and e.parameter2 == 6 for e in fxs))
        self.assertTrue(any(e.opcode == 219 and e.parameter1 == 4 and e.parameter2 == 3 for e in fxs))
        self.assertEqual(2, sum(1 for e in fxs if e.opcode == 219 and e.parameter1 == mid_id and e.parameter2 == 6))
        self.assertTrue(any(e.opcode == 403 and e.resource == "CBRPU403" for e in fxs))
        self.assertTrue(any(e.opcode == 328 and e.parameter2 == prot_state and e.special == 1 for e in fxs))

        scrl = ItmFile.from_bytes(snap["SCRL09.ITM"])
        self.assertTrue(any(e.opcode == 146 and e.resource == "DW#PROUN" for e in scrl.abilities[0].effects))
        self.assertFalse(any(e.opcode == 100 for e in scrl.abilities[0].effects))

        # Store scarcity: SHOP08 keeps 1 finite copy (inf=0), TEMPLE01 loses SCRL09
        def _sto_rows(raw):
            return [
                (r[:8].split(b"\0", 1)[0].decode("ascii").upper(), *struct.unpack_from("<II", r, 20))
                for r in _store_entries(raw)
            ]

        shop08 = _sto_rows(snap["SHOP08.STO"])
        scrl_shop = [row for row in shop08 if row[0] == "SCRL09"]
        self.assertEqual([("SCRL09", 1, 0)], scrl_shop)
        self.assertNotIn("SCRL09", [r[0] for r in _sto_rows(snap["TEMPLE01.STO"])])

        # Area scarcity: OH4210 & OH7000 keep qty=1; BG0603 & AR0800 -> POTN08
        self.assertEqual([("SCRL09", 1)], _are_items(snap["OH4210.ARE"]))
        self.assertEqual([("SCRL09", 1)], _are_items(snap["OH7000.ARE"]))
        self.assertEqual([("POTN08", 1)], _are_items(snap["BG0603.ARE"]))
        self.assertEqual([("POTN08", 1)], _are_items(snap["AR0800.ARE"]))

        # CRE scarcity: DRIENN kept, NAAMAN -> POTN08, KULTIST flagged 0x0a
        self.assertEqual([("SCRL09", 1, 0)], _cre_items(snap["DRIENN.CRE"]))
        self.assertEqual([("POTN08", 1, 0)], _cre_items(snap["NAAMAN.CRE"]))
        self.assertEqual(0x0a, _cre_items(snap["KULTIST.CRE"])[0][2] & 0x0a)

        # CIR fl26t1.bcs replaced SCRL09 -> POTN08
        self.assertNotIn(b"scrl09", snap["FL26T1.BCS"].lower())
        self.assertIn(b"POTN08", snap["FL26T1.BCS"])

        # Lua files installed
        self.assertIn("CBRPU.LUA", snap)
        self.assertIn("M_CBRPU.LUA", snap)

        # Clean uninstall
        code_u, out_u = run_public(g, 227, uninstall=True)
        self.assertEqual(0, code_u, out_u)
        self.assertNotIn("CBRPU.LUA", g.snapshot())

    def test_works_without_scs_dw_proun_too(self):
        res = self._base_resources()
        res.pop("DW#PROUN.SPL")
        g = self._game(res)
        code, out = run_public(g, 227)
        self.assertEqual(0, code, out)
        self.assertNotIn("INSTALLED WITH WARNINGS", out)
        snap = g.snapshot()
        scrl = ItmFile.from_bytes(snap["SCRL09.ITM"])
        self.assertTrue(any(e.opcode == 146 and e.resource == "CBRPROUN" for e in scrl.abilities[0].effects))
        self.assertIn("CBRPROUN.SPL", snap)
        self.assertNotIn("DW#PROUN.SPL", snap)

    def test_lupa_runtime_3_stage_behavior(self):
        lua = LuaRuntime(unpack_returned_tuples=True)
        objs = {}
        cleared = []

        class _Sprite:
            def __init__(self, sid, gen, hd, warded=False, cls=255, l2=0, l3=0, flags=0):
                self.m_id = sid
                class _AI:
                    def __init__(self, g, c):
                        self.m_General = g
                        self.m_Class = c
                class _Base:
                    def __init__(self, f):
                        self.m_flags = f
                class _Stats:
                    def __init__(self, lvl, lv2, lv3, w):
                        self.m_nLevel1 = lvl
                        self.m_nLevel2 = lv2
                        self.m_nLevel3 = lv3
                        word = 244 // 32
                        self.m_spellStates = _IdsMap({word: (1 << (244 % 32)) if w else 0})
                self.m_typeAI = _AI(gen, cls)
                self.m_baseStats = _Base(flags)
                self.m_derivedStats = _Stats(hd, l2, l3, warded)

        class _Effect:
            def __init__(self, op, src_id, amt=0, dice=0, sides=0, save=0, smod=0, flags=0):
                self.m_effectId = op
                self.m_sourceId = src_id
                self.m_effectAmount = amt
                self.m_numDice = dice
                self.m_diceSize = sides
                self.m_savingThrow = save
                self.m_saveMod = smod
                self.m_dWFlags = flags

        class _Action:
            def __init__(self, aid, target_id):
                self.m_actionID = aid
                self.m_targetID = target_id

        lua.globals().EEex_GameObject_Get = lambda sid: objs.get(sid)
        lua.globals().EEex_Action_QueueResponseStringOnAIBase = lambda cmd, sp: cleared.append((cmd, sp.m_id))
        lua.execute((LUA_DIR / "CBRPU.lua").read_text(encoding="utf-8"))
        lua.globals().CBRPU.PROT_STATE = 244

        warded = _Sprite(1, 1, 12, warded=True)
        low_u = _Sprite(2, 4, 5)     # 5 HD (even with non-zero SPECIFIC!)
        mid_u = _Sprite(3, 4, 9)     # 9 HD (Skeletal Warrior / Fledgling Vampire tier)
        high_u = _Sprite(4, 4, 25)   # 25 HD (Bodhi / Lich tier)
        human = _Sprite(5, 1, 12)    # Humanoid mage
        for s in (warded, low_u, mid_u, high_u, human):
            objs[s.m_id] = s

        cbrpu403 = lua.globals().CBRPU403
        on_action = lua.globals().CBRPU.OnActionStarted

        # <= 6 HD: blocks every effect and cancels targeting actions
        self.assertTrue(cbrpu403(None, _Effect(12, 2, amt=10), warded))
        self.assertTrue(on_action(low_u, _Action(98, 1)))
        self.assertEqual([("ClearActions(Myself)", 2)], cleared)

        # 7-10 HD: blocks op216, +4 saveMod, 40% damage reduction, allows attacks
        drain = _Effect(216, 3, amt=2)
        self.assertTrue(cbrpu403(None, drain, warded))
        dmg_mid = _Effect(12, 3, amt=20, dice=1, sides=10, save=1, smod=0)
        self.assertFalse(cbrpu403(None, dmg_mid, warded))
        self.assertEqual(4, dmg_mid.m_saveMod)
        self.assertEqual(12, dmg_mid.m_effectAmount)
        self.assertEqual(6, dmg_mid.m_diceSize)
        self.assertFalse(on_action(mid_u, _Action(98, 1)))

        # 11+ HD: does NOT block op216, +2 saveMod, 15% damage reduction
        drain_hi = _Effect(216, 4, amt=2)
        self.assertFalse(cbrpu403(None, drain_hi, warded))
        dmg_hi = _Effect(12, 4, amt=20, save=1, smod=-2)
        self.assertFalse(cbrpu403(None, dmg_hi, warded))
        self.assertEqual(0, dmg_hi.m_saveMod)
        self.assertEqual(17, dmg_hi.m_effectAmount)

        # Non-undead completely unaffected
        dmg_human = _Effect(12, 5, amt=20, save=1, smod=0)
        self.assertFalse(cbrpu403(None, dmg_human, warded))
        self.assertEqual(20, dmg_human.m_effectAmount)
        self.assertEqual(0, dmg_human.m_saveMod)

        # Single-class BioWare level2=30 garbage must NOT inflate HD, whereas genuine multiclass/dual-class does
        get_hd = lua.globals().CBRPU.GetHitDice
        self.assertEqual(2, get_hd(_Sprite(6, 4, 2, cls=255, l2=30, l3=1)))
        self.assertEqual(9, get_hd(_Sprite(7, 4, 9, cls=135, l2=30, l3=1)))
        self.assertEqual(11, get_hd(_Sprite(8, 4, 9, cls=13, l2=11, l3=0)))
        self.assertEqual(11, get_hd(_Sprite(9, 4, 5, cls=2, l2=11, l3=0, flags=0x8)))


if __name__ == "__main__":
    unittest.main()
