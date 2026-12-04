"""Real WeiDU + lupa tests for Component 229 (Grenade Potions & Instant Blast Items)."""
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
from tests.test_flail_of_ages import strings
from tests.test_release_components import run_public


LUA_DIR = ROOT / "chriz-bg-rebalance/lua"


def _itm(
    abilities,
    *,
    item_type=9,
    global_effects=(),
    usability=0,
    price=500,
):
    hdr = bytearray(0x72)
    struct.pack_into("<H", hdr, 0x1c, item_type)
    struct.pack_into("<I", hdr, 0x1e, usability)
    struct.pack_into("<I", hdr, 0x34, price)
    return ItmFile(
        abilities=tuple(abilities),
        global_effects=tuple(global_effects),
        header_raw=bytes(hdr),
    ).to_bytes()


def _ab(*, target=4, range_ft=40, speed=0, charges=1, depletion=1, proj=38, effects=()):
    raw = bytearray(56)
    raw[0] = 3
    raw[2] = 3
    raw[12] = target
    raw[13] = 1
    struct.pack_into("<H", raw, 0x0e, range_ft)
    struct.pack_into("<HH", raw, 0x12, speed, 0)
    struct.pack_into("<HH", raw, 0x22, charges, depletion)
    struct.pack_into("<H", raw, 0x2a, proj)
    return ItmAbility(effects=tuple(effects), raw=bytes(raw))


def _sto_rows(data: bytes) -> list[tuple[str, int, int, int, int, int]]:
    out = []
    for e in _store_entries(data):
        res = e[:8].split(b"\0", 1)[0].decode("ascii").upper()
        c1, c2, c3 = struct.unpack_from("<HHH", e, 10)
        stk, inf = struct.unpack_from("<II", e, 20)
        out.append((res, c1, c2, c3, stk, inf))
    return out


class GrenadePotionsAndBlastItemsTests(unittest.TestCase):
    def _game(self, resources):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-grenade-blast-")
        self.addCleanup(tmp.cleanup)
        g = Game(Path(tmp.name), resources, public=True)
        (g.root / "WeiDU.log").write_text("")
        return g

    def _base_resources(self, *, include_optional=True, include_eeex=True):
        res = {
            "SPELL.IDS": b"IDS V1.0\n",
            "POTN13.ITM": _itm([
                _ab(
                    target=4,
                    range_ft=40,
                    speed=0,
                    charges=1,
                    depletion=1,
                    proj=38,
                    effects=(
                        SplEffect(opcode=324, target=2, parameter2=0x3f, resource="POTN13"),
                        SplEffect(opcode=177, target=2, parameter1=129, parameter2=4, timing=1, resource="DWTROLFI"),
                        SplEffect(opcode=12, target=2, power=0, parameter1=0, parameter2=0x80000, timing=1, dice_number=5, dice_size=6, save_type=0x01000002, special=0x100),
                        SplEffect(opcode=174, target=1, timing=4, duration=1, resource="CAS_M06"),
                    ),
                )
            ]),
            "POTN26.ITM": _itm([
                _ab(
                    target=4,
                    range_ft=40,
                    speed=0,
                    charges=1,
                    depletion=1,
                    proj=38,
                    effects=(
                        SplEffect(opcode=324, target=2, parameter2=0x3f, resource="POTN26"),
                        SplEffect(opcode=177, target=2, parameter1=129, parameter2=4, timing=1, resource="DWTROLFI"),
                        SplEffect(opcode=12, target=2, power=0, parameter1=0, parameter2=0x80000, timing=1, dice_number=6, dice_size=6, save_type=0x01000001, special=0x100),
                        SplEffect(opcode=174, target=1, timing=4, duration=1, resource="EFF_M02"),
                    ),
                )
            ]),
            "POTN27.ITM": _itm([
                _ab(
                    target=1,
                    range_ft=1,
                    speed=0,
                    charges=1,
                    depletion=1,
                    proj=109,
                    effects=(
                        SplEffect(opcode=324, target=2, parameter2=0x3f, resource="POTN27"),
                        SplEffect(opcode=177, target=2, parameter1=129, parameter2=4, timing=1, resource="DWTROLFI"),
                        SplEffect(opcode=12, target=2, power=0, parameter1=0, parameter2=0x80000, timing=1, dice_number=6, dice_size=10, save_type=0x01000002, special=0x100),
                        SplEffect(opcode=139, target=1, parameter1=16233, parameter2=0x10000, timing=1),
                        SplEffect(opcode=174, target=1, timing=4, duration=1, resource="EFF_M11A"),
                    ),
                )
            ]),
            "RING20.ITM": _itm(
                [
                    _ab(
                        target=1,
                        range_ft=120,
                        speed=0,
                        charges=50,
                        depletion=1,
                        proj=109,
                        effects=(
                            SplEffect(opcode=12, target=2, power=0, parameter1=0, parameter2=0x400000, timing=1, dice_number=2, dice_size=6, save_type=0x01000000, special=0),
                        ),
                    )
                ],
                item_type=10,
            ),
            "AMUL01.ITM": _itm(
                [
                    _ab(
                        target=4,
                        range_ft=50,
                        speed=0,
                        charges=25,
                        depletion=1,
                        proj=18,
                        effects=(
                            SplEffect(opcode=324, target=2, parameter2=0x3f, resource="AMUL01"),
                            SplEffect(opcode=177, target=2, parameter1=129, parameter2=4, timing=1, resource="DWTROLFI"),
                            SplEffect(opcode=12, target=2, power=3, parameter1=0, parameter2=0x80000, timing=1, dice_number=6, dice_size=6, save_type=0x01000001, special=0x100),
                            SplEffect(opcode=174, target=1, power=3, timing=1, resource="CAS_M02"),
                        ),
                    )
                ],
                item_type=1,
            ),
            "RING33.ITM": _itm(
                [
                    _ab(
                        target=1,
                        range_ft=60,
                        speed=0,
                        charges=1,
                        depletion=3,
                        proj=236,
                        effects=(
                            SplEffect(opcode=12, target=2, power=0, parameter1=0, parameter2=0x400000, timing=1, dice_number=5, dice_size=6, save_type=0, special=0),
                            SplEffect(opcode=235, target=2, power=0, parameter1=30, parameter2=2, timing=0, duration=1, save_type=0),
                        ),
                    )
                ],
                item_type=10,
            ),
            # Stores across early BG1, late BG1, SoD, BG2, and infinite stock
            "STO4905.STO": _store((
                ("POTN13", struct.pack("<HHHHIII", 0, 1, 0, 0, 1, 5, 0)),
                ("POTN08", struct.pack("<HHHHIII", 0, 1, 0, 0, 1, 10, 1)),
            )),
            "STO1115.STO": _store((
                ("POTN13", struct.pack("<HHHHIII", 0, 1, 0, 0, 1, 0, 1)),
            )),
            "HIGHHEDG.STO": _store((
                ("POTN26", struct.pack("<HHHHIII", 0, 1, 0, 0, 1, 3, 0)),
                ("RING20", struct.pack("<HHHHIII", 0, 50, 0, 0, 1, 2, 1)),
            )),
            "STO0703.STO": _store((
                ("POTN13", struct.pack("<HHHHIII", 0, 1, 0, 0, 1, 5, 0)),
                ("POTN26", struct.pack("<HHHHIII", 0, 1, 0, 0, 1, 1, 0)),
                ("POTN27", struct.pack("<HHHHIII", 0, 1, 0, 0, 1, 0, 1)),
            )),
            "STO3201.STO": _store((
                ("POTN26", struct.pack("<HHHHIII", 0, 1, 0, 0, 1, 4, 0)),
            )),
            "BDBELEG3.STO": _store((
                ("POTN13", struct.pack("<HHHHIII", 0, 1, 0, 0, 1, 10, 0)),
                ("POTN26", struct.pack("<HHHHIII", 0, 1, 0, 0, 1, 10, 0)),
                ("POTN27", struct.pack("<HHHHIII", 0, 1, 0, 0, 1, 10, 0)),
            )),
            "BDTHIRRI.STO": _store((
                ("POTN27", struct.pack("<HHHHIII", 0, 0, 0, 0, 1, 10, 0)),
            )),
            "BDSORCSC.STO": _store((
                ("POTN13", struct.pack("<HHHHIII", 0, 1, 0, 0, 1, 5, 0)),
                ("BDAMUL21", struct.pack("<HHHHIII", 0, 25, 0, 0, 1, 3, 1)),
            )),
            "TRCAR04.STO": _store((
                ("AMUL01", struct.pack("<HHHHIII", 0, 2, 0, 0, 1, 1, 0)),
                ("RING20", struct.pack("<HHHHIII", 0, 8, 0, 0, 1, 1, 1)),
            )),
            # Areas
            "BG0514.ARE": _are([("POTN13", 3), ("AMUL01", 9)]),
            # Creatures
            "HOSTILE1.CRE": _cre([("POTN13", 3, 0), ("POTN13", 2, 0), ("POTN26", 4, 0), ("RING20", 50, 0)], ea=255),
            "HOSTILE2.CRE": _cre([("POTN27", 2, 1), ("POTN27", 3, 0), ("AMUL01", 11, 0)], ea=128),
            "ALLY1.CRE": _cre([("POTN13", 5, 0), ("RING20", 50, 0)], ea=2),
        }
        if include_optional:
            res["BDAMUL21.ITM"] = _itm(
                [
                    _ab(
                        target=4,
                        range_ft=60,
                        speed=0,
                        charges=25,
                        depletion=1,
                        proj=18,
                        effects=(
                            SplEffect(opcode=177, target=2, parameter1=129, parameter2=4, timing=1, resource="DWTROLFI"),
                            SplEffect(opcode=12, target=2, power=9, parameter1=0, parameter2=0x80000, timing=1, dice_number=6, dice_size=6, save_type=0x01000001, special=0x100),
                            SplEffect(opcode=174, target=1, power=9, timing=1, resource="CAS_M02"),
                        ),
                    )
                ],
                item_type=1,
            )
            res["C0AUTT09.ITM"] = _itm(
                [
                    _ab(
                        target=1,
                        range_ft=60,
                        speed=0,
                        charges=1,
                        depletion=3,
                        proj=236,
                        effects=(
                            SplEffect(opcode=12, target=2, power=0, parameter1=0, parameter2=0x400000, timing=1, dice_number=5, dice_size=6, save_type=0, special=0),
                            SplEffect(opcode=235, target=2, power=0, parameter1=30, parameter2=2, timing=0, duration=1, save_type=0),
                        ),
                    )
                ],
                item_type=10,
                global_effects=(
                    SplEffect(opcode=89, target=1, parameter1=25, timing=2),
                    SplEffect(opcode=101, target=1, parameter2=45, timing=2),
                ),
            )
            res["OH3000.ARE"] = _are([("POTN13", 3), ("POTN13", 0), ("POTN13", 2), ("SCRL1G", 1)])
        if include_eeex:
            res["M___EEex.lua"] = b"-- EEex\n"
        return res

    def test_grenade_potions_blast_items_scarcity_and_clean_uninstall(self):
        g = self._game(self._base_resources(include_optional=True, include_eeex=True))
        code, out = run_public(g, 229)
        self.assertEqual(0, code, out)
        self.assertIn("SUCCESSFULLY INSTALLED", out)
        self.assertNotIn("INSTALLED WITH WARNINGS", out)
        snap = g.snapshot()
        tlk_texts = strings(g.tlk)

        # 1. Grenade potions: speed 2, dice, power, BIT24 save-for-half, preserved helpers, English desc
        for itm_name, exp_dice, exp_pw, exp_save, exp_ops in (
            ("POTN13.ITM", (3, 6), 2, 0x01000002, [324, 177, 12, 174]),
            ("POTN26.ITM", (4, 6), 3, 0x01000001, [324, 177, 12, 174]),
            ("POTN27.ITM", (3, 6), 2, 0x01000002, [324, 177, 12, 139, 174]),
        ):
            itm = ItmFile.from_bytes(snap[itm_name])
            ab = itm.abilities[0]
            self.assertEqual(2, struct.unpack_from("<H", ab.raw, 0x12)[0], itm_name)
            self.assertEqual(exp_ops, [e.opcode for e in ab.effects], itm_name)
            dmg = [e for e in ab.effects if e.opcode == 12][0]
            self.assertEqual(
                (exp_pw, 0, 0x80000, exp_dice[0], exp_dice[1], exp_save, 0, 0x100),
                (dmg.power, dmg.parameter1, dmg.parameter2, dmg.dice_number, dmg.dice_size, dmg.save_type, dmg.save_bonus, dmg.special & 0x100),
                itm_name,
            )
            desc = tlk_texts[itm.identified_description]
            self.assertIn(f"{exp_dice[0]}d{exp_dice[1]}", desc)
            self.assertIn("Casting Time: 2", desc)

        # 2. Instant blast items: RING20, AMUL01, BDAMUL21
        for itm_name, exp_dice, exp_dmg_type in (
            ("RING20.ITM", (2, 6), 0x400000),
            ("AMUL01.ITM", (6, 6), 0x80000),
            ("BDAMUL21.ITM", (6, 6), 0x80000),
        ):
            itm = ItmFile.from_bytes(snap[itm_name])
            ab = itm.abilities[0]
            self.assertEqual(3, struct.unpack_from("<H", ab.raw, 0x12)[0], itm_name)
            self.assertEqual((5, 1), struct.unpack_from("<HH", ab.raw, 0x22), itm_name)
            dmg = [e for e in ab.effects if e.opcode == 12][0]
            self.assertEqual(
                (3, 0, exp_dmg_type, exp_dice[0], exp_dice[1], 0x01000001, 0, 0x100),
                (dmg.power, dmg.parameter1, dmg.parameter2, dmg.dice_number, dmg.dice_size, dmg.save_type, dmg.save_bonus, dmg.special & 0x100),
                itm_name,
            )
            desc = tlk_texts[itm.identified_description]
            self.assertIn("Charges: 5", desc)
            self.assertIn("Save vs. Spell for half", desc)
        # AMUL01 / BDAMUL21 preserve op324/op177/op174
        self.assertEqual([324, 177, 12, 174], [e.opcode for e in ItmFile.from_bytes(snap["AMUL01.ITM"]).abilities[0].effects])
        self.assertEqual([177, 12, 174], [e.opcode for e in ItmFile.from_bytes(snap["BDAMUL21.ITM"]).abilities[0].effects])

        # 3. Ring of the Ram: RING33 & C0AUTT09 (keep 1/day, speed 3, op12 power 3 Breath/half, op235 power 3 Breath, eq preserved)
        for itm_name, exp_eq in (("RING33.ITM", 0), ("C0AUTT09.ITM", 2)):
            itm = ItmFile.from_bytes(snap[itm_name])
            self.assertEqual(exp_eq, len(itm.global_effects), itm_name)
            ab = itm.abilities[0]
            self.assertEqual(3, struct.unpack_from("<H", ab.raw, 0x12)[0], itm_name)
            self.assertEqual((1, 3), struct.unpack_from("<HH", ab.raw, 0x22), itm_name)
            dmg = [e for e in ab.effects if e.opcode == 12][0]
            kb = [e for e in ab.effects if e.opcode == 235][0]
            self.assertEqual((3, 0, 5, 6, 0x01000002, 0, 0x100), (dmg.power, dmg.parameter1, dmg.dice_number, dmg.dice_size, dmg.save_type, dmg.save_bonus, dmg.special & 0x100))
            self.assertEqual((3, 0x00000002, 0), (kb.power, kb.save_type, kb.save_bonus))
            desc = tlk_texts[itm.identified_description]
            self.assertIn("Save vs. Breath for half", desc)
            self.assertIn("Save vs. Breath negates", desc)
            self.assertIn("Casting Time: 3", desc)
        self.assertIn("Crushing Resistance: +25%", tlk_texts[ItmFile.from_bytes(snap["C0AUTT09.ITM"]).identified_description])

        # 4. Store caps & infinite=0
        self.assertEqual([("POTN13", 1, 0, 0, 1, 0), ("POTN08", 1, 0, 0, 10, 1)], _sto_rows(snap["STO4905.STO"]))
        self.assertEqual([("POTN13", 1, 0, 0, 1, 0)], _sto_rows(snap["STO1115.STO"]))
        self.assertEqual([("POTN26", 1, 0, 0, 1, 0), ("RING20", 5, 0, 0, 1, 0)], _sto_rows(snap["HIGHHEDG.STO"]))
        self.assertEqual([("POTN13", 1, 0, 0, 2, 0), ("POTN26", 1, 0, 0, 1, 0), ("POTN27", 1, 0, 0, 2, 0)], _sto_rows(snap["STO0703.STO"]))
        self.assertEqual([("POTN26", 1, 0, 0, 2, 0)], _sto_rows(snap["STO3201.STO"]))
        self.assertEqual([("POTN13", 1, 0, 0, 3, 0), ("POTN26", 1, 0, 0, 3, 0), ("POTN27", 1, 0, 0, 3, 0)], _sto_rows(snap["BDBELEG3.STO"]))
        self.assertEqual([("POTN27", 0, 0, 0, 3, 0)], _sto_rows(snap["BDTHIRRI.STO"]))
        self.assertEqual([("POTN13", 1, 0, 0, 3, 0), ("BDAMUL21", 5, 0, 0, 1, 0)], _sto_rows(snap["BDSORCSC.STO"]))
        self.assertEqual([("AMUL01", 2, 0, 0, 1, 0), ("RING20", 5, 0, 0, 1, 0)], _sto_rows(snap["TRCAR04.STO"]))

        # 5. OH3000.ARE & BG0514.ARE
        self.assertEqual([("POTN13", 1), ("POTN08", 0), ("POTN08", 2), ("SCRL1G", 1)], _are_items(snap["OH3000.ARE"]))
        self.assertEqual([("POTN13", 3), ("AMUL01", 5)], _are_items(snap["BG0514.ARE"]))

        # 6. Hostile CRE scarcity vs non-hostile untouched
        self.assertEqual(
            [("POTN13", 1, 0x02), ("POTN13", 2, 0x0a), ("POTN26", 1, 0x02), ("RING20", 5, 0)],
            _cre_items(snap["HOSTILE1.CRE"]),
        )
        self.assertEqual(
            [("POTN27", 1, 0x03), ("POTN27", 3, 0x0a), ("AMUL01", 5, 0)],
            _cre_items(snap["HOSTILE2.CRE"]),
        )
        self.assertEqual([("POTN13", 5, 0), ("RING20", 50, 0)], _cre_items(snap["ALLY1.CRE"]))

        # 7. EEex CBRWND installed
        self.assertEqual((LUA_DIR / "CBRWND.lua").read_bytes(), snap["CBRWND.LUA"])
        self.assertEqual((LUA_DIR / "M_CBRWND.lua").read_bytes(), snap["M_CBRWND.LUA"])

        # 8. Uninstall restores all bytes cleanly
        code_u, out_u = run_public(g, 229, uninstall=True)
        self.assertEqual(0, code_u, out_u)
        restored = g.snapshot()
        for k, orig in g.original.items():
            self.assertEqual(orig, restored[k], f"{k} differed after uninstall")
        for created in ("CBRWND.LUA", "M_CBRWND.LUA"):
            self.assertNotIn(created, restored)

    def test_we_overwrite_on_altered_inputs_and_absent_optional_targets(self):
        res = self._base_resources(include_optional=False, include_eeex=False)
        # Altered POTN13 (no op12), duplicate op12 on POTN26, missing op235 on RING33, wrong depletion on RING20
        res["POTN13.ITM"] = _itm([_ab(target=4, speed=7, effects=(SplEffect(opcode=174, target=1, resource="SND"),))])
        res["POTN26.ITM"] = _itm([_ab(target=4, speed=9, effects=(
            SplEffect(opcode=12, target=2, power=9, parameter1=99, parameter2=0x80000, dice_number=10, dice_size=10, save_type=0, special=0),
            SplEffect(opcode=12, target=2, power=9, parameter1=99, parameter2=0x80000, dice_number=10, dice_size=10, save_type=0, special=0),
        ))])
        res["RING20.ITM"] = _itm([_ab(target=1, speed=0, charges=99, depletion=3, effects=())], item_type=10)
        res["RING33.ITM"] = _itm([_ab(target=1, speed=0, charges=9, depletion=1, effects=())], item_type=10)

        g = self._game(res)
        code, out = run_public(g, 229)
        self.assertEqual(0, code, out)
        self.assertNotIn("INSTALLED WITH WARNINGS", out)
        snap = g.snapshot()

        p13 = ItmFile.from_bytes(snap["POTN13.ITM"])
        self.assertEqual(2, struct.unpack_from("<H", p13.abilities[0].raw, 0x12)[0])
        self.assertEqual([174, 12], [e.opcode for e in p13.abilities[0].effects])
        self.assertEqual((3, 6, 0x01000002), (p13.abilities[0].effects[1].dice_number, p13.abilities[0].effects[1].dice_size, p13.abilities[0].effects[1].save_type))

        p26 = ItmFile.from_bytes(snap["POTN26.ITM"])
        self.assertEqual(1, len([e for e in p26.abilities[0].effects if e.opcode == 12]))
        dmg26 = p26.abilities[0].effects[0]
        self.assertEqual((3, 0, 4, 6, 0x01000001, 0x100), (dmg26.power, dmg26.parameter1, dmg26.dice_number, dmg26.dice_size, dmg26.save_type, dmg26.special & 0x100))

        r20 = ItmFile.from_bytes(snap["RING20.ITM"])
        self.assertEqual((3, 5, 1), (struct.unpack_from("<H", r20.abilities[0].raw, 0x12)[0], *struct.unpack_from("<HH", r20.abilities[0].raw, 0x22)))
        self.assertEqual((2, 6, 0x01000001), (r20.abilities[0].effects[0].dice_number, r20.abilities[0].effects[0].dice_size, r20.abilities[0].effects[0].save_type))

        r33 = ItmFile.from_bytes(snap["RING33.ITM"])
        self.assertEqual((3, 1, 3), (struct.unpack_from("<H", r33.abilities[0].raw, 0x12)[0], *struct.unpack_from("<HH", r33.abilities[0].raw, 0x22)))
        self.assertEqual([12, 235], [e.opcode for e in r33.abilities[0].effects])
        self.assertNotIn("CBRWND.LUA", snap)

    def test_coexists_with_component_225_both_install_orders(self):
        # Order A: 225 -> 229, uninstall 229 keeps 225's CBRWND, uninstall 225 removes it.
        res = self._base_resources(include_optional=True, include_eeex=True)
        res["SPWI304.SPL"] = SplFile(abilities=(SplAbility(required_level=1, target=4, projectile=38, effects=()),)).to_bytes()
        g_a = self._game(res)
        self.assertEqual(0, run_public(g_a, 225)[0])
        c2, o2 = run_public(g_a, 229)
        self.assertEqual(0, c2, o2)
        self.assertEqual((LUA_DIR / "CBRWND.lua").read_bytes(), g_a.snapshot()["CBRWND.LUA"])
        self.assertEqual(0, run_public(g_a, 229, uninstall=True)[0])
        self.assertIn("CBRWND.LUA", g_a.snapshot())
        self.assertEqual(0, run_public(g_a, 225, uninstall=True)[0])
        self.assertNotIn("CBRWND.LUA", g_a.snapshot())

        # Order B: 229 -> 225, uninstall both cleanly.
        g_b = self._game(res)
        self.assertEqual(0, run_public(g_b, 229)[0])
        c4, o4 = run_public(g_b, 225)
        self.assertEqual(0, c4, o4)
        self.assertEqual((LUA_DIR / "CBRWND.lua").read_bytes(), g_b.snapshot()["CBRWND.LUA"])
        self.assertEqual(0, run_public(g_b, 225, uninstall=True)[0])
        self.assertIn("CBRWND.LUA", g_b.snapshot())
        self.assertEqual(0, run_public(g_b, 229, uninstall=True)[0])
        self.assertNotIn("CBRWND.LUA", g_b.snapshot())

    def test_lupa_cbrwnd_blocks_blast_item_rebuy(self):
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
        g["_py_fetchStr"] = lambda idn: "Ribald Barterman"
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
        storeScreen = {
            IsContainer = function() return false end,
            GetStoreName = function() return 100 end,
            IsBuyItemButtonClickable = function() return true end,
            OnBuyItemButtonClick = function() _py_onBuy() end,
            OnSellItemButtonClick = function() _py_onSell() end,
        }
        store = {
            storeItems = { { highlight = 1, item = { res = "RING20" } } },
            groupItems = { { highlight = 1, item = { res = "RING20" } } },
        }
        """)
        lua.execute((LUA_DIR / "M_CBRWND.lua").read_text(encoding="utf-8"))
        for fn in inits:
            fn()

        ss = g["storeScreen"]
        for blast_res in ("RING20", "AMUL01", "BDAMUL21"):
            g["store"]["storeItems"][1]["item"]["res"] = blast_res
            g["store"]["groupItems"][1]["item"]["res"] = blast_res
            self.assertTrue(ss.IsBuyItemButtonClickable(ss), blast_res)
            ss.OnSellItemButtonClick(ss)
            self.assertFalse(ss.IsBuyItemButtonClickable(ss), blast_res)
            ss.OnBuyItemButtonClick(ss)
        self.assertEqual([], buys)
        self.assertEqual(3, len(sells))
        self.assertTrue(any("finite blast items" in d.lower() for d in displays))

        # Unrelated ring remains buyable
        g["store"]["storeItems"][1]["item"]["res"] = "RING06"
        self.assertTrue(ss.IsBuyItemButtonClickable(ss))


if __name__ == "__main__":
    unittest.main()
