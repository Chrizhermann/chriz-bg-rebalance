"""Real WeiDU tests for Component 371 (Arrows of Detonation Option A & Dispelling scarcity)."""
from __future__ import annotations

import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.ie_formats import ItmAbility, ItmFile, SplEffect, SplFile
from tests.test_aoe_ranged_rider_fix import MISSILE_IDS, PROJECTL_IDS, _pro, _res_from_projectl
from tests.test_cloud_forms import Game, WEIDU
from tests.test_emotion_hope_courage_installer import _store, _store_entries
from tests.test_flail_of_ages import strings
from tests.test_release_components import run_public


def _store_fixture(sales: tuple[tuple[str, bytes], ...]) -> bytes:
    """Minimal STORV1.0 matching tests/test_emotion_hope_courage_installer.py layout."""
    return _store(sales)


def _cre(items, *, ea=255):
    header = bytearray(0x2D4)
    header[:8] = b"CRE V1.0"
    header[0x270] = ea
    items_off = 0x2D4
    struct.pack_into("<II", header, 0x2BC, items_off, len(items))
    rows = bytearray()
    for res, qty, flags in items:
        row = bytearray(20)
        row[:8] = res.encode("ascii").ljust(8, b"\0")
        struct.pack_into("<H", row, 10, qty)
        struct.pack_into("<I", row, 16, flags)
        rows.extend(row)
    return bytes(header + rows)


def _cre_items(data):
    off, cnt = struct.unpack_from("<II", data, 0x2BC)
    out = []
    for i in range(cnt):
        e = data[off + i * 20 : off + (i + 1) * 20]
        res = e[:8].split(b"\0", 1)[0].decode("ascii").upper()
        qty, = struct.unpack_from("<H", e, 10)
        flags, = struct.unpack_from("<I", e, 16)
        out.append((res, qty, flags))
    return out


def _are(items):
    header = bytearray(0x11C)
    header[:8] = b"AREAV1.0"
    items_off = 0x11C
    struct.pack_into("<HI", header, 0x76, len(items), items_off)
    rows = bytearray()
    for res, qty in items:
        row = bytearray(20)
        row[:8] = res.encode("ascii").ljust(8, b"\0")
        struct.pack_into("<H", row, 10, qty)
        rows.extend(row)
    return bytes(header + rows)


def _are_items(data):
    cnt, off = struct.unpack_from("<HI", data, 0x76)
    out = []
    for i in range(cnt):
        e = data[off + i * 20 : off + (i + 1) * 20]
        res = e[:8].split(b"\0", 1)[0].decode("ascii").upper()
        qty, = struct.unpack_from("<H", e, 10)
        out.append((res, qty))
    return out


def _arow06_vanilla(*, desc_strref: int = 1) -> bytes:
    header = bytearray(0x72)
    struct.pack_into("<I", header, 0x18, 0x6C)  # BIT6 Magical flag set in vanilla AROW06
    struct.pack_into("<H", header, 0x1C, 5)
    struct.pack_into("<I", header, 0x60, 1)  # intentionally edited enchantment=1 to verify We Overwrite
    struct.pack_into("<I", header, 0x54, desc_strref)
    ab = bytearray(56)
    ab[0] = 2
    ab[2] = 1
    ab[4:12] = b"IAROW06\0"
    ab[12] = 1
    struct.pack_into("<HHHH", ab, 0x0E, 50, 1, 0, 32767)
    struct.pack_into("<HHHH", ab, 0x16, 6, 1, 0, 4)
    struct.pack_into("<H", ab, 0x2A, 3)  # ARROWEX
    return ItmFile(
        abilities=(
            ItmAbility(
                raw=bytes(ab),
                effects=(
                    SplEffect(opcode=177, target=2, parameter1=129, parameter2=4, timing=1, resource="DWTROLL"),
                    SplEffect(opcode=12, target=2, parameter2=0x80000, timing=1, dice_number=6, dice_size=6, save_type=0x1000001, special=0x100),
                ),
            ),
        ),
        header_raw=bytes(header),
        identified_description=desc_strref,
    ).to_bytes()


def _rndmagic() -> bytes:
    return (
        "2DA       V1.0\r\n"
        "*\r\n"
        "          2         3         4         5         6         7         8         9         10        11        12        13        14        15        16        17        18        19        20\r\n"
        "LOW       RNDWEP02  RNDWEP01  BULL03*3  POTN31    050  025  SCRL06    SCRL04    POTN08    POTN43    POTN44    POTN37    POTN19    POTN28    BULL02*5  AROW02*5  BOLT02*5  RNDWEP01  RNDWEP02\r\n"
        "HIGH      RNDWEP03  RNDWEP02  RNDWEP01  SCRL08    SCRL09    100  SCRL16    POTN17    POTN08    POTN10    AROW04    AROW09    BOLT04    BOLT03    AROW06    RNDWEP01  RNDWEP02  RNDWEP02  RNDWEP03\r\n"
        "LOW_BG1   AROW07    BOLT05    BULL03*3  POTN31    030  005  SCRL06    SCRL04    POTN08    POTN43    POTN44    POTN37    POTN19    POTN28    BULL02*5  AROW02*5  BOLT02*5  AROW11*3  BOLT06*3\r\n"
        "HIGH_BG1  POTN09    POTN05    POTN03    SCRL08    SCRL09    070  SCRL16    POTN17    POTN08    POTN10    AROW04    AROW09    BOLT04    BOLT03    AROW06    AROW08    WAND03*10 WAND05*10 WAND06*10\r\n"
    ).encode("ascii")


def _parsed_store_rows(data: bytes) -> list[tuple[str, int, int, int, int]]:
    out = []
    for e in _store_entries(data):
        res = e[:8].split(b"\0", 1)[0].decode("ascii").upper()
        exp, u1, u2, u3, flg, stk, inf = struct.unpack_from("<HHHHIII", e, 8)
        out.append((res, u1, flg, stk, inf))
    return out


TEXTS = [
    "Unrelated sentinel.",
    "Original Detonation description.",
]


class ChallengeArrowsScarcityTests(unittest.TestCase):
    def _game(self, resources, *, language="en_us", texts=TEXTS):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-arrows-")
        self.addCleanup(tmp.cleanup)
        g = Game(Path(tmp.name), resources, public=True, texts=texts, language=language)
        (g.root / "WeiDU.log").write_text("")
        return g

    def test_arow06_option_a_stores_creatures_areas_rndmagic_and_clean_uninstall(self):
        sto = _store_fixture((
            ("arow07", b"\x00" * 20),
            ("AROW01", b"\x01" * 20),
            ("AROW06", b"\x02" * 20),
            ("arow02", b"\x03" * 20),
        ))
        sto_high = _store_fixture((
            ("AROW02", b"\x01" * 20),
            ("AROW07", b"\x00" * 20),
            ("AROW06", b"\x02" * 20),
        ))
        sto_ribald = _store_fixture((
            ("AROW01", b"\x01" * 20),
            ("SCRL6S", b"\x03" * 20),
        ))
        sto_25spell = _store_fixture((
            ("AROW06", b"\x02" * 20),
            ("SCRL6S", b"\x03" * 20),
        ))
        resources = {
            "PROJECTL.IDS": PROJECTL_IDS,
            "MISSILE.IDS": MISSILE_IDS,
            "ARROWEX.PRO": _pro(tbam="SPFLMARR", exp=256, aflags=0),
            "DWTROLFI.EFF": b"EFF V2.0" + b"\0" * 0x108,
            "AROW06.ITM": _arow06_vanilla(desc_strref=1),
            "AROW08.ITM": b"ITM V1  " + b"\0" * 0x6A,
            "AROW11.ITM": b"ITM V1  " + b"\0" * 0x6A,
            "RNDMAGIC.2DA": _rndmagic(),
            "SHOP01.STO": sto,
            "HIGHHEDG.STO": sto_high,
            "STO0703.STO": sto_high,
            "RIBALD.STO": sto_ribald,
            "25SPELL.STO": sto_25spell,
            "ENEMY1.CRE": _cre([
                ("AROW07", 5, 0), ("AROW07", 4, 0),
                ("AROW06", 8, 0), ("AROW06", 3, 0),
                ("SW1H01", 1, 0),
            ], ea=255),
            "NEUTR1.CRE": _cre([("arow07", 1, 1), ("arow06", 2, 0)], ea=128),
            "JOIN1.CRE": _cre([("AROW07", 4, 0), ("AROW06", 6, 0)], ea=30),
            "BG0511.ARE": _are([("AROW07", 10), ("AROW07", 4), ("AROW06", 5), ("AROW06", 2)]),
            "BG0111.ARE": _are([("AROW07", 10), ("AROW06", 2)]),
            "BD5200.ARE": _are([("AROW06", 3), ("AROW06", 1)]),
            "AR1516.ARE": _are([("AROW07", 8), ("AROW07", 2)]),
            "AR3016.ARE": _are([("AROW07", 12)]),
            "BD7200.ARE": _are([("AROW07", 7)]),
            "AR9999.ARE": _are([("AROW07", 9), ("AROW06", 4)]),
        }
        g = self._game(resources)
        code, out = run_public(g, 371)
        self.assertEqual(0, code, out)
        self.assertIn("SUCCESSFULLY INSTALLED", out)
        snap = g.snapshot()

        # AROW06.ITM Option A binary contract
        arow06_bytes = snap["AROW06.ITM"]
        self.assertEqual(0x2C, struct.unpack_from("<I", arow06_bytes, 0x18)[0])  # BIT6 Magical cleared
        self.assertEqual(0, struct.unpack_from("<I", arow06_bytes, 0x60)[0])  # non-magical shaft
        arow06 = ItmFile.from_bytes(arow06_bytes)
        self.assertEqual(1, len(arow06.abilities))
        ab0 = arow06.abilities[0]
        self.assertEqual(2, ab0.raw[0])
        self.assertEqual(1, struct.unpack_from("<H", ab0.raw, 0x10)[0])  # Bow launcher
        self.assertEqual(0, struct.unpack_from("<h", ab0.raw, 0x14)[0])  # Normal THAC0 (no 32767)
        self.assertEqual((6, 1, 0, 4), struct.unpack_from("<HHHH", ab0.raw, 0x16))  # 1d6 missile
        self.assertEqual(4, struct.unpack_from("<H", ab0.raw, 0x2A)[0])  # ARROWFLM single-target
        self.assertEqual(1, len(ab0.effects))
        trig = ab0.effects[0]
        self.assertEqual((146, 2, 0, 0, 1, 1, 0, "CBRAR06"),
                         (trig.opcode, trig.target, trig.power, trig.parameter1,
                          trig.parameter2, trig.timing, trig.resist_dispel, trig.resource))

        # English description updated cleanly without mutating original TLK strings
        texts = strings(g.tlk)
        self.assertEqual(TEXTS, texts[: len(TEXTS)])
        desc_text = texts[arow06.identified_description]
        self.assertIn("3d6 fire", desc_text)
        self.assertIn("12-ft. radius", desc_text)
        self.assertIn("Save vs. Breath for half", desc_text)
        self.assertIn("Minor Globe of Invulnerability", desc_text)

        # CBRAR06.PRO & CBRAR06.SPL
        pro = snap["CBRAR06.PRO"]
        self.assertEqual(0x300, len(pro))
        self.assertEqual((3, 255), struct.unpack_from("<HH", pro, 0x08))
        self.assertEqual(b"\0" * 8, pro[0x104:0x10C])
        self.assertEqual((0, 192, 192), struct.unpack_from("<IHH", pro, 0x200))

        cbr_spl = snap["CBRAR06.SPL"]
        self.assertEqual(3, struct.unpack_from("<I", cbr_spl, 0x34)[0])
        spl = SplFile.from_bytes(cbr_spl)
        self.assertEqual(1, len(spl.abilities))
        expected_proj = _res_from_projectl(snap["PROJECTL.IDS"], "CBRAR06")
        self.assertEqual(expected_proj, struct.unpack_from("<H", spl.abilities[0].raw, 0x26)[0])
        self.assertEqual(2, len(spl.abilities[0].effects))
        fx_troll, fx_fire = spl.abilities[0].effects
        self.assertEqual((177, 2, 3, 129, 4, 1, 1, "DWTROLFI"),
                         (fx_troll.opcode, fx_troll.target, fx_troll.power, fx_troll.parameter1,
                          fx_troll.parameter2, fx_troll.timing, fx_troll.resist_dispel, fx_troll.resource))
        self.assertEqual((12, 2, 3, 0, 0x80000, 1, 1, 3, 6, 0x01000002, 0, 0x100),
                         (fx_fire.opcode, fx_fire.target, fx_fire.power, fx_fire.parameter1,
                          fx_fire.parameter2, fx_fire.timing, fx_fire.resist_dispel,
                          fx_fire.dice_number, fx_fire.dice_size, fx_fire.save_type,
                          fx_fire.save_bonus, fx_fire.special))

        # Non-curated store: only AROW01 & AROW02 remain; trailing offsets stayed aligned.
        after_sto = snap["SHOP01.STO"]
        entries = _store_entries(after_sto)
        self.assertEqual(["AROW01", "AROW02"], [e[:8].split(b"\0", 1)[0].decode("ascii").upper() for e in entries])
        poff, = struct.unpack_from("<I", after_sto, 0x2C)
        doff, = struct.unpack_from("<I", after_sto, 0x4C)
        coff, = struct.unpack_from("<I", after_sto, 0x70)
        self.assertEqual(b"DRINK-TABLE-SENTINEL", after_sto[doff : doff + 20])
        self.assertEqual(b"CURE-SENTIN!", after_sto[coff : coff + 12])
        self.assertTrue(after_sto.endswith(b"CBR-STO-TRAILING-BYTES"))
        self.assertEqual(0x9C, poff)

        # Curated stores get finite AROW07 and curated AROW06 (RIBALD: 2, 25SPELL: 2), none on general BG1/BG2 shops.
        for sto_name, exp_07, exp_06 in [
            ("HIGHHEDG.STO", 2, None),
            ("STO0703.STO", 4, None),
            ("RIBALD.STO", 5, 2),
            ("25SPELL.STO", 5, 2),
        ]:
            rows = _parsed_store_rows(snap[sto_name])
            self.assertEqual([("AROW07", 1, 1, exp_07, 0)], [r for r in rows if r[0] == "AROW07"], sto_name)
            expected_06_rows = [] if exp_06 is None else [("AROW06", 1, 1, exp_06, 0)]
            self.assertEqual(expected_06_rows, [r for r in rows if r[0] == "AROW06"], sto_name)
            cur_sto = snap[sto_name]
            doff2, = struct.unpack_from("<I", cur_sto, 0x4C)
            coff2, = struct.unpack_from("<I", cur_sto, 0x70)
            self.assertEqual(b"DRINK-TABLE-SENTINEL", cur_sto[doff2 : doff2 + 20], sto_name)
            self.assertEqual(b"CURE-SENTIN!", cur_sto[coff2 : coff2 + 12], sto_name)
            self.assertTrue(cur_sto.endswith(b"CBR-STO-TRAILING-BYTES"), sto_name)

        # Creatures: 1st AROW06 stack capped <=3 and UNSTEALABLE (0x02, droppable);
        # extra AROW06 stack marked 0x0a; companion untouched.
        self.assertEqual(
            [("AROW07", 2, 0x02), ("AROW07", 4, 0x0A), ("AROW06", 3, 0x02), ("AROW06", 3, 0x0A), ("SW1H01", 1, 0)],
            _cre_items(snap["ENEMY1.CRE"]),
        )
        self.assertEqual([("AROW07", 1, 0x03), ("AROW06", 2, 0x02)], _cre_items(snap["NEUTR1.CRE"]))
        self.assertEqual([("AROW07", 4, 0), ("AROW06", 6, 0)], _cre_items(snap["JOIN1.CRE"]))

        # Areas: BG0511 & BD5200 keep <= 2 AROW06 (excess -> AROW08); other areas swap AROW06 -> AROW08.
        self.assertEqual([("AROW07", 5), ("AROW02", 4), ("AROW06", 2), ("AROW08", 2)], _are_items(snap["BG0511.ARE"]))
        self.assertEqual([("AROW07", 6), ("AROW08", 2)], _are_items(snap["BG0111.ARE"]))
        self.assertEqual([("AROW06", 2), ("AROW08", 1)], _are_items(snap["BD5200.ARE"]))
        self.assertEqual([("AROW07", 8), ("AROW11", 2)], _are_items(snap["AR1516.ARE"]))
        self.assertEqual([("AROW07", 8)], _are_items(snap["AR3016.ARE"]))
        self.assertEqual([("AROW07", 5)], _are_items(snap["BD7200.ARE"]))
        self.assertEqual([("AROW07", 5), ("AROW08", 4)], _are_items(snap["AR9999.ARE"]))

        # RNDMAGIC.2DA: roll 16 -> AROW07*2; HIGH roll 19 & HIGH_BG1 roll 17 -> AROW06*2
        rnd_text = snap["RNDMAGIC.2DA"].decode("ascii")
        high_tokens = next(ln for ln in rnd_text.splitlines() if ln.startswith("HIGH ")).split()
        high_bg1_tokens = next(ln for ln in rnd_text.splitlines() if ln.startswith("HIGH_BG1 ")).split()
        low_bg1_line = next(ln for ln in rnd_text.splitlines() if ln.startswith("LOW_BG1 "))
        self.assertEqual("AROW07*2", high_tokens[15])
        self.assertEqual("AROW06*2", high_tokens[18])
        self.assertEqual("RNDWEP03", high_tokens[19])
        self.assertEqual("AROW07*2", high_bg1_tokens[15])
        self.assertEqual("AROW06*2", high_bg1_tokens[16])
        self.assertIn("AROW07 ", low_bg1_line)
        self.assertNotIn("AROW06 ", rnd_text)

        # Reinstall idempotency check
        code, rout = run_public(g, 371)
        self.assertEqual(0, code, rout)
        snap2 = g.snapshot()
        self.assertEqual(snap, snap2)

        # Uninstall restores all originals byte-for-byte
        code, uout = run_public(g, 371, uninstall=True)
        self.assertEqual(0, code, uout)
        restored = g.snapshot()
        for k, orig in g.original.items():
            self.assertEqual(orig, restored[k], f"{k} differed after uninstall")

    def test_non_english_language_preserves_tlk_while_writing_mechanics(self):
        texts = ["Unrelated sentinel.", "Original German description."]
        resources = {
            "AROW06.ITM": _arow06_vanilla(desc_strref=1),
            "SHOP01.STO": _store_fixture((("AROW01", b"\x01" * 20),)),
            "DUMMY.CRE": _cre([("SW1H01", 1, 0)], ea=255),
            "DUMMY.ARE": _are([("AROW01", 1)]),
        }
        g = self._game(resources, language="de_de", texts=texts)
        p = subprocess.run([
            str(WEIDU), "setup-chriz-bg-rebalance.tp2",
            "--force-install-list", "371",
            "--language", "0", "--use-lang", "de_de", "--no-exit-pause", "--quick-log",
        ], cwd=g.root, capture_output=True, text=True, timeout=60)
        self.assertEqual(0, p.returncode, p.stdout + p.stderr)
        snap = g.snapshot()
        self.assertEqual("CBRAR06", ItmFile.from_bytes(snap["AROW06.ITM"]).abilities[0].effects[0].resource)
        self.assertEqual(g.original_tlk, g.tlk.read_bytes())


if __name__ == "__main__":
    unittest.main()
