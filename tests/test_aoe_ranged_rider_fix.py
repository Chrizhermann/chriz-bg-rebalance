"""Real WeiDU tests for Component 304 (AoE & Scorcher ranged on-hit rider fix)."""
from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from tests.ie_formats import ItmAbility, ItmFile, SplEffect, SplFile
from tests.test_cloud_forms import Game
from tests.test_release_components import run_public


PROJECTL_IDS = (
    b"IDS V1.0\r\n"
    b"0x0002 ARROWEX\r\n"
    b"0x0011 BULLETEX\r\n"
    b"0x003F WEB\r\n"
    b"0x005F TRAPSKUL\r\n"
    b"0x006C SCORCHER\r\n"
    b"0x00EF TSKULLNP\r\n"
)

MISSILE_IDS = (
    b"IDS V1.0\r\n"
    b"1 None\r\n"
    b"2 Arrow\r\n"
    b"3 Arrow_Exploding\r\n"
    b"4 Arrow_Flaming\r\n"
    b"12 Bolt\r\n"
    b"17 Bullet\r\n"
    b"18 Bullet_Exploding\r\n"
    b"64 Web\r\n"
    b"96 Trap_Skull\r\n"
    b"109 Scorcher\r\n"
    b"240 Trap_Skull_NP\r\n"
)


def _pro(
    *,
    ptype: int = 3,
    spd: int = 60,
    wav1: str = "TRA_10",
    wav2: str = "EFF_M21",
    pflags: int = 0xC7,
    tbam: str = "SPFLMARR",
    sbam: str = "SHSKULL",
    aflags: int = 0x24,
    trig: int = 150,
    exp: int = 200,
) -> bytes:
    buf = bytearray(0x300)
    buf[:8] = b"PRO V1.0"
    struct.pack_into("<HHH", buf, 0x08, ptype, spd, 2)
    buf[0x10:0x18] = wav1.encode("ascii").ljust(8, b"\0")
    buf[0x18:0x20] = wav2.encode("ascii").ljust(8, b"\0")
    struct.pack_into("<I", buf, 0x100, pflags)
    buf[0x104:0x10C] = tbam.encode("ascii").ljust(8, b"\0")
    buf[0x10C:0x114] = sbam.encode("ascii").ljust(8, b"\0")
    struct.pack_into("<IHH", buf, 0x200, aflags, trig, exp)
    return bytes(buf)


def _ranged_itm(
    *,
    projectile: int,
    effects: tuple[SplEffect, ...],
    launcher: int = 1,
    thac0: int = 0,
    dice_size: int = 6,
    dice_number: int = 1,
    melee_first: bool = False,
) -> bytes:
    header = bytearray(0x72)
    struct.pack_into("<H", header, 0x1C, 5 if launcher == 1 else 31)
    ab_ranged = bytearray(56)
    ab_ranged[0] = 2
    ab_ranged[2] = 1
    ab_ranged[12] = 1
    struct.pack_into("<H", ab_ranged, 0x0E, 50)
    struct.pack_into("<H", ab_ranged, 0x10, launcher)
    struct.pack_into("<hHHhH", ab_ranged, 0x14, thac0, dice_size, dice_number, 0, 4)
    struct.pack_into("<HHH", ab_ranged, 0x22, 1, 1, 0)
    struct.pack_into("<H", ab_ranged, 0x2A, projectile)

    abilities = []
    if melee_first:
        ab_melee = bytearray(56)
        ab_melee[0] = 1
        ab_melee[12] = 1
        abilities.append(ItmAbility(raw=bytes(ab_melee), effects=(SplEffect(opcode=12, target=2, parameter2=0x10000),)))
    abilities.append(ItmAbility(raw=bytes(ab_ranged), effects=effects))
    return ItmFile(abilities=tuple(abilities), header_raw=bytes(header)).to_bytes()


def _res_from_projectl(ids_bytes: bytes, sym: str) -> int:
    for line in ids_bytes.decode("ascii").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].upper() == sym.upper():
            return int(parts[0], 0) + 1
    raise AssertionError(f"{sym} missing from PROJECTL.IDS")


class AoeRangedRiderFixTests(unittest.TestCase):
    def _game(self, resources):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-aoe-rider-")
        self.addCleanup(tmp.cleanup)
        g = Game(Path(tmp.name), resources, public=True)
        (g.root / "WeiDU.log").write_text("")
        return g

    def _full_resources(self):
        return {
            "PROJECTL.IDS": PROJECTL_IDS,
            "MISSILE.IDS": MISSILE_IDS,
            "ARROWEX.PRO": _pro(tbam="SPFLMARR", exp=256, aflags=0),
            "BULLETEX.PRO": _pro(tbam="SPFIRSED", exp=256, aflags=0),
            "TRAPSKUL.PRO": _pro(tbam="SKLT", trig=150, exp=200, aflags=0x2D),
            "TSKULLNP.PRO": _pro(tbam="SKLT", trig=150, exp=75, aflags=0x6D),
            "WEB.PRO": _pro(tbam="WEBENTT", exp=190, aflags=0),
            "DWTROLFI.EFF": b"EFF V2.0" + b"\0" * 0x108,
            "AROW06.ITM": _ranged_itm(
                projectile=3, thac0=32767, launcher=1,
                effects=(
                    SplEffect(opcode=177, target=2, parameter1=129, parameter2=4, timing=1, resource="DWTROLFI"),
                    SplEffect(opcode=12, target=2, parameter2=0x80000, timing=1, dice_number=6, dice_size=6, save_type=0x1000001, special=0x100),
                ),
            ),
            "FRAG01.ITM": _ranged_itm(
                projectile=96, thac0=10, launcher=2, dice_number=0,
                effects=(
                    SplEffect(opcode=324, target=2, parameter2=63, resource="FRAG01"),
                    SplEffect(opcode=12, target=2, parameter2=0x80000, timing=1, dice_number=1, dice_size=12, save_type=0x1000000),
                ),
            ),
            "SECRET03.ITM": _ranged_itm(
                projectile=96, thac0=10, launcher=2, dice_number=0,
                effects=(
                    SplEffect(opcode=324, target=2, parameter2=63, resource="SECRET03"),
                    SplEffect(opcode=12, target=2, parameter2=0x80000, timing=1, dice_number=1, dice_size=12, save_type=0x1000000),
                ),
            ),
            "FRAGSAP.ITM": _ranged_itm(
                projectile=96, thac0=10, launcher=2, dice_number=0,
                effects=(
                    SplEffect(opcode=324, target=2, parameter2=63, resource="FRAGSAP"),
                    SplEffect(opcode=12, target=2, parameter2=0x80000, timing=1, dice_number=1, dice_size=12),
                ),
            ),
            "FLAM01.ITM": _ranged_itm(
                projectile=109, thac0=10, launcher=2, dice_number=0,
                effects=(
                    SplEffect(opcode=12, target=2, parameter2=0x80000, timing=1, dice_number=2, dice_size=12, save_type=0x1000002, special=0x100),
                ),
            ),
            "SECRET04.ITM": _ranged_itm(
                projectile=109, thac0=10, launcher=2, dice_number=0,
                effects=(
                    SplEffect(opcode=12, target=2, parameter2=0x80000, timing=1, dice_number=2, dice_size=12, save_type=0x1000002, special=0x100),
                ),
            ),
            "BOLT07.ITM": _ranged_itm(
                projectile=240, thac0=1, launcher=2, dice_size=2, dice_number=1,
                effects=(
                    SplEffect(opcode=324, target=2, parameter2=63, resource="BOLT07"),
                    SplEffect(opcode=45, target=2, timing=0, duration=12, save_type=1),
                ),
            ),
            "BULL07.ITM": _ranged_itm(
                projectile=18, thac0=0, launcher=3, dice_size=4, dice_number=1,
                effects=(
                    SplEffect(opcode=12, target=2, parameter2=0x80000, timing=1, dice_number=1, dice_size=6, save_type=1),
                ),
            ),
            "SORB.ITM": _ranged_itm(
                projectile=18, thac0=4, launcher=0, dice_number=0, melee_first=True,
                effects=(
                    SplEffect(opcode=12, target=2, parameter2=0x80000, timing=1, dice_number=6, dice_size=6, save_type=2, save_bonus=-4),
                ),
            ),
            "KUOBOLT3.ITM": _ranged_itm(
                projectile=64, thac0=0, launcher=2, dice_size=6, dice_number=2,
                effects=(
                    SplEffect(opcode=324, target=2, parameter1=0, parameter2=44, resource="KUOBOLT3"),
                    SplEffect(opcode=157, target=2, timing=0, duration=12, save_type=4, save_bonus=-2),
                ),
            ),
        }

    def test_fixes_all_ten_items_preserves_scorcher_and_uninstalls_cleanly(self):
        g = self._game(self._full_resources())
        code, out = run_public(g, 304)
        self.assertEqual(0, code, out)
        self.assertIn("SUCCESSFULLY INSTALLED", out)
        snap = g.snapshot()
        proj_ids = snap["PROJECTL.IDS"]

        expected = (
            ("AROW06", 4, "CBR304A6", "CBR304P1", 256, None),
            ("FRAG01", 12, "CBR304F1", "CBR304P2", 200, "FRAG01"),
            ("SECRET03", 12, "CBR304S3", "CBR304P3", 200, "SECRET03"),
            ("FRAGSAP", 12, "CBR304FS", "CBR304P4", 200, "FRAGSAP"),
            ("FLAM01", 12, "CBR304FL", None, None, None),
            ("SECRET04", 12, "CBR304S4", None, None, None),
            ("BOLT07", 12, "CBR304B7", "CBR304P7", 75, "BOLT07"),
            ("BULL07", 17, "CBR304BU", "CBR304P8", 256, None),
            ("SORB", 17, "CBR304SO", "CBR304P9", 256, None),
            ("KUOBOLT3", 12, "CBR304KB", "CBR304PA", 190, "KUOBOLT3"),
        )
        for item_res, single_proj, sub_res, pro_res, exp_rad, remapped_guard in expected:
            with self.subTest(item=item_res):
                itm = ItmFile.from_bytes(snap[f"{item_res}.ITM"])
                ranged = [ab for ab in itm.abilities if ab.raw[0] == 2]
                self.assertEqual(1, len(ranged))
                ab = ranged[0]
                self.assertEqual(single_proj, struct.unpack_from("<H", ab.raw, 0x2A)[0])
                self.assertEqual(1, len(ab.effects))
                fx = ab.effects[0]
                self.assertEqual((146, 2, 0, 0, 1, 1, 0, sub_res),
                                 (fx.opcode, fx.target, fx.power, fx.parameter1, fx.parameter2,
                                  fx.timing, fx.resist_dispel, fx.resource))

                spl = SplFile.from_bytes(snap[f"{sub_res}.SPL"])
                self.assertEqual(0, struct.unpack_from("<H", snap[f"{sub_res}.SPL"], 0x1C)[0])
                self.assertEqual(1, len(spl.abilities))
                sab = spl.abilities[0]
                self.assertEqual(32767, struct.unpack_from("<H", sab.raw, 0x0E)[0])
                sproj = struct.unpack_from("<H", sab.raw, 0x26)[0]
                if pro_res is None:
                    self.assertEqual(109, sproj)
                else:
                    self.assertEqual(_res_from_projectl(proj_ids, pro_res), sproj)
                    pro = snap[f"{pro_res}.PRO"]
                    self.assertEqual(255, struct.unpack_from("<H", pro, 0x0A)[0])
                    self.assertEqual(b"\0" * 8, pro[0x10:0x18])
                    self.assertEqual(b"\0" * 8, pro[0x104:0x10C])
                    self.assertEqual(b"\0" * 8, pro[0x10C:0x114])
                    self.assertEqual(exp_rad, struct.unpack_from("<H", pro, 0x206)[0])
                if remapped_guard is not None:
                    guards = [e.resource for e in sab.effects if e.opcode == 324]
                    self.assertEqual([sub_res], guards)
                    self.assertNotIn(remapped_guard, guards)

        # SORB melee header untouched
        sorb = ItmFile.from_bytes(snap["SORB.ITM"])
        self.assertEqual(1, sorb.abilities[0].raw[0])
        self.assertEqual(12, sorb.abilities[0].effects[0].opcode)

        # Reinstall idempotency
        code, rout = run_public(g, 304)
        self.assertEqual(0, code, rout)
        self.assertEqual(snap, g.snapshot())

        # Uninstall restores originals byte-for-byte
        code, uout = run_public(g, 304, uninstall=True)
        self.assertEqual(0, code, uout)
        self.assertEqual(g.original, g.snapshot())

    def test_we_overwrite_handles_malformed_item_and_coexists_with_371(self):
        resources = {
            "PROJECTL.IDS": PROJECTL_IDS,
            "MISSILE.IDS": MISSILE_IDS,
            "ARROWEX.PRO": _pro(tbam="SPFLMARR", exp=256, aflags=0),
            "DWTROLFI.EFF": b"EFF V2.0" + b"\0" * 0x108,
            # Hand-modified AROW06 with extra custom effects, still overwritten by 304 then 371
            "AROW06.ITM": _ranged_itm(
                projectile=3, thac0=2, launcher=1,
                effects=(
                    SplEffect(opcode=12, target=2, parameter2=0x80000, timing=1, dice_number=9, dice_size=4),
                    SplEffect(opcode=25, target=2, parameter1=2, timing=0, duration=6),
                ),
            ),
            # Malformed FRAG01 must only leave FRAG01 untouched
            "FRAG01.ITM": b"ITM V1  " + b"\0" * 40,
            # Minimal STO/CRE/ARE for full-game 371 pass
            "SHOP01.STO": b"STORV1.0" + b"\0" * (0x9C - 8),
            "ENEMY1.CRE": b"CRE V1.0" + b"\0" * (0x2D4 - 8),
            "AR0001.ARE": b"AREAV1.0" + b"\0" * (0x11C - 8),
        }
        g = self._game(resources)
        code, out = run_public(g, 304)
        self.assertEqual(0, code, out)
        snap304 = g.snapshot()
        self.assertEqual(resources["FRAG01.ITM"], snap304["FRAG01.ITM"])
        self.assertEqual(2, len(SplFile.from_bytes(snap304["CBR304A6.SPL"]).abilities[0].effects))

        # Now install 371 on top of 304: 371 overwrites AROW06 cleanly to CBRAR06 Option A
        code, out371 = run_public(g, 371)
        self.assertEqual(0, code, out371)
        snap_both = g.snapshot()
        itm = ItmFile.from_bytes(snap_both["AROW06.ITM"])
        self.assertEqual("CBRAR06", itm.abilities[0].effects[0].resource)

        # Uninstall 371 first -> restores 304's state for AROW06; uninstall 304 -> restores g.original
        code, u1 = run_public(g, 371, uninstall=True)
        self.assertEqual(0, code, u1)
        self.assertEqual(snap304, g.snapshot())
        code, u2 = run_public(g, 304, uninstall=True)
        self.assertEqual(0, code, u2)
        self.assertEqual(g.original, g.snapshot())


if __name__ == "__main__":
    unittest.main()
