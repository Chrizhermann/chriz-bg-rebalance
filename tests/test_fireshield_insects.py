"""Offline WeiDU 249 tests for Fire Shield, Salamander & Elemental insect immunity (303)."""
from __future__ import annotations

import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.ie_formats import ItmFile, SplAbility, SplEffect, SplFile, make_spl
from tests.test_tempus_holy_power_installer import (
    ONE_EMPTY_STRING_TLK,
    RESOURCE_TYPE,
    _write_key_and_bif,
)

ROOT = Path(__file__).resolve().parents[1]
WEIDU = ROOT / "weidu.exe"
TP2 = "setup-chriz-bg-rebalance.tp2"


def fx(**kw) -> SplEffect:
    return SplEffect(
        opcode=int(kw.get("opcode", 0)),
        target=int(kw.get("target", 1)),
        power=int(kw.get("power", 0)),
        parameter1=int(kw.get("parameter1", 0)),
        parameter2=int(kw.get("parameter2", 0)),
        timing=int(kw.get("timing", 0)),
        resist_dispel=int(kw.get("resist_dispel", 0)),
        duration=int(kw.get("duration", 0)),
        probability1=int(kw.get("probability1", 100)),
        probability2=int(kw.get("probability2", 0)),
        resource=str(kw.get("resource", "")),
        dice_number=int(kw.get("dice", 0)),
        dice_size=int(kw.get("sides", 0)),
        save_type=int(kw.get("save", 0)),
        save_bonus=int(kw.get("bonus", 0)),
        special=int(kw.get("special", 0)),
    )


def spl(effects: tuple[SplEffect, ...], *, spell_type: int = 1, level: int = 4) -> bytes:
    sf = make_spl((SplAbility(1, 5, 1, effects),))
    hdr = bytearray(sf.header_raw)
    struct.pack_into("<H", hdr, 0x1C, spell_type)
    struct.pack_into("<I", hdr, 0x34, level)
    return SplFile(abilities=sf.abilities, header_raw=bytes(hdr)).to_bytes()


def itm(effects: tuple[SplEffect, ...]) -> bytes:
    return ItmFile(abilities=(), global_effects=effects).to_bytes()


def build_synthetic_game(root: Path, *, edition: str, files: dict[str, bytes]) -> Path:
    shutil.copy2(WEIDU, root / "weidu.exe")
    shutil.copy2(ROOT / TP2, root / TP2)
    shutil.copytree(ROOT / "chriz-bg-rebalance", root / "chriz-bg-rebalance")
    lang_dir = root / "lang" / "en_us"
    lang_dir.mkdir(parents=True)
    (lang_dir / "dialog.tlk").write_bytes(ONE_EMPTY_STRING_TLK)
    (root / "weidu.conf").write_text("lang_dir = en_us\n", encoding="ascii")

    marker = ("HOWPARTY", "2DA", b"2DA V1.0\n*\n") if edition == "iwdee" else ("OH1000", "ARE", b"fixture") if edition == "bgee" else ("OH6000", "ARE", b"fixture")
    biff_items = [
        marker,
        ("SPELL", "IDS", b"IDS V1.0\n"),
        ("STATS", "IDS", b"IDS V1.0\n1 MAXHITPOINTS\n"),
        ("KIT", "IDS", b"IDS V1.0\n0 TRUECLASS\n"),
        ("SPLSTATE", "IDS", b"IDS V1.0\n0 HOPELESSNESS\n5 RED_FIRESHIELD\n6 BLUE_FIRESHIELD\n" if edition != "nostate" else b"IDS V1.0\n0 HOPELESSNESS\n"),
        ("SPLPROT", "2DA", b"2DA V1.0\n*\n STAT VALUE RELATION\n0 0 0 1\n1 125 1 4\n2 0x112 -1 1\n" if edition != "nostate" else b"2DA V1.0\n*\n STAT VALUE RELATION\n0 0 0 1\n"),
    ]
    with patch.dict(RESOURCE_TYPE, {"2DA": 1012, "ARE": 1010}):
        _write_key_and_bif(root, tuple(biff_items))

    override = root / "override"
    override.mkdir(exist_ok=True)
    for name, blob in files.items():
        (override / name).write_bytes(blob)
    return override


def run_comp303(root: Path, *, uninstall: bool = False) -> tuple[int, str]:
    proc = subprocess.run(
        [
            str(root / "weidu.exe"),
            TP2,
            "--force-uninstall-list" if uninstall else "--force-install-list",
            "303",
            "--language",
            "0",
            "--use-lang",
            "en_us",
            "--no-exit-pause",
            "--quick-log",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return proc.returncode, proc.stdout + proc.stderr


class FireshieldInsectsTests(unittest.TestCase):
    def _cebg_files(self) -> dict[str, bytes]:
        return {
            "SPPR319.SPL": spl((fx(opcode=146, target=2, timing=1, resource="SPPR319A"),), spell_type=2, level=3),
            "SPPR319A.SPL": spl((fx(opcode=318, target=2, parameter2=1, duration=1, resource="SPPR319A"),
                                 fx(opcode=272, target=2, parameter1=1, duration=36, resource="SPPR319B")), spell_type=2, level=3),
            "SPPR319B.SPL": spl((fx(opcode=60, target=2, parameter1=100, duration=6),), spell_type=2, level=3),
            "SPPR517.SPL": spl((fx(opcode=148, target=4, timing=1, resource="SPPR517D"),), spell_type=2, level=5),
            "SPPR517D.SPL": spl((fx(opcode=146, target=2, timing=1, resource="SPPR517A"),), spell_type=2, level=5),
            "SPPR517A.SPL": spl((fx(opcode=272, target=2, duration=42, resource="SPPR517B"),), spell_type=2, level=5),
            "SPPR517B.SPL": spl((fx(opcode=60, target=2, parameter1=100, duration=6),), spell_type=2, level=5),
            "SPPR717.SPL": spl((fx(opcode=148, target=4, timing=1, resource="SPPR717D"),), spell_type=2, level=7),
            "SPPR717D.SPL": spl((fx(opcode=146, target=2, timing=1, resource="SPPR717A"),), spell_type=2, level=7),
            "SPPR717A.SPL": spl((fx(opcode=272, target=2, duration=48, resource="SPPR717B"),), spell_type=2, level=7),
            "SPPR717B.SPL": spl((fx(opcode=60, target=2, parameter1=100, duration=6),), spell_type=2, level=7),
            "SPIN689.SPL": spl((fx(opcode=148, target=4, timing=1, resource="SPIN689D"),), spell_type=4, level=1),
            "SPIN689D.SPL": spl((fx(opcode=272, target=2, parameter1=1, parameter2=3, duration=42, resource="IPDAM2"),), spell_type=4, level=1),
            "IPDAM2.SPL": spl((fx(opcode=60, target=2, parameter1=100, duration=6),), spell_type=4, level=1),
            "SPWI418D.SPL": spl((fx(opcode=12, target=2, dice=1, sides=8, parameter1=2),), spell_type=4, level=1),
            "SPWI418.SPL": spl((fx(opcode=30, parameter1=50, duration=60), fx(opcode=177, parameter2=2, duration=60, resource="SPWI418D"))),
            "SPWI403.SPL": spl((fx(opcode=28, parameter1=50, duration=60), fx(opcode=206, duration=60, resource="SPPR517"),
                                fx(opcode=177, parameter2=2, duration=60, resource="SPWI403D"))),
            "SPPR730.SPL": spl((fx(opcode=30, parameter1=90, duration=48), fx(opcode=177, parameter2=2, duration=48, resource="SPPR730D")), spell_type=2, level=7),
            "SPCL237.SPL": spl((fx(opcode=30, parameter1=50, duration=60), fx(opcode=177, parameter2=2, duration=60, resource="SPCL237D")), spell_type=4, level=1),
            "SPIN644.SPL": spl((fx(opcode=30, parameter1=50, timing=9), fx(opcode=232, parameter1=1, timing=9, resource="BALSHLD2")), spell_type=4, level=1),
            "BALSHLD.SPL": spl((fx(opcode=30, parameter1=50, timing=9), fx(opcode=232, parameter1=1, timing=9, resource="BALSHLD2")), spell_type=4, level=1),
            "1TARSS.SPL": spl((fx(opcode=28, parameter1=50, duration=60), fx(opcode=232, parameter1=1, duration=60, resource="SPPR951D"))),
            "FINBALOR.SPL": spl((fx(opcode=232, parameter1=1, timing=9, resource="BALAURA"),), spell_type=4, level=1),
            "SPCL634.SPL": spl((fx(opcode=111, timing=1, resource="PLYSALA"),), spell_type=4, level=1),
            "PLYSALA.ITM": itm((fx(opcode=135, timing=2, resource="PLYSALA"), fx(opcode=232, parameter2=9, timing=2, resource="SPWI418D"))),
            "HGSALF.ITM": itm((fx(opcode=30, parameter1=100, timing=2),)),
            "SALGRFIR.ITM": itm((fx(opcode=232, parameter2=9, timing=2, resource="SPWI418D"),)),
            "SALGRICE.ITM": itm((fx(opcode=232, parameter2=9, timing=2, resource="SPWI403D"),)),
            "DW#SHSAL.ITM": itm((fx(opcode=232, parameter1=1, timing=2, resource="SPPR952D"),)),
            "DW#SHNSA.ITM": itm((fx(opcode=232, parameter1=1, timing=2, resource="SPPR952D"),)),
            "DW#SKRNG.ITM": itm((fx(opcode=232, parameter1=1, timing=2, resource="BALAURA"),)),
            "SPPR731.SPL": spl((fx(opcode=111, timing=1, resource="DRUFIR"),), spell_type=2, level=7),
            "DRUFIR.ITM": itm((fx(opcode=30, parameter1=100, timing=2),)),
        }

    def test_cebg_sr_scs_install_op232_order_and_exact_uninstall(self):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-fs-cebg-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        files = self._cebg_files()
        ovr = build_synthetic_game(root, edition="bg2ee", files=files)
        before = {p.name.upper(): p.read_bytes() for p in ovr.iterdir() if p.is_file()}

        code, out = run_comp303(root)
        self.assertEqual(0, code, out)
        self.assertIn("SUCCESSFULLY INSTALLED", out)

        # Dispersal subspell built cleanly
        cbrfsin = SplFile.from_bytes((ovr / "CBRFSIN.SPL").read_bytes())
        self.assertGreaterEqual(len([e for e in cbrfsin.abilities[0].effects if e.opcode == 321]), 15)

        # Entry spells guard stat 125 >= 1, RED_FIRESHIELD (5), and BLUE_FIRESHIELD (6)
        for name in ("SPPR319A", "SPPR517D", "SPPR517A", "SPPR717D", "SPPR717A", "SPIN689D"):
            fx_list = SplFile.from_bytes((ovr / f"{name}.SPL").read_bytes()).abilities[0].effects
            g318 = [e for e in fx_list if e.opcode == 318 and e.resource == name]
            self.assertIn((0, 1), [(e.parameter1, e.parameter2) for e in g318], name)
            self.assertIn((5, 2), [(e.parameter1, e.parameter2) for e in g318], name)
            self.assertIn((6, 2), [(e.parameter1, e.parameter2) for e in g318], name)

        # Tick spells (including IPDAM2) carry op326 CBRFSIN + op318 abort
        for name in ("SPPR319B", "SPPR517B", "SPPR717B", "IPDAM2"):
            fx_list = SplFile.from_bytes((ovr / f"{name}.SPL").read_bytes()).abilities[0].effects
            self.assertEqual(3, sum(1 for e in fx_list if e.opcode == 326 and e.resource == "CBRFSIN"), name)
            self.assertEqual(3, sum(1 for e in fx_list if e.opcode == 318 and e.resource == name), name)

        # CRITICAL op232 rule: stat 125 / state / op206 appear strictly BEFORE op232 or op177!
        for name, fire_val, state_id in (
            ("SPIN644", 1, 5), ("BALSHLD", 1, 5), ("FINBALOR", 1, 5), ("1TARSS", 2, 6),
            ("SPWI418", 1, 5), ("SPWI403", 2, 6), ("SPPR730", 1, 5), ("SPCL237", 1, 5),
        ):
            fx_list = SplFile.from_bytes((ovr / f"{name}.SPL").read_bytes()).abilities[0].effects
            self.assertIn((fire_val, 125), [(e.parameter1, e.parameter2) for e in fx_list if e.opcode == 233], name)
            self.assertIn((state_id, 1), [(e.parameter2, e.special) for e in fx_list if e.opcode == 328], name)
            self.assertIn("SPPR517A", {e.resource for e in fx_list if e.opcode == 206}, name)
            shield_idx = [i for i, e in enumerate(fx_list) if e.opcode in (233, 328, 206)]
            cond_idx = [i for i, e in enumerate(fx_list) if e.opcode in (232, 177)]
            self.assertTrue(cond_idx and max(shield_idx) < min(cond_idx), f"{name}: shield effects must precede op232/op177")

        # Items patched, including HGSALF gaining op232 -> SPWI418D
        hgsalf_fx = ItmFile.from_bytes((ovr / "HGSALF.ITM").read_bytes()).global_effects
        self.assertTrue(any(e.opcode == 232 and e.resource == "SPWI418D" for e in hgsalf_fx))
        self.assertTrue(any(e.opcode == 233 and e.parameter2 == 125 and e.parameter1 == 1 for e in hgsalf_fx))
        for name in ("PLYSALA", "SALGRFIR", "DW#SHSAL", "DW#SHNSA", "DW#SKRNG", "DRUFIR"):
            eq = ItmFile.from_bytes((ovr / f"{name}.ITM").read_bytes()).global_effects
            self.assertTrue(any(e.opcode == 233 and e.parameter2 == 125 and e.parameter1 == 1 for e in eq), name)
            self.assertTrue(any(e.opcode == 328 and e.parameter2 == 5 for e in eq), name)
            self.assertIn("SPPR517A", {e.resource for e in eq if e.opcode == 206}, name)
        salice_eq = ItmFile.from_bytes((ovr / "SALGRICE.ITM").read_bytes()).global_effects
        self.assertTrue(any(e.opcode == 233 and e.parameter2 == 125 and e.parameter1 == 2 for e in salice_eq))
        self.assertTrue(any(e.opcode == 328 and e.parameter2 == 6 for e in salice_eq))

        # Absent IWD/optional-mod files never created
        for missing in ("FSALRING.ITM", "CSALRING.ITM", "C0KROBE1.ITM", "SPCL112.SPL", "FELEM.ITM"):
            self.assertFalse((ovr / missing).exists(), missing)

        # Idempotent reinstall & exact uninstall
        snap1 = {p.name.upper(): p.read_bytes() for p in ovr.iterdir() if p.is_file()}
        code2, out2 = run_comp303(root)
        self.assertEqual(0, code2, out2)
        snap2 = {p.name.upper(): p.read_bytes() for p in ovr.iterdir() if p.is_file()}
        self.assertEqual(snap1, snap2)

        ucode, uout = run_comp303(root, uninstall=True)
        self.assertEqual(0, ucode, uout)
        self.assertEqual(before, {p.name.upper(): p.read_bytes() for p in ovr.iterdir() if p.is_file()})

    def test_allocates_missing_splstate_and_converges_we_overwrite(self):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-fs-ow-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        files = {
            "SPPR517.SPL": spl((fx(opcode=148, target=4, timing=1, resource="SPPR517A"),), spell_type=2, level=5),
            "SPPR517A.SPL": spl((fx(opcode=272, target=2, duration=42, resource="SPPR517B"),), spell_type=2, level=5),
            "SPPR517B.SPL": spl((fx(opcode=60, target=2, parameter1=100, duration=6),), spell_type=2, level=5),
            "SPIN689.SPL": spl((fx(opcode=272, target=2, duration=42, resource="IPDAM2"),), spell_type=4, level=1),
            "SPIN644.SPL": spl((fx(opcode=232, parameter1=1, timing=9, resource="BALSHLD2"),
                                fx(opcode=233, parameter1=99, parameter2=125, timing=9),
                                fx(opcode=206, timing=9, resource="SPPR517A")), spell_type=4, level=1),
            "SALGRFIR.ITM": itm((fx(opcode=233, parameter1=9, parameter2=125, timing=2),
                                 fx(opcode=206, timing=2, resource="SPPR517A"))),
        }
        ovr = build_synthetic_game(root, edition="nostate", files=files)
        code, out = run_comp303(root)
        self.assertEqual(0, code, out)

        splstate_txt = (ovr / "SPLSTATE.IDS").read_text(encoding="ascii")
        self.assertIn("5 RED_FIRESHIELD", splstate_txt)
        self.assertIn("6 BLUE_FIRESHIELD", splstate_txt)
        fx_644 = SplFile.from_bytes((ovr / "SPIN644.SPL").read_bytes()).abilities[0].effects
        self.assertEqual([(1, 125)], [(e.parameter1, e.parameter2) for e in fx_644 if e.opcode == 233])
        self.assertEqual(1, len([e for e in fx_644 if e.opcode == 206 and e.resource == "SPPR517A"]))
        self.assertLess(max(i for i, e in enumerate(fx_644) if e.opcode in (233, 328, 206)),
                        next(i for i, e in enumerate(fx_644) if e.opcode == 232))
        sal_fx = ItmFile.from_bytes((ovr / "SALGRFIR.ITM").read_bytes()).global_effects
        self.assertEqual([(1, 125)], [(e.parameter1, e.parameter2) for e in sal_fx if e.opcode == 233])
        # Plain SPIN689 (without SPIN689D) receives direct op318 entry guards
        self.assertEqual(3, sum(1 for e in SplFile.from_bytes((ovr / "SPIN689.SPL").read_bytes()).abilities[0].effects
                                if e.opcode == 318 and e.resource == "SPIN689"))

    def test_ceiwd_salamanders_elemental_forms_and_absent_splstate_allocation(self):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-fs-iwd-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        files = {
            "SPPR319.SPL": spl((fx(opcode=146, target=2, timing=1, resource="SPPR319A"),), spell_type=2, level=3),
            "SPPR319A.SPL": spl((fx(opcode=177, target=2, parameter2=2, duration=36, resource="SPPR319B"),), spell_type=2, level=3),
            "SPPR319B.SPL": spl((fx(opcode=146, target=2, timing=1, resource="IPDAM1"),), spell_type=2, level=3),
            "IPDAM1.SPL": spl((fx(opcode=12, target=2, dice=1, sides=4),), spell_type=2, level=3),
            "SPPR517.SPL": spl((fx(opcode=146, target=2, timing=1, resource="SPPR517A"),), spell_type=2, level=5),
            "SPPR517A.SPL": spl((fx(opcode=177, target=2, parameter2=2, duration=42, resource="SPPR517B"),), spell_type=2, level=5),
            "SPPR517B.SPL": spl((fx(opcode=146, target=2, timing=1, resource="IPDAM2"),), spell_type=2, level=5),
            "IPDAM2.SPL": spl((fx(opcode=60, target=2, parameter1=100, duration=6),), spell_type=2, level=5),
            "FSALRING.ITM": itm((fx(opcode=232, parameter2=9, timing=2, resource="#FIREAU"),)),
            "CSALRING.ITM": itm((fx(opcode=232, parameter2=9, timing=2, resource="#FROSTAU"),)),
            "SALFIRE.ITM": itm((fx(opcode=30, parameter1=100, timing=2),)),
            "SALFROS.ITM": itm((fx(opcode=28, parameter1=100, timing=2),)),
            "C0KROBE1.ITM": itm((fx(opcode=232, parameter1=1, timing=2, resource="SPWI418D"),)),
            "SPCL112.SPL": spl((fx(opcode=111, timing=1, resource="FELEM"),), spell_type=4, level=1),
            "SPCL113.SPL": spl((fx(opcode=111, timing=1, resource="EELEM"),), spell_type=4, level=1),
            "SPCL114.SPL": spl((fx(opcode=111, timing=1, resource="WELEM"),), spell_type=4, level=1),
            "FELEM.ITM": itm((fx(opcode=30, parameter1=100, timing=2),)),
            "EELEM.ITM": itm((fx(opcode=135, timing=2, resource="EELEM"),)),
            "WELEM.ITM": itm((fx(opcode=135, timing=2, resource="WELEM"),)),
        }
        ovr = build_synthetic_game(root, edition="iwdee", files=files)
        before = {p.name.upper(): p.read_bytes() for p in ovr.iterdir() if p.is_file()}

        code, out = run_comp303(root)
        self.assertEqual(0, code, out)
        for name, val, state in (
            ("FSALRING", 1, 5), ("SALFIRE", 1, 5), ("C0KROBE1", 1, 5), ("FELEM", 1, 5),
            ("CSALRING", 2, 6), ("SALFROS", 2, 6),
        ):
            eq = ItmFile.from_bytes((ovr / f"{name}.ITM").read_bytes()).global_effects
            self.assertTrue(any(e.opcode == 233 and e.parameter2 == 125 and e.parameter1 == val for e in eq), name)
            self.assertTrue(any(e.opcode == 328 and e.parameter2 == state for e in eq), name)
            self.assertIn("SPPR517A", {e.resource for e in eq if e.opcode == 206}, name)
        for earth_water in ("EELEM", "WELEM"):
            eq = ItmFile.from_bytes((ovr / f"{earth_water}.ITM").read_bytes()).global_effects
            self.assertIn("SPPR517A", {e.resource for e in eq if e.opcode == 206}, earth_water)
        for form_spl in ("SPCL112", "SPCL113", "SPCL114"):
            fx_list = SplFile.from_bytes((ovr / f"{form_spl}.SPL").read_bytes()).abilities[0].effects
            self.assertIn("SPPR517B", {e.resource for e in fx_list if e.opcode == 321}, form_spl)
        for absent in ("PLYSALA.ITM", "FINBALOR.SPL", "SPIN689D.SPL"):
            self.assertFalse((ovr / absent).exists(), absent)

        ucode, uout = run_comp303(root, uninstall=True)
        self.assertEqual(0, ucode, uout)
        self.assertEqual(before, {p.name.upper(): p.read_bytes() for p in ovr.iterdir() if p.is_file()})

    def test_allocates_missing_splstate_and_converges_we_overwrite(self):
        tmp = tempfile.TemporaryDirectory(prefix="cbr-fs-ow-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        files = {
            "SPPR517.SPL": spl((fx(opcode=148, target=4, timing=1, resource="SPPR517A"),), spell_type=2, level=5),
            "SPPR517A.SPL": spl((fx(opcode=272, target=2, duration=42, resource="SPPR517B"),), spell_type=2, level=5),
            "SPPR517B.SPL": spl((fx(opcode=60, target=2, parameter1=100, duration=6),), spell_type=2, level=5),
            "SPIN689.SPL": spl((fx(opcode=272, target=2, duration=42, resource="IPDAM2"),), spell_type=4, level=1),
            "SPIN644.SPL": spl((fx(opcode=232, parameter1=1, timing=9, resource="BALSHLD2"),
                                fx(opcode=233, parameter1=99, parameter2=125, timing=9),
                                fx(opcode=206, timing=9, resource="SPPR517A")), spell_type=4, level=1),
            "SALGRFIR.ITM": itm((fx(opcode=233, parameter1=9, parameter2=125, timing=2),
                                 fx(opcode=206, timing=2, resource="SPPR517A"))),
        }
        ovr = build_synthetic_game(root, edition="nostate", files=files)
        code, out = run_comp303(root)
        self.assertEqual(0, code, out)

        splstate_txt = (ovr / "SPLSTATE.IDS").read_text(encoding="ascii")
        self.assertIn("5 RED_FIRESHIELD", splstate_txt)
        self.assertIn("6 BLUE_FIRESHIELD", splstate_txt)
        fx_644 = SplFile.from_bytes((ovr / "SPIN644.SPL").read_bytes()).abilities[0].effects
        self.assertEqual([(1, 125)], [(e.parameter1, e.parameter2) for e in fx_644 if e.opcode == 233])
        self.assertEqual(1, len([e for e in fx_644 if e.opcode == 206 and e.resource == "SPPR517A"]))
        self.assertLess(max(i for i, e in enumerate(fx_644) if e.opcode in (233, 328, 206)),
                        next(i for i, e in enumerate(fx_644) if e.opcode == 232))
        sal_fx = ItmFile.from_bytes((ovr / "SALGRFIR.ITM").read_bytes()).global_effects
        self.assertEqual([(1, 125)], [(e.parameter1, e.parameter2) for e in sal_fx if e.opcode == 233])
        # Plain SPIN689 (without SPIN689D) receives direct op318 entry guards
        self.assertEqual(3, sum(1 for e in SplFile.from_bytes((ovr / "SPIN689.SPL").read_bytes()).abilities[0].effects
                                if e.opcode == 318 and e.resource == "SPIN689"))
