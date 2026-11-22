"""Real WeiDU tests for Component 221 (Wish & item Improved Haste gaps)."""
from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from tests.ie_formats import ItmAbility, ItmFile, SplAbility, SplEffect, SplFile
from tests.test_cloud_forms import Game
from tests.test_release_components import run_public


def _itm_ab(*, attack_type=3, target=5, projectile=1, effects=()):
    raw = bytearray(56)
    raw[0] = attack_type
    raw[12] = target
    struct.pack_into("<H", raw, 0x2A, projectile)
    return ItmAbility(effects=tuple(effects), raw=bytes(raw))


def _spl(effects, *, target=1, projectile=1, abilities_extra=()):
    return SplFile(
        abilities=(SplAbility(required_level=1, target=target, projectile=projectile, effects=tuple(effects)),)
        + tuple(abilities_extra)
    ).to_bytes()


def _itm(abilities, *, equipped=()):
    return ItmFile(
        abilities=tuple(abilities),
        global_effects=tuple(equipped),
    ).to_bytes()


def _base_resources(*, sr_style=True):
    ih_effs = [
        SplEffect(opcode=176 if sr_style else 141, target=2, parameter1=6 if sr_style else 0, duration=60 if sr_style else 0),
        SplEffect(opcode=1 if sr_style else 16, target=2, parameter1=1 if sr_style else 0, parameter2=0 if sr_style else 1, duration=60),
        SplEffect(opcode=142, target=2, parameter2=110, duration=60),
        SplEffect(opcode=321, target=2, resource="SPWI613"),
        SplEffect(opcode=206, target=2, parameter1=0, duration=60, resource="SPWI305"),
        SplEffect(opcode=206, target=2, parameter1=0, duration=60, resource="SPWI613"),
    ]
    res = {
        "SPELL.IDS": b"IDS V1.0\n2613 WIZARD_IMPROVED_HASTE\n2305 WIZARD_HASTE\n",
        "SPWI613.SPL": _spl(ih_effs, target=4 if sr_style else 2, projectile=158 if sr_style else 1),
        "SPWI305.SPL": _spl([
            SplEffect(opcode=16, target=2, parameter2=0, duration=60),
            SplEffect(opcode=206, target=2, duration=60, resource="SPWI613"),
            SplEffect(opcode=206, target=2, duration=60, resource="SPWI305"),
        ], target=4, projectile=158),
        "BRAC16.ITM": _itm([
            _itm_ab(target=5, projectile=1, effects=(
                SplEffect(opcode=16, target=1, parameter2=1, duration=20),
            )),
        ]),
        "RING39.ITM": _itm(
            [
                _itm_ab(target=5, projectile=1, effects=(
                    SplEffect(opcode=20, target=1, duration=3600),
                )),
                _itm_ab(target=5, projectile=1, effects=(
                    SplEffect(opcode=324, target=1, parameter1=138, parameter2=110, resource="RING39"),
                    SplEffect(opcode=221, target=1, parameter1=9, parameter2=21, duration=10),
                    SplEffect(opcode=16, target=1, parameter2=1, duration=10),
                    SplEffect(opcode=142, target=1, parameter2=110, duration=10),
                )),
            ],
            equipped=(SplEffect(opcode=10, target=1, parameter1=2, timing=2),),
        ),
        "AMUL26.ITM": _itm(
            [_itm_ab(target=5, projectile=1, effects=(SplEffect(opcode=146, target=1, resource="SpWi613", timing=1),))],
            equipped=(SplEffect(opcode=176, target=1, parameter1=2, timing=2),),
        ),
        "CLCK31.ITM": _itm(
            [
                _itm_ab(target=5, projectile=1, effects=(SplEffect(opcode=146, target=1, resource="SpWi613", timing=9),)),
                _itm_ab(target=5, projectile=1, effects=(SplEffect(opcode=146, target=1, resource="SpWi405", timing=9),)),
            ],
            equipped=(SplEffect(opcode=0, target=1, parameter1=2, timing=2),),
        ),
        "BOW20.ITM": _itm(
            [
                _itm_ab(attack_type=4, target=1, projectile=1, effects=()),
                _itm_ab(target=5, projectile=1, effects=(SplEffect(opcode=146, target=1, resource="SpWi613", timing=9),)),
            ],
            equipped=(SplEffect(opcode=7, target=1, parameter1=1, timing=2),),
        ),
        "BOW21.ITM": _itm(
            [
                _itm_ab(attack_type=4, target=1, projectile=1, effects=()),
                _itm_ab(target=5, projectile=1, effects=(SplEffect(opcode=146, target=1, resource="SpWi613", timing=9),)),
            ],
            equipped=(SplEffect(opcode=7, target=1, parameter1=2, timing=2),),
        ),
    }
    for wres, wtgt in (("SPWISH36", 4), ("SPWISH37", 3), ("SPWISH40", 5)):
        res[wres + ".SPL"] = _spl([
            SplEffect(opcode=324, target=wtgt, parameter1=138, parameter2=110, resource=wres),
            SplEffect(opcode=221, target=wtgt, parameter1=9, parameter2=21, duration=138),
            SplEffect(opcode=16, target=wtgt, power=9, parameter2=1, duration=138),
            SplEffect(opcode=141, target=wtgt, timing=1),
            SplEffect(opcode=206, target=wtgt, duration=138, resource="spra301"),
            SplEffect(opcode=206, target=wtgt, duration=138, resource="SPWI305"),
            SplEffect(opcode=206, target=2, duration=90, resource="SPCL521"),
        ])
    return res


class ImprovedHasteGapsTests(unittest.TestCase):
    def _game(self, resources):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-ih-gaps-")
        self.addCleanup(tmp.cleanup)
        g = Game(Path(tmp.name), resources, public=True)
        (g.root / "WeiDU.log").write_text("")
        return g

    def _install(self, g, comp):
        code, out = run_public(g, comp)
        self.assertEqual(0, code, out)
        self.assertIn("SUCCESSFULLY INSTALLED", out)
        self.assertNotIn("INSTALLED WITH WARNINGS", out)
        return out

    def test_closes_all_wish_and_item_gaps_idempotently_and_uninstalls(self):
        g = self._game(_base_resources(sr_style=True))
        self._install(g, 221)
        snap = g.snapshot()

        # Verify self-only helpers CBRBIH (20s), CBRIHG (10s), CBRIHS (138s).
        for helper, expected_dur in (("CBRBIH", 20), ("CBRIHG", 10), ("CBRIHS", 138)):
            spl = SplFile.from_bytes(snap[helper + ".SPL"])
            self.assertEqual(1, len(spl.abilities))
            ab = spl.abilities[0]
            self.assertEqual((5, 1), (ab.target, ab.projectile))
            ops = [e.opcode for e in ab.effects]
            self.assertNotIn(16, ops)
            self.assertNotIn(317, ops)
            aprs = [e for e in ab.effects if e.opcode == 1]
            self.assertEqual(1, len(aprs))
            self.assertEqual((1, 0, expected_dur), (aprs[0].parameter1, aprs[0].parameter2, aprs[0].duration))
            for e in ab.effects:
                self.assertEqual(1, e.target, f"{helper} effect {e.opcode} leaked target={e.target}")
            guards = [e.resource.upper() for e in ab.effects if e.opcode == 206]
            self.assertEqual(helper, guards[-1], f"{helper} self-guard must be last")
            for must_block in ("CBRBIH", "CBRIHG", "CBRIHS", "SPWI613", "SPWI305", "SPWISH36", "SPWISH37", "SPWISH40"):
                self.assertIn(must_block, guards)

        # RING39: ab0 Invisibility & equipped CON intact; ab1 -> CBRIHG keeping op324.
        ring = ItmFile.from_bytes(snap["RING39.ITM"])
        self.assertEqual(20, ring.abilities[0].effects[0].opcode)
        self.assertEqual(3600, ring.abilities[0].effects[0].duration)
        self.assertEqual(1, len(ring.global_effects))
        self.assertEqual(10, ring.global_effects[0].opcode)
        ring_ab1 = ring.abilities[1]
        self.assertEqual(5, ring_ab1.raw[12])
        self.assertEqual(324, ring_ab1.effects[0].opcode)
        self.assertEqual([(146, "CBRIHG")], [(e.opcode, e.resource.upper()) for e in ring_ab1.effects[1:]])

        # AMUL26, CLCK31, BOW20, BOW21: only Haste abilities become op146 CBRIHS; no party AoE leak.
        amul = ItmFile.from_bytes(snap["AMUL26.ITM"])
        self.assertEqual(5, amul.abilities[0].raw[12])
        self.assertEqual([(146, "CBRIHS")], [(e.opcode, e.resource.upper()) for e in amul.abilities[0].effects])
        self.assertEqual(1, len(amul.global_effects))

        clck = ItmFile.from_bytes(snap["CLCK31.ITM"])
        self.assertEqual([(146, "CBRIHS")], [(e.opcode, e.resource.upper()) for e in clck.abilities[0].effects])
        self.assertEqual([(146, "SPWI405")], [(e.opcode, e.resource.upper()) for e in clck.abilities[1].effects])
        self.assertEqual(1, len(clck.global_effects))

        for bow_name in ("BOW20.ITM", "BOW21.ITM"):
            bow = ItmFile.from_bytes(snap[bow_name])
            self.assertEqual(4, bow.abilities[0].raw[0])
            self.assertEqual((), bow.abilities[0].effects)
            self.assertEqual([(146, "CBRIHS")], [(e.opcode, e.resource.upper()) for e in bow.abilities[1].effects])

        # SPWISH36 (4), SPWISH37 (3), SPWISH40 (5)
        for wres, wtgt in (("SPWISH36", 4), ("SPWISH37", 3), ("SPWISH40", 5)):
            ws = SplFile.from_bytes(snap[wres + ".SPL"])
            fx = ws.abilities[0].effects
            self.assertFalse(any(e.opcode in (16, 317) for e in fx))
            apr = [e for e in fx if e.opcode == 1]
            self.assertEqual(1, len(apr))
            self.assertEqual((wtgt, 1, 0, 138), (apr[0].target, apr[0].parameter1, apr[0].parameter2, apr[0].duration))
            self.assertTrue(any(e.opcode == 176 and e.parameter1 == 6 and e.target == wtgt for e in fx))
            self.assertTrue(any(e.opcode == 142 and e.parameter2 == 110 and e.target == wtgt for e in fx))
            self.assertTrue(any(e.opcode == 324 and e.resource.upper() == wres and e.target == wtgt for e in fx))
            guards = {e.resource.upper(): e for e in fx if e.opcode == 206}
            self.assertEqual((2, 90), (guards["SPCL521"].target, guards["SPCL521"].duration))
            self.assertIn("SPRA301", guards)
            for req in ("SPWI613", "SPWI305", "CBRBIH", "CBRIHG", "CBRIHS", "SPWISH36", "SPWISH37", "SPWISH40"):
                self.assertIn(req, guards)

        # Mutual guards on SPWI613 and SPWI305
        for base_spell in ("SPWI613", "SPWI305"):
            bs = SplFile.from_bytes(snap[base_spell + ".SPL"])
            guards = [e.resource.upper() for e in bs.abilities[0].effects if e.opcode == 206]
            self.assertEqual(base_spell, guards[-1])
            for req in ("CBRBIH", "CBRIHG", "CBRIHS", "SPWISH36", "SPWISH37", "SPWISH40"):
                self.assertIn(req, guards)

        # Uninstall restores original bytes cleanly & removes helpers.
        code, uout = run_public(g, 221, uninstall=True)
        self.assertEqual(0, code, uout)
        restored = g.snapshot()
        for k, orig in g.original.items():
            self.assertEqual(orig, restored[k], f"{k} differed after uninstall")
        for helper in ("CBRBIH.SPL", "CBRIHG.SPL", "CBRIHS.SPL"):
            self.assertNotIn(helper, restored)

    def test_works_after_220_and_on_vanilla_spwi613_and_missing_optional_items(self):
        res = _base_resources(sr_style=False)
        for drop in ("BOW20.ITM", "BOW21.ITM", "CLCK31.ITM"):
            res.pop(drop)
        g = self._game(res)
        self._install(g, 220)
        self._install(g, 221)
        snap = g.snapshot()
        # Vanilla SPWI613 had no op176; CBRIHG & CBRIHS still provide op176 +6 movement.
        for helper in ("CBRIHG", "CBRIHS"):
            spl = SplFile.from_bytes(snap[helper + ".SPL"])
            self.assertTrue(any(e.opcode == 176 and e.parameter1 == 6 for e in spl.abilities[0].effects))
            self.assertTrue(any(e.opcode == 1 and e.parameter1 == 1 for e in spl.abilities[0].effects))

    def test_we_overwrite_without_spwi613_donor_and_mutated_wish(self):
        # Minimal fixture with missing SPWI613 donor and non-standard SPWISH36 / RING39.
        res = {
            "SPELL.IDS": b"IDS V1.0\n",
            "RING39.ITM": _itm([_itm_ab(target=5, projectile=1, effects=(
                SplEffect(opcode=317, target=1, parameter2=1, duration=10),
            ))]),
            "SPWISH36.SPL": _spl([
                SplEffect(opcode=139, target=4, parameter1=999),
            ]),
        }
        g = self._game(res)
        self._install(g, 221)
        snap = g.snapshot()
        ring = ItmFile.from_bytes(snap["RING39.ITM"])
        self.assertEqual([(146, "CBRIHG")], [(e.opcode, e.resource.upper()) for e in ring.abilities[0].effects])
        wish = SplFile.from_bytes(snap["SPWISH36.SPL"])
        self.assertTrue(any(e.opcode == 1 and e.parameter1 == 1 and e.target == 4 for e in wish.abilities[0].effects))
        self.assertTrue(any(e.opcode == 139 and e.parameter1 == 999 for e in wish.abilities[0].effects))


if __name__ == "__main__":
    unittest.main()
