"""Real WeiDU tests for Component 226 (POTN33/34/35 & SCRL07 Phase-1 removal)."""
from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from tests.ie_formats import ItmFile, SplAbility, SplEffect, SplFile
from tests.test_challenge_arrows_scarcity import _are, _are_items, _cre, _cre_items
from tests.test_cloud_forms import Game
from tests.test_emotion_hope_courage_installer import _store, _store_entries
from tests.test_improved_haste_gaps import _itm_ab
from tests.test_release_components import run_public


SPLPROT_TEXT = (
    "2DA V1.0\n"
    "0\n"
    "        STAT VALUE RELATION\n"
    "0_EA>=0 0x10a 0 4\n"
    "1_GENERAL=UNDEAD 0x10b 4 1\n"
)

SPLSTATE_TEXT = "IDS V1.0\n66 MINOR_GLOBE\n"


def _potion(effects):
    hdr = bytearray(0x72)
    struct.pack_into("<H", hdr, 0x1c, 9) # Potion
    return ItmFile(
        abilities=(_itm_ab(target=5, projectile=1, effects=tuple(effects)),),
        header_raw=bytes(hdr),
    ).to_bytes()


class MagicPotionsAndScrollsTests(unittest.TestCase):
    def _game(self, resources):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-magic-pot-")
        self.addCleanup(tmp.cleanup)
        g = Game(Path(tmp.name), resources, public=True)
        (g.root / "WeiDU.log").write_text("")
        return g

    def _base_resources(self, *, include_spwi406=True):
        res = {
            "SPELL.IDS": b"IDS V1.0\n",
            "SPLPROT.2DA": SPLPROT_TEXT.encode("ascii"),
            "SPLSTATE.IDS": SPLSTATE_TEXT.encode("ascii"),
            "TRIGGER.IDS": b"IDS V1.0\n0x4001 True()\n",
            "ACTION.IDS": b"IDS V1.0\n82 CreateItem(S:ResRef*,I:Usage1*,I:Usage2*,I:Usage3*)\n",
            "OBJECT.IDS": b"IDS V1.0\n0 Nothing\n",
            "POTN33.ITM": _potion([
                SplEffect(opcode=102, target=1, parameter1=5, duration=30),
                SplEffect(opcode=282, target=1, parameter1=5, duration=30),
            ]),
            "POTN34.ITM": _potion([
                SplEffect(opcode=166, target=1, parameter1=50, parameter2=0, duration=600),
                SplEffect(opcode=142, target=1, parameter2=63, duration=600),
            ]),
            "POTN35.ITM": _potion([
                SplEffect(opcode=33, target=1, parameter1=20, duration=180),
                SplEffect(opcode=34, target=1, parameter1=20, duration=180),
                SplEffect(opcode=35, target=1, parameter1=20, duration=180),
                SplEffect(opcode=36, target=1, parameter1=20, duration=180),
                SplEffect(opcode=37, target=1, parameter1=20, duration=180),
                SplEffect(opcode=27, target=1, parameter1=50, duration=180),
                SplEffect(opcode=31, target=1, parameter1=50, duration=180),
                SplEffect(opcode=142, target=1, parameter2=15, duration=180),
            ]),
            "SCRL07.ITM": _potion([SplEffect(opcode=102, target=2, parameter1=9, duration=600)]),
            "HIGHHEDG.STO": _store((
                ("SCRL07", b"\x00" * 20),
                ("POTN08", b"\x01" * 20),
            )),
            "BG0138.ARE": _are([("SCRL07", 1)]),
            "BENTAN.CRE": _cre([("SCRL07", 1, 0)], ea=128),
            "DIARMID.CRE": _cre([("SCRL07", 1, 0)], ea=128),
            "FL28T1.BCS": (
                b'SC\nCR\nCO\nTR\n16385 0 0 0 0 "" "" OB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\nTR\nCO\nRS\nRE\n100AC\n'
                b'82OB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\nOB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\n'
                b'OB\n0 0 0 0 0 0 0 0 0 0 0 0 ""OB\n'
                b'1 0 0 0 0"scrl07" "" AC\nRE\nRS\nCR\nSC\n'
            ),
        }
        if include_spwi406:
            res["SPWI406.SPL"] = SplFile(abilities=(SplAbility(required_level=1, target=5, projectile=1, effects=(
                SplEffect(opcode=321, target=1, timing=1, resource="SPWI406"),
                SplEffect(opcode=102, target=1, parameter1=1, duration=120),
                SplEffect(opcode=102, target=1, parameter1=2, duration=120),
                SplEffect(opcode=102, target=1, parameter1=3, duration=120),
            )),)).to_bytes()
        return res

    def test_potn33_potn34_potn35_scrl07_and_uninstall(self):
        g = self._game(self._base_resources(include_spwi406=True))
        code, out = run_public(g, 226)
        self.assertEqual(0, code, out)
        self.assertIn("SUCCESSFULLY INSTALLED", out)
        self.assertNotIn("INSTALLED WITH WARNINGS", out)
        snap = g.snapshot()

        # POTN33 casts Minor Globe (SPWI406)
        p33 = ItmFile.from_bytes(snap["POTN33.ITM"])
        self.assertEqual(
            [(321, "POTN33"), (146, "SPWI406")],
            [(e.opcode, e.resource.upper()) for e in p33.abilities[0].effects],
        )

        # POTN34 checks STAT 18 >= 50 via op318 before op166 flat Set (p1=50, p2=1)
        splprot_lines = snap["SPLPROT.2DA"].decode().splitlines()
        self.assertTrue(any(l.split()[1:4] == ["18", "50", "4"] for l in splprot_lines[3:] if len(l.split()) >= 4))
        p34 = ItmFile.from_bytes(snap["POTN34.ITM"])
        fx34 = p34.abilities[0].effects
        self.assertEqual(318, fx34[0].opcode)
        self.assertEqual("POTN34", fx34[0].resource.upper())
        mr = [e for e in fx34 if e.opcode == 166][0]
        self.assertEqual((50, 1, 600), (mr.parameter1, mr.parameter2, mr.duration))
        self.assertEqual(142, fx34[-1].opcode)

        # POTN35 has +5 all saves, preserves 50% damage resistance & 180s duration
        p35 = ItmFile.from_bytes(snap["POTN35.ITM"])
        fx35 = p35.abilities[0].effects
        saves = [e for e in fx35 if 33 <= e.opcode <= 37]
        self.assertEqual(5, len(saves))
        for s in saves:
            self.assertEqual((5, 0, 180), (s.parameter1, s.parameter2, s.duration))
        self.assertEqual(2, len([e for e in fx35 if e.opcode in (27, 31) and e.parameter1 == 50]))

        # SCRL07 removed from stores, swapped in ARE/BENTAN/CIR, locked on DIARMID
        self.assertEqual(["POTN08"], [e[:8].split(b"\0", 1)[0].decode("ascii").upper() for e in _store_entries(snap["HIGHHEDG.STO"])])
        self.assertEqual([("POTN33", 1)], _are_items(snap["BG0138.ARE"]))
        self.assertEqual([("POTN33", 1, 0)], _cre_items(snap["BENTAN.CRE"]))
        self.assertEqual([("SCRL07", 1, 0x0a)], _cre_items(snap["DIARMID.CRE"]))
        self.assertIn('"potn33"', snap["FL28T1.BCS"].decode("latin1").lower())

        # Uninstall restores originals byte-for-byte
        code, uout = run_public(g, 226, uninstall=True)
        self.assertEqual(0, code, uout)
        restored = g.snapshot()
        for k, orig in g.original.items():
            self.assertEqual(orig, restored[k], f"{k} differed after uninstall")

    def test_inline_minor_globe_fallback_and_330_coexistence_both_orders(self):
        # Order A: 226 -> 330 (without SPWI406 present so POTN33 uses inline Minor Globe)
        g_a = self._game(self._base_resources(include_spwi406=False))
        c1, o1 = run_public(g_a, 226)
        self.assertEqual(0, c1, o1)
        p33_inline = ItmFile.from_bytes(g_a.snapshot()["POTN33.ITM"]).abilities[0].effects
        self.assertEqual([1, 2, 3], [e.parameter1 for e in p33_inline if e.opcode == 102])
        c2, o2 = run_public(g_a, 330)
        self.assertEqual(0, c2, o2)
        self.assertNotIn("INSTALLED WITH WARNINGS", o2)

        # Order B: 330 -> 226 (226 preserves 330's potion_uniqueness op321 controls!)
        g_b = self._game(self._base_resources(include_spwi406=True))
        self.assertEqual(0, run_public(g_b, 330)[0])
        c3, o3 = run_public(g_b, 226)
        self.assertEqual(0, c3, o3)
        snap_b = g_b.snapshot()
        p34_b = ItmFile.from_bytes(snap_b["POTN34.ITM"]).abilities[0].effects
        self.assertEqual(318, p34_b[0].opcode)
        self.assertTrue(any(e.opcode == 166 and e.parameter1 == 50 and e.parameter2 == 1 for e in p34_b))
        p35_b = ItmFile.from_bytes(snap_b["POTN35.ITM"]).abilities[0].effects
        self.assertEqual([5, 5, 5, 5, 5], [e.parameter1 for e in p35_b if 33 <= e.opcode <= 37])


if __name__ == "__main__":
    unittest.main()
