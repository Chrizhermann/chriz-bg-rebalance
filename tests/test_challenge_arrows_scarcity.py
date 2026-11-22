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
        resources = {
            "AROW08.ITM": b"ITM V1  " + b"\0" * 0x6a,
            "AROW11.ITM": b"ITM V1  " + b"\0" * 0x6a,
            "SHOP01.STO": sto,
            "ENEMY1.CRE": _cre([("AROW07", 5, 0), ("AROW06", 2, 0), ("SW1H01", 1, 0)], ea=255),
            "NEUTR1.CRE": _cre([("arow07", 3, 1)], ea=128),
            "JOIN1.CRE": _cre([("AROW07", 4, 0)], ea=30),
            "BG0511.ARE": _are([("AROW07", 10), ("AROW07", 4), ("AROW06", 2)]),
            "BG0111.ARE": _are([("AROW07", 10)]),
            "BD5200.ARE": _are([("AROW06", 3)]),
            "AR1516.ARE": _are([("AROW07", 8), ("AROW07", 2)]),
            "AR3016.ARE": _are([("AROW07", 5)]),
            "BD7200.ARE": _are([("AROW07", 5)]),
        }
        g = self._game(resources)
        code, out = run_public(g, 371)
        self.assertEqual(0, code, out)
        self.assertIn("SUCCESSFULLY INSTALLED", out)
        snap = g.snapshot()

        # Store: only AROW01 & AROW02 remain; trailing offsets stayed aligned.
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

        # Creatures: enemy/neutral marked UNSTEALABLE|UNDROPPABLE (0x0a), companion untouched.
        self.assertEqual([("AROW07", 5, 0x0a), ("AROW06", 2, 0x0a), ("SW1H01", 1, 0)], _cre_items(snap["ENEMY1.CRE"]))
        self.assertEqual([("AROW07", 3, 0x0b)], _cre_items(snap["NEUTR1.CRE"]))
        self.assertEqual([("AROW07", 4, 0)], _cre_items(snap["JOIN1.CRE"]))

        # Areas: exact 2 in BG1 (BG0511), 5 in AR1516, 5 in AR3016, 0 elsewhere; AROW06 -> AROW08.
        self.assertEqual([("AROW07", 2), ("AROW02", 4), ("AROW08", 2)], _are_items(snap["BG0511.ARE"]))
        self.assertEqual([("AROW02", 10)], _are_items(snap["BG0111.ARE"]))
        self.assertEqual([("AROW08", 3)], _are_items(snap["BD5200.ARE"]))
        self.assertEqual([("AROW07", 5), ("AROW11", 2)], _are_items(snap["AR1516.ARE"]))
        self.assertEqual([("AROW07", 5)], _are_items(snap["AR3016.ARE"]))
        self.assertEqual([("AROW02", 5)], _are_items(snap["BD7200.ARE"]))

        # Reinstall idempotency check
        code, rout = run_public(g, 371)
        self.assertEqual(0, code, rout)
        self.assertEqual([("AROW07", 2), ("AROW02", 4), ("AROW08", 2)], _are_items(g.snapshot()["BG0511.ARE"]))

        # Uninstall restores all originals byte-for-byte
        code, uout = run_public(g, 371, uninstall=True)
        self.assertEqual(0, code, uout)
        restored = g.snapshot()
        for k, orig in g.original.items():
            self.assertEqual(orig, restored[k], f"{k} differed after uninstall")


if __name__ == "__main__":
    unittest.main()
