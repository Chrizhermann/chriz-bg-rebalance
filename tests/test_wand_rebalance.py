"""Real WeiDU + lupa tests for Component 225 (Wand Rebalance & CBRWND store anti-recharge)."""
from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from lupa import LuaRuntime

from tests.ie_formats import ItmAbility, ItmFile, SplAbility, SplEffect, SplFile
from tests.test_challenge_arrows_scarcity import _are, _are_items, _cre, _cre_items
from tests.test_cloud_forms import Game, ROOT
from tests.test_emotion_hope_courage_installer import _store, _store_entries
from tests.test_improved_haste_gaps import _itm_ab
from tests.test_release_components import run_public


LUA_DIR = ROOT / "chriz-bg-rebalance/lua"


def _sto_wand_rows(data: bytes) -> list[tuple[str, int, int, int, int, int]]:
    rows = []
    for e in _store_entries(data):
        res = e[:8].split(b"\0", 1)[0].decode("ascii").upper()
        c1, c2, c3 = struct.unpack_from("<HHH", e, 10)
        stk, inf = struct.unpack_from("<II", e, 20)
        rows.append((res, c1, c2, c3, stk, inf))
    return rows


def _wand_itm(abilities, *, usability=0x20625e80, price=9000):
    hdr = bytearray(0x72)
    struct.pack_into("<H", hdr, 0x1c, 35)
    struct.pack_into("<I", hdr, 0x1e, usability)
    struct.pack_into("<I", hdr, 0x34, price)
    return ItmFile(abilities=tuple(abilities), header_raw=bytes(hdr)).to_bytes()


def _wand_ab(*, target=4, speed=0, charges=50, depletion=1, projectile=1, icon="", effects=()):
    raw = bytearray(56)
    raw[0] = 3
    raw[2] = 3
    raw[12] = target
    struct.pack_into("<HH", raw, 0x12, speed, 0)
    struct.pack_into("<HH", raw, 0x22, charges, depletion)
    struct.pack_into("<H", raw, 0x2a, projectile)
    return ItmAbility(effects=tuple(effects), icon=icon, raw=bytes(raw))


class WandRebalanceTests(unittest.TestCase):
    def _game(self, resources):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-wand-reb-")
        self.addCleanup(tmp.cleanup)
        g = Game(Path(tmp.name), resources, public=True)
        (g.root / "WeiDU.log").write_text("")
        return g

    def _base_resources(self, *, sr_summons=True, include_bcs=False):
        res = {
            "SPELL.IDS": (
                b"IDS V1.0\n"
                b"2107 WIZARD_FRIENDS\n"
                b"2216 WIZARD_DECASTAVE\n"
                b"2309 WIZARD_MONSTER_SUMMONING_1\n"
                b"2407 WIZARD_MONSTER_SUMMONING_2\n"
                b"2423 WIZARD_SPIDER_SPAWN\n"
                b"2504 WIZARD_MONSTER_SUMMONING_3\n"
                + (b"2610 WIZARD_MONSTER_SUMMONING_4\n" if sr_summons else b"")
            ),
            # Distractor vanilla spells that must NEVER be mistaken for Monster Summoning!
            "SPWI107.SPL": SplFile(abilities=(SplAbility(required_level=1, target=5, projectile=1, effects=()),)).to_bytes(),
            "SPWI216.SPL": SplFile(abilities=(SplAbility(required_level=1, target=5, projectile=1, effects=()),)).to_bytes(),
            "SPWI423.SPL": SplFile(abilities=(SplAbility(required_level=1, target=4, projectile=1, effects=()),)).to_bytes(),
            "SPWI304.SPL": SplFile(abilities=(SplAbility(required_level=1, target=4, projectile=38, effects=()),)).to_bytes(),
            "SPWI112.SPL": SplFile(abilities=(SplAbility(required_level=1, target=1, projectile=1, effects=()),)).to_bytes(),
            "SPWI308.SPL": SplFile(abilities=(SplAbility(required_level=1, target=1, projectile=1, effects=()),)).to_bytes(),
            "SPWI116.SPL": SplFile(abilities=(SplAbility(required_level=1, target=4, projectile=158, effects=()),)).to_bytes(),
            "SPWI502.SPL": SplFile(abilities=(SplAbility(required_level=1, target=4, projectile=158, effects=()),)).to_bytes(),
            "M___EEex.lua": b"-- EEex\n",
            "WAND02.ITM": _wand_itm([_wand_ab(target=4, charges=100, projectile=170, effects=(SplEffect(opcode=24, target=2, duration=60),))]),
            "WAND03.ITM": _wand_itm([_wand_ab(target=1, charges=100, projectile=37, effects=(SplEffect(opcode=12, target=2, parameter1=1, dice_number=1, dice_size=4),))]),
            "WAND12_.ITM": _wand_itm([_wand_ab(target=1, charges=100, projectile=37, effects=(SplEffect(opcode=12, target=2, parameter1=1, dice_number=1, dice_size=4),))]),
            "WAND04.ITM": _wand_itm([_wand_ab(target=1, charges=100, projectile=48, effects=(
                SplEffect(opcode=324, target=2, parameter1=128, parameter2=110, resource="WAND04"),
                SplEffect(opcode=45, target=2, duration=60, save_type=8, save_bonus=-4),
            ))]),
            "WAND05.ITM": _wand_itm([
                _wand_ab(target=4, charges=50, projectile=234, icon="ICONFB", effects=(SplEffect(opcode=12, target=2, parameter1=6, dice_number=6, dice_size=6, save_type=2, special=0x100),)),
                _wand_ab(target=1, charges=50, projectile=109, icon="ICONSC", effects=(SplEffect(opcode=12, target=2, parameter1=6, dice_number=6, dice_size=5),)),
            ], price=8500),
            "WAND06.ITM": _wand_itm([_wand_ab(target=1, charges=100, projectile=250, effects=(SplEffect(opcode=12, target=2, dice_number=8, dice_size=6),))]),
            "WAND07.ITM": _wand_itm([_wand_ab(target=1, charges=50, projectile=40, effects=(SplEffect(opcode=12, target=2, dice_number=6, dice_size=6),))]),
            "WAND08.ITM": _wand_itm([_wand_ab(target=4, charges=100, projectile=170, effects=(SplEffect(opcode=39, target=2, duration=120),))], usability=0),
            "WAND09.ITM": _wand_itm([_wand_ab(target=1, charges=100, projectile=219, effects=(SplEffect(opcode=146, target=2, parameter2=1, resource="SPINHUMR"),))]),
            "WAND10.ITM": _wand_itm([_wand_ab(target=4, charges=50, projectile=1, effects=(SplEffect(opcode=127, target=2, parameter1=48, duration=120),))]),
            "WAND11.ITM": _wand_itm([_wand_ab(target=1, charges=100, projectile=1, effects=(SplEffect(opcode=12, target=2, dice_number=8, dice_size=6),))]),
            "WAND13.ITM": _wand_itm([_wand_ab(target=4, charges=50, projectile=187, effects=(SplEffect(opcode=12, target=2, dice_number=1, dice_size=10),))]),
            "WAND14.ITM": _wand_itm([_wand_ab(target=4, charges=50, projectile=64, effects=(SplEffect(opcode=109, target=2, duration=6),))]),
            "WAND18.ITM": _wand_itm([
                _wand_ab(target=1, charges=6, projectile=0, effects=(SplEffect(opcode=146, target=2, power=5, parameter2=1, resist_dispel=1, resource="SPWI513"),)),
                _wand_ab(target=1, charges=5, projectile=0, effects=(SplEffect(opcode=146, target=2, power=6, parameter2=1, resist_dispel=1, resource="dw#wndss"),)),
            ]),
            "WAND19.ITM": _wand_itm([_wand_ab(target=1, charges=8, projectile=52, effects=(SplEffect(opcode=74, target=2, duration=60),))], usability=0),
            "IRENBRCH.ITM": _wand_itm([_wand_ab(target=1, charges=6, depletion=3, projectile=55, effects=(
                SplEffect(opcode=324, target=2, resource="IRENBRCH"),
                SplEffect(opcode=221, target=2, parameter1=9),
            ))]),
            "IRENPRCE.ITM": _wand_itm([_wand_ab(target=1, charges=5, depletion=3, projectile=221, effects=(SplEffect(opcode=230, target=2, parameter1=8),))]),
            "BDWAND01.ITM": _wand_itm([_wand_ab(target=4, charges=5, depletion=1, projectile=1, effects=(SplEffect(opcode=331, target=1, resource="CWELEMW"),))]),
            "OHNWAND1.ITM": _wand_itm([_wand_ab(target=1, charges=5, depletion=1, projectile=48, effects=(SplEffect(opcode=146, target=2, parameter2=1, resource="OHNWAND1"),))]),
            "OHNWAND1.SPL": SplFile(abilities=(SplAbility(required_level=1, target=1, projectile=1, effects=()),)).to_bytes(),
            "SPWI215.SPL": SplFile(abilities=(SplAbility(required_level=1, target=4, projectile=64, effects=()),)).to_bytes(),
            "SPWI415.SPL": SplFile(abilities=(SplAbility(required_level=1, target=1, projectile=47, effects=()),)).to_bytes(),
            "SPWI503.SPL": SplFile(abilities=(SplAbility(required_level=1, target=4, projectile=250, effects=()),)).to_bytes(),
            # Whitelisted item (must remain untouched!)
            "MISC5C.ITM": _wand_itm([_wand_ab(target=1, charges=1, effects=(SplEffect(opcode=112, target=2),))], price=50000),
            # Stores (STO V1.0 sale-entry tail = 20 bytes: exp, c1, c2, c3, flags, stock, infinite)
            "C0AUWAND.STO": _store((
                ("WAND04", struct.pack("<HHHHIII", 0, 10, 0, 0, 0, 1, 1)),
                ("WAND05", struct.pack("<HHHHIII", 0, 5, 0, 0, 0, 0, 1)),
            )),
            "HIGHHED3.STO": _store((
                ("WAND10", struct.pack("<HHHHIII", 0, 10, 0, 0, 0, 1, 0)),
                ("WAND04", struct.pack("<HHHHIII", 0, 10, 0, 0, 0, 1, 0)),
            )),
            "OHNWANME.STO": _store((
                ("WAND10", struct.pack("<HHHHIII", 0, 50, 0, 0, 0, 1, 0)),
            )),
            # Areas
            "BG0514.ARE": _are([("WAND05", 12)]),
            "BG0138.ARE": _are([("WAND04", 9)]),
            "BG2000.ARE": _are([("WAND10", 15)]),
            "AR0902.ARE": _are([("WAND10", 3)]),
            # Creatures
            "BDCRUW41.CRE": _cre([("WAND04", 5, 0)], ea=255),
            "NIEMAI.CRE": _cre([("WAND05", 18, 0)], ea=255),
            "EDWIN7_.CRE": _cre([("WAND10", 5, 0)], ea=128),
            "YSSOLD14.CRE": _cre([("WAND10", 4, 0)], ea=255),
            "IMOEN2.CRE": _cre([("WAND03", 10, 0)], ea=2),
        }
        if sr_summons:
            for sp in ("SPWI309", "SPWI407", "SPWI504", "SPWI610"):
                res[f"{sp}.SPL"] = SplFile(abilities=(SplAbility(required_level=1, target=4, projectile=1, effects=()),)).to_bytes()
        else:
            for sp in ("SPWI309", "SPWI407", "SPWI504"):
                res[f"{sp}.SPL"] = SplFile(abilities=(SplAbility(required_level=1, target=4, projectile=1, effects=()),)).to_bytes()

        if include_bcs:
            res["TRIGGER.IDS"] = b"IDS V1.0\n0x4001 True()\n"
            res["ACTION.IDS"] = b"IDS V1.0\n82 CreateItem(S:ResRef*,I:Usage1*,I:Usage2*,I:Usage3*)\n"
            res["OBJECT.IDS"] = b"IDS V1.0\n0 Nothing\n"
            res["FL28T1.BCS"] = (
                b'SC\nCR\nCO\nTR\n16385 0 0 0 0 "" "" OB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\nTR\nCO\nRS\nRE\n100AC\n'
                b'82OB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\nOB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\n'
                b'OB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\n'
                b'20 0 0 0 0"wand10" "" AC\n'
                b'AC\n82OB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\nOB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\n'
                b'OB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\n'
                b'13 0 0 0 0"wand04" "" AC\n'
                b'RE\nRS\nCR\nSC\n'
            )
        return res

    def test_wand_rebalance_tiers_stats_world_cir_and_uninstall(self):
        g = self._game(self._base_resources(sr_summons=True, include_bcs=True))
        code, out = run_public(g, 225)
        self.assertEqual(0, code, out)
        self.assertIn("SUCCESSFULLY INSTALLED", out)
        self.assertNotIn("INSTALLED WITH WARNINGS", out)
        snap = g.snapshot()

        # EEex store anti-recharge Lua installed
        self.assertEqual((LUA_DIR / "CBRWND.lua").read_bytes(), snap["CBRWND.LUA"])
        self.assertEqual((LUA_DIR / "M_CBRWND.lua").read_bytes(), snap["M_CBRWND.LUA"])

        # 4 Monster Summoning tiers resolved via SPELL.IDS (never SPWI107 Friends / SPWI216 Decastave / SPWI423 Spider Spawn)
        for itm, exp_spl, exp_chg in (
            ("CBRWNM1.ITM", "SPWI309", 3),
            ("CBRWNM2.ITM", "SPWI407", 2),
            ("WAND10.ITM", "SPWI504", 2),
            ("CBRWNM4.ITM", "SPWI610", 2),
        ):
            obj = ItmFile.from_bytes(snap[itm])
            ab = obj.abilities[0]
            self.assertEqual(exp_chg, struct.unpack_from("<H", ab.raw, 0x22)[0])
            self.assertEqual(1, struct.unpack_from("<H", ab.raw, 0x24)[0]) # depletion=1
            fx = ab.effects[0]
            self.assertEqual((148, 0, exp_spl), (fx.opcode, fx.parameter2, fx.resource.upper()))

        # Every single op146/op148 wand must clear ITM ability projectile to 1 (None) and power/rd to 0
        # so the engine never double-fires an instant projectile or bounces op146 on Spell Turning.
        for wand_name in (
            "WAND02.ITM", "WAND03.ITM", "WAND12_.ITM", "WAND04.ITM", "CBRWN04L.ITM",
            "WAND05.ITM", "WAND06.ITM", "WAND07.ITM", "WAND08.ITM", "WAND09.ITM",
            "WAND10.ITM", "CBRWNM1.ITM", "CBRWNM2.ITM", "CBRWNM4.ITM", "WAND11.ITM",
            "WAND13.ITM", "WAND14.ITM", "WAND18.ITM", "WAND19.ITM",
            "IRENBRCH.ITM", "IRENPRCE.ITM", "BDWAND01.ITM", "OHNWAND1.ITM",
        ):
            obj = ItmFile.from_bytes(snap[wand_name])
            for ab_idx, ab in enumerate(obj.abilities):
                proj = struct.unpack_from("<H", ab.raw, 0x2a)[0]
                spd = struct.unpack_from("<H", ab.raw, 0x12)[0]
                self.assertEqual(1, proj, f"{wand_name} ab[{ab_idx}] kept stale projectile {proj}")
                self.assertEqual(0, spd, f"{wand_name} ab[{ab_idx}] expected item speed 0")
                for fx in ab.effects:
                    if fx.opcode in (146, 148):
                        self.assertEqual((0, 0, 0), (fx.power, fx.parameter2, fx.resist_dispel),
                                         f"{wand_name} ab[{ab_idx}] wrapper op{fx.opcode} must have pw=0,p2=0,rd=0")

        # 2 Paralyzation tiers (no -4 penalty; Lesser uses GENERAL=HUMANOID p2=3; helper SPLs carry proj=48)
        lesser_p = ItmFile.from_bytes(snap["CBRWN04L.ITM"])
        self.assertEqual(3, struct.unpack_from("<H", lesser_p.abilities[0].raw, 0x22)[0])
        self.assertEqual((146, 0, "CBRWN04P"), (lesser_p.abilities[0].effects[0].opcode, lesser_p.abilities[0].effects[0].parameter2, lesser_p.abilities[0].effects[0].resource.upper()))
        cbrwn04p = SplFile.from_bytes(snap["CBRWN04P.SPL"])
        self.assertEqual((4, 48), (struct.unpack_from("<H", cbrwn04p.abilities[0].raw, 0x12)[0], cbrwn04p.abilities[0].projectile))
        self.assertEqual((175, 1, 3, 0), (cbrwn04p.abilities[0].effects[0].opcode, cbrwn04p.abilities[0].effects[0].parameter1, cbrwn04p.abilities[0].effects[0].parameter2, cbrwn04p.abilities[0].effects[0].save_bonus))

        greater_p = ItmFile.from_bytes(snap["WAND04.ITM"])
        self.assertEqual((146, 0, "CBRWN04M"), (greater_p.abilities[0].effects[0].opcode, greater_p.abilities[0].effects[0].parameter2, greater_p.abilities[0].effects[0].resource.upper()))
        cbrwn04m = SplFile.from_bytes(snap["CBRWN04M.SPL"])
        self.assertEqual((5, 48), (struct.unpack_from("<H", cbrwn04m.abilities[0].raw, 0x12)[0], cbrwn04m.abilities[0].projectile))
        stun = [e for e in cbrwn04m.abilities[0].effects if e.opcode == 45][0]
        self.assertEqual((1, 0, 24), (stun.save_type, stun.save_bonus, stun.duration))
        self.assertTrue(any(e.opcode == 324 and e.resource.upper() == "CBRWN04M" for e in cbrwn04m.abilities[0].effects))

        # WAND05 Fireball = 5d6, zero flat bonus, Save vs Breath for half + BIT24, real op148 p2=0, icons preserved
        w05 = ItmFile.from_bytes(snap["WAND05.ITM"])
        self.assertEqual(4, struct.unpack_from("<H", w05.abilities[0].raw, 0x22)[0])
        self.assertEqual((148, 0, "CBRWN05A"), (w05.abilities[0].effects[0].opcode, w05.abilities[0].effects[0].parameter2, w05.abilities[0].effects[0].resource.upper()))
        self.assertEqual(b"ICONFB", w05.abilities[0].raw[4:12].split(b"\0", 1)[0])
        self.assertEqual(b"ICONSC", w05.abilities[1].raw[4:12].split(b"\0", 1)[0])
        fb = SplFile.from_bytes(snap["CBRWN05A.SPL"])
        self.assertEqual((3, 38), (struct.unpack_from("<H", fb.abilities[0].raw, 0x12)[0], fb.abilities[0].projectile))
        fb_dmg = fb.abilities[0].effects[0]
        self.assertEqual((12, 0, 5, 6, 0x01000002, 0, 0x100), (fb_dmg.opcode, fb_dmg.parameter1, fb_dmg.dice_number, fb_dmg.dice_size, fb_dmg.save_type, fb_dmg.save_bonus, fb_dmg.special))

        # WAND06 Frost uses point-targeted op148 -> CBRWN06 (target=4, proj=250, BIT24) so CONECOLD never hits PointInCone NaN
        w06 = ItmFile.from_bytes(snap["WAND06.ITM"])
        self.assertEqual(4, w06.abilities[0].raw[12])
        self.assertEqual((148, 1, 0, 0, "CBRWN06"), (w06.abilities[0].effects[0].opcode, w06.abilities[0].effects[0].target, w06.abilities[0].effects[0].power, w06.abilities[0].effects[0].parameter2, w06.abilities[0].effects[0].resource.upper()))
        frost = SplFile.from_bytes(snap["CBRWN06.SPL"])
        self.assertEqual((4, 4, 250), (frost.abilities[0].raw[12], struct.unpack_from("<H", frost.abilities[0].raw, 0x12)[0], frost.abilities[0].projectile))
        self.assertEqual(0x01000002, frost.abilities[0].effects[0].save_type)

        # WAND11 Heavens includes Flame Strike VFX; WAND19 Cursing SPL carries proj=52
        hv = SplFile.from_bytes(snap["CBRWN11.SPL"])
        self.assertTrue(any(e.opcode == 215 and e.resource.upper() == "SPFLAST2" for e in hv.abilities[0].effects))
        self.assertEqual(52, SplFile.from_bytes(snap["CBRWN19.SPL"]).abilities[0].projectile)

        # Direct-effect wands (IRENBRCH, IRENPRCE, BDWAND01) wrapped into real speed>0 helper SPLs; OHNWAND1 wrapped via CBRWOHN1
        ir = ItmFile.from_bytes(snap["IRENBRCH.ITM"])
        self.assertEqual((2, 1), struct.unpack_from("<HH", ir.abilities[0].raw, 0x22))
        self.assertEqual((146, 0, "CBRWIBR"), (ir.abilities[0].effects[0].opcode, ir.abilities[0].effects[0].parameter2, ir.abilities[0].effects[0].resource.upper()))
        ibr_spl = SplFile.from_bytes(snap["CBRWIBR.SPL"])
        self.assertEqual((5, 55), (struct.unpack_from("<H", ibr_spl.abilities[0].raw, 0x12)[0], ibr_spl.abilities[0].projectile))
        self.assertTrue(any(e.opcode == 324 and e.resource.upper() == "CBRWIBR" for e in ibr_spl.abilities[0].effects))
        self.assertEqual((146, 0, "CBRWIPR"), (ItmFile.from_bytes(snap["IRENPRCE.ITM"]).abilities[0].effects[0].opcode, ItmFile.from_bytes(snap["IRENPRCE.ITM"]).abilities[0].effects[0].parameter2, ItmFile.from_bytes(snap["IRENPRCE.ITM"]).abilities[0].effects[0].resource.upper()))
        self.assertEqual((5, 221), (struct.unpack_from("<H", SplFile.from_bytes(snap["CBRWIPR.SPL"]).abilities[0].raw, 0x12)[0], SplFile.from_bytes(snap["CBRWIPR.SPL"]).abilities[0].projectile))
        self.assertEqual((148, 0, "CBRWBD1"), (ItmFile.from_bytes(snap["BDWAND01.ITM"]).abilities[0].effects[0].opcode, ItmFile.from_bytes(snap["BDWAND01.ITM"]).abilities[0].effects[0].parameter2, ItmFile.from_bytes(snap["BDWAND01.ITM"]).abilities[0].effects[0].resource.upper()))
        self.assertEqual(6, struct.unpack_from("<H", SplFile.from_bytes(snap["CBRWBD1.SPL"]).abilities[0].raw, 0x12)[0])
        self.assertEqual((146, 0, "CBRWOHN1"), (ItmFile.from_bytes(snap["OHNWAND1.ITM"]).abilities[0].effects[0].opcode, ItmFile.from_bytes(snap["OHNWAND1.ITM"]).abilities[0].effects[0].parameter2, ItmFile.from_bytes(snap["OHNWAND1.ITM"]).abilities[0].effects[0].resource.upper()))
        self.assertEqual((3, 48), (struct.unpack_from("<H", SplFile.from_bytes(snap["CBRWOHN1.SPL"]).abilities[0].raw, 0x12)[0], SplFile.from_bytes(snap["CBRWOHN1.SPL"]).abilities[0].projectile))

        self.assertEqual(0x20625e80, struct.unpack_from("<I", snap["WAND08.ITM"], 0x1e)[0])
        self.assertEqual(0x20625e80, struct.unpack_from("<I", snap["WAND19.ITM"], 0x1e)[0])
        w18 = ItmFile.from_bytes(snap["WAND18.ITM"])
        self.assertEqual((146, 0, "SPWI513"), (w18.abilities[0].effects[0].opcode, w18.abilities[0].effects[0].parameter2, w18.abilities[0].effects[0].resource.upper()))
        self.assertEqual((146, 0, "DW#WNDSS"), (w18.abilities[1].effects[0].opcode, w18.abilities[1].effects[0].parameter2, w18.abilities[1].effects[0].resource.upper()))
        self.assertEqual((2, 1), struct.unpack_from("<HH", w18.abilities[0].raw, 0x22))

        # Whitelist MISC5C completely untouched
        self.assertEqual(g.original["MISC5C.ITM"], snap["MISC5C.ITM"])

        # Stores: infinite removed, stock<=1, BG1 tiers substituted, ToB store upgraded
        c0_rows = _sto_wand_rows(snap["C0AUWAND.STO"])
        self.assertEqual([("WAND04", 3, 0, 0, 1, 0), ("WAND05", 4, 4, 0, 1, 0)], c0_rows)
        hh_rows = _sto_wand_rows(snap["HIGHHED3.STO"])
        self.assertEqual([("CBRWNM1", 3, 0, 0, 1, 0), ("CBRWN04L", 3, 0, 0, 1, 0)], hh_rows)
        oh_rows = _sto_wand_rows(snap["OHNWANME.STO"])
        self.assertEqual([("CBRWNM4", 2, 0, 0, 1, 0)], oh_rows)

        # Areas: BG1 1-charge WAND10 / CBRWN04L, BG1 WAND05 clamped to 2, AR0902 -> CBRWNM4(2)
        self.assertEqual([("WAND05", 2)], _are_items(snap["BG0514.ARE"]))
        self.assertEqual([("CBRWN04L", 1)], _are_items(snap["BG0138.ARE"]))
        self.assertEqual([("WAND10", 1)], _are_items(snap["BG2000.ARE"]))
        self.assertEqual([("CBRWNM4", 2)], _are_items(snap["AR0902.ARE"]))

        # Creatures: mook non-droppable, NIEMAI clamped 2, YSSOLD14 -> CBRWNM4(2), EDWIN7_ -> CBRWNM2(2), IMOEN2 -> 4
        self.assertEqual([("WAND04", 2, 0x0a)], _cre_items(snap["BDCRUW41.CRE"]))
        self.assertEqual([("WAND05", 2, 0)], _cre_items(snap["NIEMAI.CRE"]))
        self.assertEqual([("CBRWNM2", 2, 0)], _cre_items(snap["EDWIN7_.CRE"]))
        self.assertEqual([("CBRWNM4", 2, 0)], _cre_items(snap["YSSOLD14.CRE"]))
        self.assertEqual([("WAND03", 4, 0)], _cre_items(snap["IMOEN2.CRE"]))

        # CIR BCS fl28t1 clamped to 1 charge
        bcs_text = snap["FL28T1.BCS"].decode("latin1")
        self.assertIn('"wand10"', bcs_text.lower())
        self.assertIn("\n1 0 0 0 0\"wand10\"", bcs_text.lower())
        self.assertIn("\n1 0 0 0 0\"wand04\"", bcs_text.lower())

        # Uninstall restores all pre-existing bytes cleanly
        code, uout = run_public(g, 225, uninstall=True)
        self.assertEqual(0, code, uout)
        restored = g.snapshot()
        for k, orig in g.original.items():
            self.assertEqual(orig, restored[k], f"{k} differed after uninstall")
        for created in ("CBRWNM1.ITM", "CBRWNM2.ITM", "CBRWNM4.ITM", "CBRWN04L.ITM", "CBRWN05A.SPL", "CBRWIBR.SPL", "CBRWIPR.SPL", "CBRWBD1.SPL", "CBRWOHN1.SPL", "CBRWND.LUA"):
            self.assertNotIn(created, restored)

    def test_vanilla_direct_wand18_wraps_into_helper_spls_and_reinstall_idempotent(self):
        res = self._base_resources(sr_summons=False, include_bcs=False)
        res["WAND18.ITM"] = _wand_itm([
            _wand_ab(target=1, charges=10, projectile=221, effects=(SplEffect(opcode=221, target=2, parameter1=9),)),
            _wand_ab(target=1, charges=10, projectile=221, effects=(SplEffect(opcode=230, target=2, parameter1=8),)),
        ])
        g = self._game(res)
        code, out = run_public(g, 225)
        self.assertEqual(0, code, out)
        self.assertNotIn("INSTALLED WITH WARNINGS", out)
        snap = g.snapshot()
        w18 = ItmFile.from_bytes(snap["WAND18.ITM"])
        self.assertEqual(1, struct.unpack_from("<H", w18.abilities[0].raw, 0x2a)[0])
        self.assertEqual(1, struct.unpack_from("<H", w18.abilities[1].raw, 0x2a)[0])
        self.assertEqual((146, 0, 0, "CBRW18A"), (w18.abilities[0].effects[0].opcode, w18.abilities[0].effects[0].power, w18.abilities[0].effects[0].parameter2, w18.abilities[0].effects[0].resource.upper()))
        self.assertEqual((146, 0, 0, "CBRW18B"), (w18.abilities[1].effects[0].opcode, w18.abilities[1].effects[0].power, w18.abilities[1].effects[0].parameter2, w18.abilities[1].effects[0].resource.upper()))
        self.assertEqual((5, 221), (struct.unpack_from("<H", SplFile.from_bytes(snap["CBRW18A.SPL"]).abilities[0].raw, 0x12)[0], SplFile.from_bytes(snap["CBRW18A.SPL"]).abilities[0].projectile))
        self.assertEqual((6, 221), (struct.unpack_from("<H", SplFile.from_bytes(snap["CBRW18B.SPL"]).abilities[0].raw, 0x12)[0], SplFile.from_bytes(snap["CBRW18B.SPL"]).abilities[0].projectile))

        # Reinstall idempotency (We Overwrite: second install produces identical valid result)
        code2, out2 = run_public(g, 225)
        self.assertEqual(0, code2, out2)
        self.assertNotIn("INSTALLED WITH WARNINGS", out2)
        snap2 = g.snapshot()
        self.assertEqual(1, struct.unpack_from("<H", ItmFile.from_bytes(snap2["WAND03.ITM"]).abilities[0].raw, 0x2a)[0])
        self.assertEqual(1, struct.unpack_from("<H", ItmFile.from_bytes(snap2["WAND18.ITM"]).abilities[0].raw, 0x2a)[0])
        self.assertEqual(250, SplFile.from_bytes(snap2["CBRWN06.SPL"]).abilities[0].projectile)

    def test_vanilla_monster_summoning_tier_fallback(self):
        g = self._game(self._base_resources(sr_summons=False, include_bcs=False))
        code, out = run_public(g, 225)
        self.assertEqual(0, code, out)
        snap = g.snapshot()
        for itm, exp_spl in (
            ("CBRWNM1.ITM", "SPWI309"),
            ("CBRWNM2.ITM", "SPWI407"),
            ("WAND10.ITM", "SPWI504"),
            ("CBRWNM4.ITM", "SPWI504"),
        ):
            self.assertEqual(exp_spl, ItmFile.from_bytes(snap[itm]).abilities[0].effects[0].resource.upper())

    def test_lupa_store_anti_recharge_guard(self):
        lua = LuaRuntime(unpack_returned_tuples=True)
        g = lua.globals()
        globals_store = {}
        displays = []
        buys = []
        sells = []
        inits = []

        g["EEex_Active"] = True
        g["_py_doFile"] = lambda name: lua.execute((LUA_DIR / f"{name}.lua").read_text(encoding="utf-8"))
        g["_py_getGlobal"] = lambda k: globals_store.get(k, 0)
        g["_py_setGlobal"] = lambda k, v: globals_store.__setitem__(k, v)
        g["_py_display"] = lambda s: displays.append(s)
        g["_py_fetchStr"] = lambda idn: "Sorcerous Sundries"
        g["_py_addInit"] = lambda fn: inits.append(fn)
        g["_py_onBuy"] = lambda: buys.append("bought")
        g["_py_onSell"] = lambda: sells.append("sold")
        lua.execute("""
        function Infinity_DoFile(n) return _py_doFile(n) end
        function EEex_GameState_GetGlobalInt(k) return _py_getGlobal(k) end
        function EEex_GameState_SetGlobalInt(k, v) return _py_setGlobal(k, v) end
        function Infinity_DisplayString(s) return _py_display(s) end
        function Infinity_FetchString(n) return _py_fetchStr(n) end
        function EEex_GameState_AddInitializedListener(f) return _py_addInit(f) end
        isContainer = false
        storeScreen = {
            IsContainer = function() return isContainer end,
            GetStoreName = function() return 100 end,
            IsBuyItemButtonClickable = function() return true end,
            OnBuyItemButtonClick = function() _py_onBuy() end,
            OnSellItemButtonClick = function() _py_onSell() end,
        }
        store = {
            storeItems = {
                { highlight = 1, item = { res = "WAND05" } },
            },
            groupItems = {
                { highlight = 1, item = { res = "WAND05" } },
            },
        }
        """)
        lua.execute((LUA_DIR / "M_CBRWND.lua").read_text(encoding="utf-8"))
        for fn in inits:
            fn()

        ss = g["storeScreen"]
        # Before selling WAND05, fresh shop WAND05 is buyable
        self.assertTrue(ss.IsBuyItemButtonClickable(ss))
        ss.OnBuyItemButtonClick(ss)
        self.assertEqual(["bought"], buys)

        # Player sells WAND05 -> allowed, marks store+WAND05 in GLOBAL
        ss.OnSellItemButtonClick(ss)
        self.assertEqual(["sold"], sells)

        # Rebuying WAND05 from the same store is now blocked!
        self.assertFalse(ss.IsBuyItemButtonClickable(ss))
        ss.OnBuyItemButtonClick(ss)
        self.assertEqual(["bought"], buys)
        self.assertTrue(any("recharge" in d.lower() for d in displays))

        # Non-wand item or Bag of Holding container stays clickable
        g["store"]["storeItems"][1]["item"]["res"] = "SCRL1G"
        self.assertTrue(ss.IsBuyItemButtonClickable(ss))
        g["store"]["storeItems"][1]["item"]["res"] = "WAND05"
        g["isContainer"] = True
        self.assertTrue(ss.IsBuyItemButtonClickable(ss))

        # Persistent EEex_GameState_GetGlobalInt lookup across session wipe + case-insensitive storeKey
        g["CBRWND"].MarkSold("Ribald Barterman", "WAND05")
        g["CBRWND"]["_sold"] = lua.table()
        self.assertTrue(g["CBRWND"].WasSold("RIBALD BARTERMAN", "wand05"))
        self.assertEqual(1, globals_store[g["CBRWND"]._globalKey("RIBALD BARTERMAN", "WAND05")])


if __name__ == "__main__":
    unittest.main()
