"""Real WeiDU tests for Component 371 (Arrows of Dispelling & Detonation scarcity)."""
from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from tests.test_cloud_forms import Game
from tests.test_emotion_hope_courage_installer import _store, _store_entries
from tests.test_release_components import run_public


def _cre(items, *, ea=255):
    header = bytearray(0x2d4)
    header[:8] = b"CRE V1.0"
    header[0x270] = ea
    items_off = 0x2d4
    struct.pack_into("<II", header, 0x2bc, items_off, len(items))
    rows = bytearray()
    for res, qty, flags in items:
        row = bytearray(20)
        row[:8] = res.encode("ascii").ljust(8, b"\0")
        struct.pack_into("<H", row, 10, qty)
        struct.pack_into("<I", row, 16, flags)
        rows.extend(row)
    return bytes(header + rows)


def _cre_items(data):
    off, cnt = struct.unpack_from("<II", data, 0x2bc)
    out = []
    for i in range(cnt):
        e = data[off + i * 20 : off + (i + 1) * 20]
        res = e[:8].split(b"\0", 1)[0].decode("ascii").upper()
        qty, = struct.unpack_from("<H", e, 10)
        flags, = struct.unpack_from("<I", e, 16)
        out.append((res, qty, flags))
    return out


def _are(items):
    header = bytearray(0x11c)
    header[:8] = b"AREAV1.0"
    items_off = 0x11c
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


class ChallengeArrowsScarcityTests(unittest.TestCase):
    def _game(self, resources):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-arrows-")
        self.addCleanup(tmp.cleanup)
        g = Game(Path(tmp.name), resources, public=True)
        (g.root / "WeiDU.log").write_text("")
        return g

    def test_stores_creatures_and_area_caps_with_clean_uninstall(self):
        sto = _store((
            ("arow07", b"\x00" * 20),
            ("AROW01", b"\x01" * 20),
            ("AROW06", b"\x02" * 20),
            ("arow02", b"\x03" * 20),
        ))
        sto_high = _store((
            ("AROW02", b"\x01" * 20),
            ("AROW07", b"\x00" * 20),
            ("AROW06", b"\x02" * 20),
        ))
        sto_ribald = _store((
            ("AROW01", b"\x01" * 20),
            ("SCRL6S", b"\x03" * 20),
        ))
        resources = {
            "AROW08.ITM": b"ITM V1  " + b"\0" * 0x6a,
            "AROW11.ITM": b"ITM V1  " + b"\0" * 0x6a,
            "RNDMAGIC.2DA": _rndmagic(),
            "SHOP01.STO": sto,
            "HIGHHEDG.STO": sto_high,
            "STO0703.STO": sto_high,
            "RIBALD.STO": sto_ribald,
            "ENEMY1.CRE": _cre([("AROW07", 5, 0), ("AROW07", 4, 0), ("AROW06", 2, 0), ("SW1H01", 1, 0)], ea=255),
            "NEUTR1.CRE": _cre([("arow07", 1, 1)], ea=128),
            "JOIN1.CRE": _cre([("AROW07", 4, 0)], ea=30),
            "BG0511.ARE": _are([("AROW07", 10), ("AROW07", 4), ("AROW06", 2)]),
            "BG0111.ARE": _are([("AROW07", 10)]),
            "BD5200.ARE": _are([("AROW06", 3)]),
            "AR1516.ARE": _are([("AROW07", 8), ("AROW07", 2)]),
            "AR3016.ARE": _are([("AROW07", 12)]),
            "BD7200.ARE": _are([("AROW07", 7)]),
            "AR9999.ARE": _are([("AROW07", 9)]),
        }
        g = self._game(resources)
        code, out = run_public(g, 371)
        self.assertEqual(0, code, out)
        self.assertIn("SUCCESSFULLY INSTALLED", out)
        snap = g.snapshot()

        # Non-curated store: only AROW01 & AROW02 remain; trailing offsets stayed aligned.
        after_sto = snap["SHOP01.STO"]
        entries = _store_entries(after_sto)
        self.assertEqual(["AROW01", "AROW02"], [e[:8].split(b"\0", 1)[0].decode("ascii").upper() for e in entries])
        poff, = struct.unpack_from("<I", after_sto, 0x2c)
        doff, = struct.unpack_from("<I", after_sto, 0x4c)
        coff, = struct.unpack_from("<I", after_sto, 0x70)
        self.assertEqual(b"DRINK-TABLE-SENTINEL", after_sto[doff : doff + 20])
        self.assertEqual(b"CURE-SENTIN!", after_sto[coff : coff + 12])
        self.assertTrue(after_sto.endswith(b"CBR-STO-TRAILING-BYTES"))
        self.assertEqual(0x9c, poff) # purchased sits BEFORE sale table

        # Curated stores get finite curated stock with u1=1, flags=1, inf=0 and aligned trailing tables.
        for sto_name, expected_stock in [("HIGHHEDG.STO", 2), ("STO0703.STO", 4), ("RIBALD.STO", 5)]:
            rows = _parsed_store_rows(snap[sto_name])
            arow07_rows = [r for r in rows if r[0] == "AROW07"]
            self.assertEqual([("AROW07", 1, 1, expected_stock, 0)], arow07_rows, sto_name)
            self.assertFalse(any(r[0] == "AROW06" for r in rows), sto_name)
            cur_sto = snap[sto_name]
            doff2, = struct.unpack_from("<I", cur_sto, 0x4c)
            coff2, = struct.unpack_from("<I", cur_sto, 0x70)
            self.assertEqual(b"DRINK-TABLE-SENTINEL", cur_sto[doff2 : doff2 + 20], sto_name)
            self.assertEqual(b"CURE-SENTIN!", cur_sto[coff2 : coff2 + 12], sto_name)
            self.assertTrue(cur_sto.endswith(b"CBR-STO-TRAILING-BYTES"), sto_name)

        # Creatures: 1st AROW07 stack capped <=2 and UNSTEALABLE (0x02, droppable);
        # extra AROW07 stack + AROW06 marked 0x0a; companion untouched.
        self.assertEqual(
            [("AROW07", 2, 0x02), ("AROW07", 4, 0x0a), ("AROW06", 2, 0x0a), ("SW1H01", 1, 0)],
            _cre_items(snap["ENEMY1.CRE"]),
        )
        self.assertEqual([("AROW07", 1, 0x03)], _cre_items(snap["NEUTR1.CRE"]))
        self.assertEqual([("AROW07", 4, 0)], _cre_items(snap["JOIN1.CRE"]))

        # Areas: curated dungeon caps (BG0511:5, BG0111:6, BD7200:5, AR1516:8, AR3016:8, other:5); AROW06 -> AROW08.
        self.assertEqual([("AROW07", 5), ("AROW02", 4), ("AROW08", 2)], _are_items(snap["BG0511.ARE"]))
        self.assertEqual([("AROW07", 6)], _are_items(snap["BG0111.ARE"]))
        self.assertEqual([("AROW08", 3)], _are_items(snap["BD5200.ARE"]))
        self.assertEqual([("AROW07", 8), ("AROW11", 2)], _are_items(snap["AR1516.ARE"]))
        self.assertEqual([("AROW07", 8)], _are_items(snap["AR3016.ARE"]))
        self.assertEqual([("AROW07", 5)], _are_items(snap["BD7200.ARE"]))
        self.assertEqual([("AROW07", 5)], _are_items(snap["AR9999.ARE"]))

        # RNDMAGIC.2DA: crooked 19-token HIGH/HIGH_BG1 rows get AROW07*2 instead of AROW06; LOW_BG1 keeps AROW07.
        rnd_text = snap["RNDMAGIC.2DA"].decode("ascii")
        self.assertNotIn("AROW06", rnd_text)
        high_line = next(ln for ln in rnd_text.splitlines() if ln.startswith("HIGH "))
        high_bg1_line = next(ln for ln in rnd_text.splitlines() if ln.startswith("HIGH_BG1 "))
        low_bg1_line = next(ln for ln in rnd_text.splitlines() if ln.startswith("LOW_BG1 "))
        self.assertIn("AROW07*2", high_line)
        self.assertIn("AROW07*2", high_bg1_line)
        self.assertIn("AROW07 ", low_bg1_line)

        # Reinstall idempotency check
        code, rout = run_public(g, 371)
        self.assertEqual(0, code, rout)
        snap2 = g.snapshot()
        self.assertEqual([("AROW07", 5), ("AROW02", 4), ("AROW08", 2)], _are_items(snap2["BG0511.ARE"]))
        self.assertEqual([("AROW07", 1, 1, 5, 0)], [r for r in _parsed_store_rows(snap2["RIBALD.STO"]) if r[0] == "AROW07"])
        self.assertNotIn("AROW06", snap2["RNDMAGIC.2DA"].decode("ascii"))

        # Uninstall restores all originals byte-for-byte
        code, uout = run_public(g, 371, uninstall=True)
        self.assertEqual(0, code, uout)
        restored = g.snapshot()
        for k, orig in g.original.items():
            self.assertEqual(orig, restored[k], f"{k} differed after uninstall")


if __name__ == "__main__":
    unittest.main()
