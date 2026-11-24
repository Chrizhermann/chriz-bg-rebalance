"""Real WeiDU tests for Component 228 (Slayer & Ascension Ravager rebalance)."""
from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from tests.ie_formats import ItmFile, SplAbility, SplEffect, SplFile
from tests.test_cloud_forms import Game
from tests.test_improved_haste_gaps import _itm_ab
from tests.test_release_components import run_public


def _finslay(mr: int, pr: int, regen: int = 5, hp: int = 250):
    hdr = bytearray(0x72)
    struct.pack_into("<H", hdr, 0x1c, 20)
    ge = [
        SplEffect(opcode=98, target=1, parameter1=regen, parameter2=2, timing=2),
        SplEffect(opcode=18, target=1, parameter1=hp, parameter2=0, timing=2),
        SplEffect(opcode=166, target=1, parameter1=mr, parameter2=1, timing=2),
    ] + [SplEffect(opcode=op, target=1, parameter1=pr, parameter2=1, timing=2) for op in range(86, 90)]
    return ItmFile(
        global_effects=tuple(ge),
        abilities=(_itm_ab(target=1, projectile=1, effects=()),),
        header_raw=bytes(hdr),
    ).to_bytes()


def _transform_spl(finb_res: str):
    effects = [
        SplEffect(opcode=321, target=2, timing=1, resource="SPIN823"),
        SplEffect(opcode=146, target=2, parameter2=1, timing=1, resource="SPINHUMS"),
        SplEffect(opcode=338, target=2, parameter1=16502, parameter2=2, timing=0, duration=96),
        SplEffect(opcode=12, target=2, parameter1=1, parameter2=0x10000000, timing=4, duration=22, save_type=0x03000000),
        SplEffect(opcode=12, target=2, parameter1=2, parameter2=0x10000000, timing=4, duration=28, save_type=0x03000000),
        SplEffect(opcode=146, target=1, parameter1=1, parameter2=1, timing=4, duration=6, resource=finb_res),
    ]
    return SplFile(abilities=(SplAbility(required_level=1, target=5, projectile=1, effects=tuple(effects)),)).to_bytes()


def _end_spl(resrefs=("SPIN823",)):
    effects = [SplEffect(opcode=321, target=1, parameter2=2, timing=1, resist_dispel=3, resource=r) for r in resrefs]
    effects.append(SplEffect(opcode=135, target=1, timing=0, duration=3666000))
    return SplFile(abilities=(SplAbility(required_level=1, target=5, projectile=1, effects=tuple(effects)),)).to_bytes()


class SlayerRavagerRebalanceTests(unittest.TestCase):
    def _game(self, resources):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-slayer-")
        self.addCleanup(tmp.cleanup)
        g = Game(Path(tmp.name), resources, public=True)
        (g.root / "WeiDU.log").write_text("")
        return g

    def test_slayer_ravager_burn_resistances_bugfixes_and_uninstall(self):
        resources = {
            "FINSLAY4.ITM": _finslay(75, 50, regen=5, hp=250),
            "FINSLAY3.ITM": _finslay(60, 30, regen=3, hp=200),
            "FINSLAY2.ITM": _finslay(50, 15, regen=2, hp=150),
            "SPIN823.SPL": _transform_spl("FINB10"),
            "SLAYER2.SPL": _transform_spl("FINB15"),
            "SLAYER3.SPL": _transform_spl("FINB20"),
            "SLAYER4.SPL": _transform_spl("FINB75"),
            "SPINHUMR.SPL": _end_spl(("SPIN823",)),
            "SPIN718.SPL": _end_spl(("SLAYER2", "SLAYER3", "SLAYER4", "SPIN823")),
            "SPIN667.SPL": _end_spl(("SLAYER2", "SLAYER3", "SLAYER4", "SPIN823")),
        }
        g = self._game(resources)
        code, out = run_public(g, 228)
        self.assertEqual(0, code, out)
        self.assertIn("SUCCESSFULLY INSTALLED", out)
        self.assertNotIn("INSTALLED WITH WARNINGS", out)

        snap = g.snapshot()

        # 1. FINSLAY2/3/4 MR smoothed; FINSLAY4 stays at 50% PR, +250 HP, 5 HP/s regen
        f4 = ItmFile.from_bytes(snap["FINSLAY4.ITM"]).global_effects
        self.assertEqual([60], [e.parameter1 for e in f4 if e.opcode == 166])
        self.assertEqual([50, 50, 50, 50], [e.parameter1 for e in f4 if 86 <= e.opcode <= 89])
        self.assertEqual([5], [e.parameter1 for e in f4 if e.opcode == 98])
        self.assertEqual([250], [e.parameter1 for e in f4 if e.opcode == 18])

        f3 = ItmFile.from_bytes(snap["FINSLAY3.ITM"]).global_effects
        self.assertEqual([50], [e.parameter1 for e in f3 if e.opcode == 166])
        self.assertEqual([30, 30, 30, 30], [e.parameter1 for e in f3 if 86 <= e.opcode <= 89])

        f2 = ItmFile.from_bytes(snap["FINSLAY2.ITM"]).global_effects
        self.assertEqual([40], [e.parameter1 for e in f2 if e.opcode == 166])
        self.assertEqual([15, 15, 15, 15], [e.parameter1 for e in f2 if 86 <= e.opcode <= 89])

        # 2. Burn schedules + 4x op321 + FINB* target=2
        expected_burn = {
            "SLAYER4.SPL": [(18, 15), (24, 30), (30, 50), (36, 75), (42, 105), (48, 145), (54, 200), (60, 320), (66, 500), (72, 900), (78, 1500), (84, 3000), (90, 6000)],
            "SLAYER3.SPL": [(18, 10), (24, 20), (30, 35), (36, 55), (42, 85), (48, 130), (54, 200), (60, 350), (66, 700), (72, 1500), (78, 3000)],
            "SLAYER2.SPL": [(18, 10), (24, 20), (30, 35), (36, 55), (42, 85), (48, 130), (54, 200), (60, 350), (66, 700), (72, 1500), (78, 3000)],
            "SPIN823.SPL": [(12, 8), (18, 16), (24, 30), (30, 50), (36, 80), (42, 130), (48, 220), (54, 400), (60, 800), (66, 2000)],
        }
        for spl_name, curve in expected_burn.items():
            fxs = SplFile.from_bytes(snap[spl_name]).abilities[0].effects
            op321_res = {e.resource for e in fxs[:4] if e.opcode == 321}
            self.assertEqual({"SPIN823", "SLAYER2", "SLAYER3", "SLAYER4"}, op321_res, spl_name)
            finb = [e for e in fxs if e.opcode == 146 and e.resource.startswith("FINB")]
            self.assertTrue(all(e.target == 2 for e in finb), spl_name)
            burn = [(e.duration, e.parameter1) for e in fxs if e.opcode == 12]
            self.assertEqual(curve, burn, spl_name)
            self.assertTrue(all(e.parameter2 == 0x10000000 and e.save_type == 0x03000000 and e.timing == 4 for e in fxs if e.opcode == 12))

        # 3. CBRSLYBO.SPL built & wired ONLY onto SPIN718 and SPIN667, NEVER SPINHUMR
        bo = SplFile.from_bytes(snap["CBRSLYBO.SPL"]).abilities[0].effects
        self.assertEqual([-3], [e.parameter1 for e in bo if e.opcode == 0])
        self.assertEqual([-3], [e.parameter1 for e in bo if e.opcode == 54])
        self.assertEqual([-3] * 5, [e.parameter1 for e in bo if 33 <= e.opcode <= 37])
        self.assertEqual([6], [e.parameter1 for e in bo if e.opcode == 93])
        self.assertEqual([(0, 12), (1, 12)], sorted((e.parameter2, e.duration) for e in bo if e.opcode == 145))
        self.assertEqual({"SPIN822", "FINSLS2", "FINSLS3", "FINSLS4"}, {e.resource for e in bo if e.opcode == 206})
        self.assertTrue(all(e.duration == 30 for e in bo if e.opcode == 206))

        for end_name in ("SPIN718.SPL", "SPIN667.SPL"):
            fxs = SplFile.from_bytes(snap[end_name]).abilities[0].effects
            self.assertEqual({"SPIN823", "SLAYER2", "SLAYER3", "SLAYER4"}, {e.resource for e in fxs if e.opcode == 321})
            self.assertTrue(any(e.opcode == 146 and e.resource == "CBRSLYBO" and e.target == 1 for e in fxs))

        humr_fxs = SplFile.from_bytes(snap["SPINHUMR.SPL"]).abilities[0].effects
        self.assertEqual({"SPIN823", "SLAYER2", "SLAYER3", "SLAYER4"}, {e.resource for e in humr_fxs if e.opcode == 321})
        self.assertFalse(any(e.resource == "CBRSLYBO" for e in humr_fxs))

        # Clean uninstall
        code_u, out_u = run_public(g, 228, uninstall=True)
        self.assertEqual(0, code_u, out_u)
        self.assertNotIn("CBRSLYBO.SPL", g.snapshot())


if __name__ == "__main__":
    unittest.main()
