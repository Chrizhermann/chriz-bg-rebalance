"""Potion uniqueness (330/331) and the Heroism family (332).

Real WeiDU on disposable synthetic games only. The fixtures mirror the shapes
seen in an installed EET game (vanilla/SCS potion copies, a native refresh, a
leading self-guard, Bardic Wonders' Heroism spells) plus Item Revisions-style
linked spells, so the tests cover what can break at install time: which
resources change, that original effects survive, the reserved spell state, and
a clean uninstall.
"""
from __future__ import annotations

import struct
import dataclasses
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.ie_formats import IdsFile, ItmAbility, ItmFile, SplAbility, SplEffect, SplFile, make_spl
from tests.test_cloud_forms import Game, ROOT, WEIDU
from tests.test_flail_of_ages import strings

OLD = ("This spell and Heroism are non-cumulative with each other, and the more "
       "recently applied spell will remove the effects of the other.")
NEW = ("This spell, Heroism and the Potion of Heroism are non-cumulative: while one "
       "of them is active on a creature, the others have no effect on it until it ends.")
TEXTS = [
    "Unrelated shared text.",
    "Greater Heroism\n\nA +15% bonus to Hit Points and THAC0 set to 85% of base. " + OLD,
    "Scroll of Greater Heroism\n\n" + OLD,
]
SPLSTATE = "IDS V1.0\n0 HOPELESSNESS\n68 BUFF_ENHANCEMENT\n240 FOREIGN_240\n"
SPLPROT_ROWS = ("0_ANYONE 0x106 0 1", "1_UNUSED 60 1 1", "2_SOURCE 0x100 * *")
STATE_ROW = "3_SPLSTATE=n 0x112 -1 1"


def fx(op, tg=1, p1=0, p2=0, *, tm=0, du=0, res="", rs=1, **kwargs):
    return SplEffect(opcode=op, target=tg, power=4, parameter1=p1, parameter2=p2,
                     timing=tm, resist_dispel=rs, duration=du, resource=res, **kwargs)


def refresh(resref):
    return SplEffect(opcode=321, target=1, parameter2=2, timing=1, resist_dispel=2, resource=resref)


def item(*effects, category=9, target=5, description=0):
    header = bytearray(0x72)
    struct.pack_into("<H", header, 0x1C, category)
    ability = bytearray(0x38)
    ability[0] = 3
    ability[0x0C] = target
    return ItmFile(abilities=(ItmAbility(raw=bytes(ability), effects=tuple(effects)),),
                   header_raw=bytes(header), identified_description=description).to_bytes()


def spell(*effects, description=-1, target=1):
    raw = bytearray(make_spl((SplAbility(1, target, 48, tuple(effects)),)).to_bytes())
    struct.pack_into("<i", raw, 0x50, description)
    return bytes(raw)


COSMETIC = (fx(142, 1, 0, 22, du=600), fx(139, 1, 16233, tm=1), fx(174, 1, tm=4, du=600, res="EFF_E04"))
HEROISM = (fx(18, 1, 110, 2, du=600), fx(54, 2, 90, 2, du=600),
           fx(328, 1, 1, 68, du=600, special=1), *COSMETIC)


def heroism_spell(hp, thac0, controls, *extra, description=-1):
    return spell(*(fx(321, 2, tm=1, res=r, rs=3) for r in controls),
                 fx(18, 2, hp, 2, du=600, rs=3), fx(54, 2, thac0, 2, du=600, rs=3), *extra,
                 fx(142, 2, 0, 22, du=600, rs=3), fx(328, 2, 0, 68, du=600, rs=3, special=1),
                 fx(139, 2, 217413, tm=1, rs=3), description=description)


def synthetic(*, bardic=True, state_row=True):
    resources = {
        "POTN09.ITM": item(*HEROISM),
        # SCS's copy: same gameplay, other order and cosmetics.
        "DW#PTN09.ITM": item(HEROISM[1], HEROISM[0], HEROISM[2]),
        # Oil of Speed: a leading self-guard must keep rejecting before removal.
        "POTN14.ITM": item(fx(324, 1, 138, 110, res="POTN14"), fx(16, 1, du=300), COSMETIC[1]),
        # Native refresh on the original only.
        "POTN60.ITM": item(fx(321, 1, tm=1, res="POTN60", rs=0), fx(6, 1, 4, du=900), COSMETIC[1]),
        "DW#PTN60.ITM": item(fx(6, 1, 4, du=900)),
        "POTN29.ITM": item(fx(19, 1, 1, du=300), fx(49, 1, 1, du=300), COSMETIC[1]),
        "POTN08.ITM": item(fx(17, 1, 9, tm=1), COSMETIC[1]),
        # A Potion of Power variant with independent instant damage.
        "PTION41.ITM": item(fx(18, 1, 10, du=240), fx(12, 2, 0, 524288, tm=1, dice_number=6, dice_size=6)),
        # Item Revisions style: payload in a same-named spell with its own ward.
        "POTN24.ITM": item(fx(146, 1, 0, 1, tm=1, res="POTN24"), COSMETIC[1]),
        "POTN24.SPL": spell(fx(206, 1, res="POTN24", du=300), fx(18, 1, 10, du=300), target=5),
        # Same style without a ward: keep-first through the item.
        "POTN45.ITM": item(fx(146, 1, 0, 1, tm=1, res="POTN45"), COSMETIC[1]),
        "POTN45.SPL": spell(fx(18, 1, 10, du=300), fx(44, 1, 18, 1, du=300), target=5),
        # The Red Potion and its helper: refresh covers both.
        "POTN15.ITM": item(COSMETIC[1], fx(146, 1, 0, 1, tm=1, res="POTN15"), fx(31, 1, 50, du=7200)),
        "POTN15.SPL": spell(fx(0, 1, 5, du=7200), target=5),
        "POTN13.ITM": item(fx(12, 2, 0, 524288, tm=1, dice_number=5, dice_size=6), target=4),
        "AIDLIKE.SPL": spell(fx(18, 2, 8, 0, du=600, rs=3), fx(54, 2, 90, 2, du=600, rs=3)),
        "SPLSTATE.IDS": SPLSTATE.encode(),
        "SPLPROT.2DA": ("\n".join(["2DA V1.0", "0", "        STAT VALUE RELATION", *SPLPROT_ROWS,
                                   *([STATE_ROW] if state_row else [])]) + "\n").encode(),
    }
    if bardic:
        resources.update({
            "C0BW202.SPL": heroism_spell(110, 90, ("C0BW202", "C0BW502")),
            "C0BW502.SPL": heroism_spell(115, 85, ("C0BW202", "C0BW502"), fx(325, 2, 2, du=600, rs=3),
                                         description=1),
            # A Gallant copy names its sibling copies.
            "C0GA202.SPL": heroism_spell(110, 90, ("C0GA202", "C0GA502")),
            "C0BWSC5.ITM": item(fx(147, 1, tm=1, res="C0BW502"), category=11, target=1, description=2),
        })
    return resources


def effects_of(blob):
    if blob[:4] == b"ITM ":
        return list(ItmFile.from_bytes(blob).abilities[0].effects)
    return list(SplFile.from_bytes(blob).abilities[0].effects)


def run(game, *components, uninstall=False, tp2="setup-chriz-bg-rebalance.tp2"):
    p = subprocess.run([str(WEIDU), tp2, "--force-uninstall-list" if uninstall else "--force-install-list",
                        *map(str, components), "--language", "0", "--use-lang", "en_us",
                        "--no-exit-pause", "--quick-log"],
                       cwd=game.root, capture_output=True, text=True, timeout=120)
    return p.returncode, p.stdout + p.stderr


class PotionUniquenessTests(unittest.TestCase):
    def library(self, game, *, name="direct", language="en_us"):
        (game.root / f"{name}.tp2").write_text(f'''BACKUP ~{name}-backup~
AUTHOR ~test~
ALWAYS
 INCLUDE ~chriz-bg-rebalance/lib/potion_uniqueness.tpa~
END
LANGUAGE ~English~ ~english~ ~chriz-bg-rebalance/languages/english/setup.tra~
BEGIN ~potion overwrite~
LAF cbr_install_potion_uniqueness INT_VAR potions=1 heroism=1 END
''')
        result=subprocess.run([str(WEIDU),f'{name}.tp2','--force-install-list','0','--language','0','--use-lang',language,'--no-exit-pause','--quick-log'],cwd=game.root,capture_output=True,text=True,timeout=60)
        self.assertEqual(0,result.returncode,result.stdout+result.stderr)
        self.assertNotIn('INSTALLED WITH WARNINGS',result.stdout+result.stderr)
        return result.stdout+result.stderr

    def test_changed_copy_effects_and_existing_controls_are_overwritten(self):
        resources=synthetic()
        resources['DW#PTN09.ITM']=item(fx(18,1,999,du=600),fx(12,2,tm=1),fx(328,1,p2=68,du=1))
        game=self.game(resources);self.library(game)
        states=self.states(game);own=states['CBR_POTION_POTN09'];family=states['CBR_HEROISM_FAMILY']
        for name in ('POTN09.ITM','DW#PTN09.ITM'):
            effects=effects_of(game.snapshot()[name]);self.assertEqual({own,family},{e.parameter1 for e in effects if e.opcode==324})
        before=game.snapshot()
        for name in ('POTN09.ITM','DW#PTN09.ITM'):
            itm=ItmFile.from_bytes(before[name]);ability=itm.abilities[0]
            effects=tuple(dataclasses.replace(e,duration=1,power=99,probability1=3) if e.opcode in (324,328) and (e.parameter1==own or e.parameter2==own) else e for e in ability.effects)
            (game.override/name).write_bytes(dataclasses.replace(itm,abilities=(dataclasses.replace(ability,effects=effects),)).to_bytes())
        self.library(game,name='repair')
        self.assertEqual(before,game.snapshot())

    def test_missing_effects_headers_and_original_potion_still_get_family(self):
        resources=synthetic(bardic=False)
        resources.pop('POTN09.ITM')
        resources['DW#PTN09.ITM']=ItmFile(abilities=(),header_raw=item()[:0x72]).to_bytes()
        game=self.game(resources);self.library(game)
        effects=effects_of(game.snapshot()['DW#PTN09.ITM'])
        self.assertEqual(2,sum(e.opcode==324 for e in effects));self.assertEqual(2,sum(e.opcode==328 for e in effects))
        self.assertEqual({600},{e.duration for e in effects if e.opcode==328})

    def test_empty_slices_ignore_unused_addresses_and_keep_trailing_data(self):
        resources = synthetic()
        for name, source in (('POTN09.ITM', item()), ('C0BW202.SPL', spell())):
            raw = bytearray(source)
            struct.pack_into('<H', raw, 0x6e, 0xffff)
            ab = struct.unpack_from('<I', raw, 0x64)[0]
            struct.pack_into('<H', raw, ab + 0x20, 0xffff)
            resources[name] = bytes(raw)
        raw = bytearray(ItmFile(abilities=(), header_raw=item()[:0x72]).to_bytes())
        struct.pack_into('<H', raw, 0x6e, 0xffff)
        struct.pack_into('<I', raw, 0x64, 0xffffff)
        resources['DW#PTN09.ITM'] = bytes(raw) + b'TRAILER'
        game = self.game(resources); self.library(game)
        for name in ('POTN09.ITM', 'C0BW202.SPL', 'DW#PTN09.ITM'):
            result = game.snapshot()[name]
            if name == 'DW#PTN09.ITM':
                self.assertTrue(result.endswith(b'TRAILER'))
                result = result[:-7]
            self.assertTrue(any(e.opcode == 324 for e in effects_of(result)), name)
        before = game.snapshot(); self.library(game, name='repeat')
        self.assertEqual(before, game.snapshot())

    def test_missing_and_malformed_marker_tables_are_repaired(self):
        variants=[{}, {'SPLSTATE.IDS':b'IDS V1.0\nbad CBR_POTION_POTN09\n999 CBR_POTION_POTN09\n',
                        'SPLPROT.2DA':b'2DA V1.0\n0\n RELATION STAT VALUE EXTRA\nCBR_SPLSTATE_ACTIVE bad bad bad x\n'}]
        for tables in variants:
            resources=synthetic(bardic=False);resources.pop('SPLSTATE.IDS');resources.pop('SPLPROT.2DA');resources.update(tables)
            game=self.game(resources);self.library(game)
            states=self.states(game)
            values=[v for k,v in states.items() if k.startswith('CBR_POTION_') or k=='CBR_HEROISM_FAMILY']
            self.assertTrue(all(0<=v<=255 for v in values));self.assertEqual(len(values),len(set(values)))
            self.assertIn('274 -1 1',(game.override/'SPLPROT.2DA').read_text())
            before=game.snapshot();self.library(game,name='repeat');self.assertEqual(before,game.snapshot())

    def test_exhaustion_omits_only_unavailable_families_and_keeps_refresh(self):
        for free in (0, 1):
            with self.subTest(free=free):
                resources = synthetic()
                resources["POTN09.ITM"] = item(fx(324, 1, 138, 110, res="POTN09"), *HEROISM)
                full = "IDS V1.0\n" + "".join(f"{i} FOREIGN_{i}\n" for i in range(256-free))
                resources["SPLSTATE.IDS"] = full.encode()
                game = self.game(resources)
                output = self.library(game)
                states = self.states(game)
                owned = {k:v for k,v in states.items() if k.startswith("CBR_POTION_") or k == "CBR_HEROISM_FAMILY"}
                self.assertEqual(free, len(owned))
                self.assertEqual(set(range(256-free, 256)), set(owned.values()))
                for i in range(256-free):
                    self.assertEqual(i, states[f"FOREIGN_{i}"])
                logs = [line for line in output.splitlines() if "no unused SPLSTATE slot for" in line]
                self.assertGreater(len(logs), 1)
                self.assertEqual(len(logs), len(set(logs)))
                self.assertNotIn("WARNING", output)
                self.assertTrue(any(e.opcode == 321 for e in effects_of(game.snapshot()["POTN60.ITM"])))
                if not free:
                    self.assertEqual(full.encode(), (game.override / "SPLSTATE.IDS").read_bytes())
                    for name in ("POTN09.ITM", "DW#PTN09.ITM", "POTN45.ITM", "C0BW202.SPL", "C0BW502.SPL"):
                        self.assertEqual(resources[name], game.snapshot()[name], name)
                before = game.snapshot()
                self.library(game, name="repeat")
                self.assertEqual(before, game.snapshot())

    def test_exhaustion_retires_stale_family_controls(self):
        game = self.game(synthetic())
        self.library(game)
        old = {k:v for k,v in self.states(game).items() if k.startswith("CBR_POTION_") or k == "CBR_HEROISM_FAMILY"}
        full = "IDS V1.0\n" + "".join(f"{i} FOREIGN_{i}\n" for i in range(256))
        full += "".join(f"{v} {k}\n" for k,v in old.items())
        path = game.override / "POTN09.ITM"
        itm = ItmFile.from_bytes(path.read_bytes())
        ability = itm.abilities[0]
        # Orphan markers still need retiring when the owning guard is missing.
        effects = tuple(e for e in ability.effects if e.opcode != 324)
        path.write_bytes(dataclasses.replace(itm, abilities=(dataclasses.replace(ability, effects=effects),)).to_bytes())
        (game.override / "SPLSTATE.IDS").write_text(full, newline="\n")
        self.library(game, name="exhausted")
        self.assertEqual(full.encode(), (game.override / "SPLSTATE.IDS").read_bytes())
        for name in ("POTN09.ITM", "DW#PTN09.ITM", "POTN45.ITM", "C0BW202.SPL", "C0BW502.SPL"):
            effects = effects_of(game.snapshot()[name])
            self.assertFalse(any((e.opcode == 324 and e.parameter1 in old.values()) or
                                 (e.opcode == 328 and e.parameter2 in old.values()) for e in effects), name)
            expected_payload = [e for e in effects_of(synthetic()[name]) if e.opcode not in (321, 324, 328)]
            self.assertEqual(expected_payload, [e for e in effects if e.opcode not in (321, 324, 328)], name)
        before = game.snapshot()
        self.library(game, name="exhausted_repeat")
        self.assertEqual(before, game.snapshot())

    def test_foreign_alias_reallocates_only_its_family(self):
        game = self.game(synthetic())
        self.library(game)
        old = self.states(game)
        prior = old["CBR_POTION_POTN09"]
        path = game.override / "SPLSTATE.IDS"
        path.write_bytes(path.read_bytes() + f"{prior} FOREIGN_ALIAS\n".encode())
        self.library(game, name="reallocated")
        states = self.states(game)
        self.assertNotEqual(prior, states["CBR_POTION_POTN09"])
        self.assertEqual(prior, states["FOREIGN_ALIAS"])
        self.assertEqual(old["CBR_HEROISM_FAMILY"], states["CBR_HEROISM_FAMILY"])
        effects = effects_of(game.snapshot()["POTN09.ITM"])
        self.assertEqual({states["CBR_POTION_POTN09"], states["CBR_HEROISM_FAMILY"]},
                         {e.parameter1 for e in effects if e.opcode == 324})
        self.assertFalse(any(e.opcode == 328 and e.parameter2 == prior for e in effects))

    def test_deep_links_cycles_and_instant_payloads_continue(self):
        resources=synthetic(bardic=False)
        resources['POTN60.ITM']=item(fx(146,1,tm=1,res='LINK1'))
        for i in range(1,5):resources[f'LINK{i}.SPL']=spell(fx(146,1,tm=1,res='LINK1' if i==4 else f'LINK{i+1}'),*( [fx(6,1,4,du=900)] if i==4 else [] ))
        game=self.game(resources);self.library(game)
        effects=effects_of(game.snapshot()['POTN60.ITM'])
        self.assertTrue({'LINK1','LINK2','LINK3','LINK4','POTN60','DW#PTN60'}.issubset({e.resource for e in effects if e.opcode==321}))
        for i in range(1,5):self.assertEqual(resources[f'LINK{i}.SPL'],game.snapshot()[f'LINK{i}.SPL'])
        power=effects_of(game.snapshot()['PTION41.ITM'])
        self.assertEqual(12,power[0].opcode);self.assertTrue(any(e.opcode==324 for e in power[1:]))

    def test_lasting_native_ward_cannot_veto_a_refresh(self):
        resources=synthetic(bardic=False)
        resources['POTN14.ITM']=item(fx(206,1,du=300,res='POTN14'),fx(16,1,du=300))
        game=self.game(resources);self.library(game)
        self.assertEqual([refresh('POTN14'),fx(16,1,du=300)],effects_of(game.snapshot()['POTN14.ITM']))

    def test_saved_probabilistic_and_unusual_targets_receive_controls(self):
        resources=synthetic()
        resources['C0GA202.SPL']=spell(fx(18,3,110,2,du=777,probability1=20,save_type=1,tm=3))
        game=self.game(resources);self.library(game)
        effects=effects_of(game.snapshot()['C0GA202.SPL'])
        self.assertEqual((324,3),(effects[0].opcode,effects[0].target))
        self.assertEqual(777,effects[-1].duration)
        self.assertEqual(effects_of(resources['C0GA202.SPL'])[0],effects[1])

    def test_shared_slices_reverse_table_and_trailer_preserve_foreign_effects(self):
        original=synthetic()['POTN09.ITM'];ab=struct.unpack_from('<I',original,0x64)[0];fxoff=struct.unpack_from('<I',original,0x6a)[0]
        raw=bytearray(original[:0x72]+original[fxoff:]+original[ab:fxoff]+b'TAIL')
        struct.pack_into('<I',raw,0x64,0x72+len(original)-fxoff);struct.pack_into('<I',raw,0x6a,0x72)
        resources=synthetic(bardic=False);resources['POTN09.ITM']=bytes(raw)
        game=self.game(resources);self.library(game)
        after=game.snapshot()['POTN09.ITM'];self.assertTrue(after.endswith(b'TAIL'))
        self.assertEqual(2,sum(e.opcode==324 for e in effects_of(after[:-4]) if e.target==1))

    def test_other_text_and_other_language(self):
        for language in ('en_us','de_de'):
            resources=synthetic();resources['C0BW502.SPL']=spell(fx(18,2,115,2,du=600),description=0)
            game=self.game(resources)
            if language=='de_de':
                target=game.root/'lang/de_de/dialog.tlk';target.parent.mkdir();target.write_bytes(game.tlk.read_bytes())
            self.library(game,language=language)
            blob=game.snapshot()['C0BW502.SPL'];ref=struct.unpack_from('<i',blob,0x50)[0]
            if language=='en_us':
                expected=json.loads((Path(__file__).parent/'fixtures/potion_heroism_descriptions.json').read_text(encoding='utf8'))['C0BW502']
                self.assertEqual(expected,strings(game.tlk)[ref].replace('\r\n','\n'))
            else:self.assertEqual(0,ref)

    def game(self, resources):
        holder = tempfile.TemporaryDirectory(prefix="cbr-potions-")
        self.addCleanup(holder.cleanup)
        return Game(Path(holder.name), resources, public=True, texts=TEXTS)

    def install(self, game, *components):
        code, output = run(game, *components)
        self.assertEqual(0, code, output)
        self.assertNotIn("NOT INSTALLED", output)
        self.assertNotIn("INSTALLED WITH WARNINGS", output)
        return output

    def states(self, game):
        ids = IdsFile.from_text((game.override / "SPLSTATE.IDS").read_text())
        return {symbol.upper(): value for value, symbol in ids.entries}

    def assert_keep_first(self, before, after, own, states, row, duration):
        """Guards lead every buff batch, markers trail, originals are intact."""
        def guard(e):
            return (e.opcode == 324 and e.resource == own and e.parameter1 in states
                    and e.parameter2 == row and e.duration == 0 and e.timing == 0)

        def marker(e):
            return e.opcode == 328 and e.parameter2 in states and e.special == 1

        self.assertEqual(effects_of(before), [e for e in after if not guard(e) and not marker(e)])
        for target in {e.target for e in effects_of(before) if e.opcode not in (139, 142, 174, 328)}:
            batch = [e for e in after if e.target == target]
            self.assertEqual(states, {e.parameter1 for e in batch[:len(states)] if guard(e)}, own)
        trailing = after[-len(states):]
        self.assertTrue(all(marker(e) for e in trailing), own)
        self.assertEqual(states, {e.parameter2 for e in trailing})
        self.assertEqual({duration}, {e.duration for e in trailing})
        self.assertEqual({max(e.target for e in after if guard(e))}, {e.target for e in trailing})

    def test_330_and_332_patch_only_matching_resources_and_uninstall(self):
        game = self.game(synthetic())
        before = game.original
        output = self.install(game, 330, 332)
        after = game.snapshot()
        states = self.states(game)
        own, family = states["CBR_POTION_POTN09"], states["CBR_HEROISM_FAMILY"]
        power = states["CBR_POTION_POTN45"]
        self.assertTrue({own, family, power}.isdisjoint({0, 68, 240}))
        self.assertEqual(3, len({own, family, power}))
        self.assertEqual(before["SPLPROT.2DA"], after["SPLPROT.2DA"])  # reused row 3

        for potion in ("POTN09.ITM", "DW#PTN09.ITM"):
            self.assert_keep_first(before[potion], effects_of(after[potion]), potion[:-4],
                                   {own, family}, 3, 600)
        self.assert_keep_first(before["POTN45.ITM"], effects_of(after["POTN45.ITM"]), "POTN45",
                               {power}, 3, 300)
        for spl in ("C0BW202.SPL", "C0BW502.SPL", "C0GA202.SPL"):
            self.assert_keep_first(before[spl], effects_of(after[spl]), spl[:-4], {family}, 3, 600)

        oil = effects_of(before["POTN14.ITM"])
        self.assertEqual([oil[0], refresh("POTN14"), *oil[1:]], effects_of(after["POTN14.ITM"]))
        native = effects_of(before["POTN60.ITM"])
        self.assertEqual([refresh("DW#PTN60"), refresh("POTN60"), *native[1:]], effects_of(after["POTN60.ITM"]))
        self.assertEqual([refresh("DW#PTN60"), refresh("POTN60"), *effects_of(before["DW#PTN60.ITM"])],
                         effects_of(after["DW#PTN60.ITM"]))
        self.assertEqual([refresh("POTN15"), *effects_of(before["POTN15.ITM"])],
                         effects_of(after["POTN15.ITM"]))
        self.assertEqual([refresh("POTN29"), *effects_of(before["POTN29.ITM"])],
                         effects_of(after["POTN29.ITM"]))

        for unchanged in ("POTN08.ITM", "POTN24.SPL", "POTN45.SPL",
                          "POTN15.SPL", "POTN13.ITM", "AIDLIKE.SPL"):
            self.assertEqual(before[unchanged], after[unchanged], unchanged)
        self.assertNotEqual(before["PTION41.ITM"], after["PTION41.ITM"])
        self.assertNotEqual(before["POTN24.ITM"], after["POTN24.ITM"])
        self.assertEqual(12, effects_of(after["PTION41.ITM"])[0].opcode)

        texts = strings(game.tlk)
        for resource, offset in (("C0BW502.SPL", 0x50), ("C0BWSC5.ITM", 0x54)):
            text = texts[struct.unpack_from("<i", after[resource], offset)[0]]
            self.assertIn(NEW, text)
            self.assertNotIn(OLD, text)
        self.assertIn("15%", texts[struct.unpack_from("<i", after["C0BW502.SPL"], 0x50)[0]])

        code, output = run(game, 330, 332, uninstall=True)
        self.assertEqual(0, code, output)
        self.assertEqual(game.original, game.snapshot())
        # WeiDU keeps appended strings; the original entries must be intact.
        self.assertEqual(game.original_texts, strings(game.tlk)[:len(game.original_texts)])

    def test_331_keeps_genius_stacking(self):
        game = self.game(synthetic())
        self.install(game, 331)
        after = game.snapshot()
        self.assertEqual(game.original["POTN29.ITM"], after["POTN29.ITM"])
        self.assertNotEqual(game.original["POTN14.ITM"], after["POTN14.ITM"])
        self.assertEqual(game.original["C0BW202.SPL"], after["C0BW202.SPL"])

    def test_repeat_application_over_installed_components_changes_nothing(self):
        game = self.game(synthetic())
        self.install(game, 330, 332)
        installed = game.snapshot()
        installed_tlk = game.tlk.read_bytes()
        (game.root / "repeat.tp2").write_text(
            "BACKUP ~repeat-backup~\nAUTHOR ~test~\n"
            "ALWAYS\n"
            "  INCLUDE ~chriz-bg-rebalance/lib/tempus_holy_power.tpa~\n"
            "  INCLUDE ~chriz-bg-rebalance/lib/tempus_spec_apr_eeex.tpa~\n"
            "  INCLUDE ~chriz-bg-rebalance/lib/potion_uniqueness.tpa~\n"
            "END\n"
            "LANGUAGE ~English~ ~english~ ~chriz-bg-rebalance/languages/english/setup.tra~\n"
            "BEGIN ~repeat~\n"
            "LAF cbr_install_potion_uniqueness INT_VAR potions = 1 heroism = 1 END\n")
        code, output = run(game, 0, tp2="repeat.tp2")
        self.assertEqual(0, code, output)
        self.assertEqual(installed, game.snapshot())
        self.assertEqual(installed_tlk, game.tlk.read_bytes())

    def test_332_without_bardic_or_state_row_guards_the_potion(self):
        game = self.game(synthetic(bardic=False, state_row=False))
        self.install(game, 332)
        after = game.snapshot()
        family = self.states(game)["CBR_HEROISM_FAMILY"]
        rows = after["SPLPROT.2DA"].decode().split()
        self.assertEqual(["CBR_SPLSTATE_ACTIVE", "274", "-1", "1"],
                         rows[rows.index("CBR_SPLSTATE_ACTIVE"):][:4])
        for potion in ("POTN09.ITM", "DW#PTN09.ITM"):
            self.assert_keep_first(game.original[potion], effects_of(after[potion]), potion[:-4],
                                   {family}, 3, 600)
        changed = {name for name in after if after[name] != game.original.get(name)}
        self.assertEqual({"POTN09.ITM", "DW#PTN09.ITM", "SPLSTATE.IDS", "SPLPROT.2DA"}, changed)

    def test_331_casting_only_spl_overflow_fx_offset_is_skipped_safely(self):
        resources = synthetic(bardic=False)
        resources["M___EEEX.LUA"] = b"-- eeex\n"
        resources["POTN29.ITM"] = item(fx(146, 1, tm=1, res="OVFSPL"))
        # Casting-only SPL V1 header with fx_off=0x7ffffff0, eq_first=0, eq_count=1
        ovf = bytearray(0x72)
        ovf[:8] = b"SPL V1  "
        struct.pack_into("<I", ovf, 0x64, 0x72)
        struct.pack_into("<H", ovf, 0x68, 0)
        struct.pack_into("<I", ovf, 0x6a, 0x7FFFFFF0)
        struct.pack_into("<HH", ovf, 0x6e, 0, 1)
        resources["OVFSPL.SPL"] = bytes(ovf)
        game = self.game(resources)
        self.install(game, 331)
        self.assertEqual(bytes(ovf), game.snapshot()["OVFSPL.SPL"])

    def test_malformed_potn29_header_with_unreadable_ability_table_is_left_alone(self):
        resources = synthetic(bardic=False)
        bad_itm = bytearray(0x72)
        bad_itm[:8] = b"ITM V1  "
        struct.pack_into("<H", bad_itm, 0x1c, 9)
        struct.pack_into("<I", bad_itm, 0x64, 0x72)
        struct.pack_into("<H", bad_itm, 0x68, 1)
        struct.pack_into("<I", bad_itm, 0x6a, 0x72)
        resources["POTN29.ITM"] = bytes(bad_itm)
        game = self.game(resources)
        self.install(game, 331)
        self.assertEqual(bytes(bad_itm), game.snapshot()["POTN29.ITM"])

    def test_malformed_potn29_with_spl_signature_is_left_alone(self):
        resources = synthetic(bardic=False)
        bad_spl_as_itm = bytearray(0xC2)
        bad_spl_as_itm[:8] = b"SPL V1  "
        struct.pack_into("<I", bad_spl_as_itm, 0x64, 0x72)
        struct.pack_into("<H", bad_spl_as_itm, 0x68, 2)
        struct.pack_into("<I", bad_spl_as_itm, 0x6A, 0xC2)
        resources["POTN29.ITM"] = bytes(bad_spl_as_itm)
        game = self.game(resources)
        self.install(game, 331)
        self.assertEqual(bytes(bad_spl_as_itm), game.snapshot()["POTN29.ITM"])

    def test_r17_shared_effect_slices_stay_within_u16_bounds(self):
        # 256 abilities sharing the same 255-effect slice would overflow uint16 if expanded naively.
        resources = synthetic(bardic=False)
        hdr = bytearray(0x72)
        hdr[:8] = b"ITM V1  "
        struct.pack_into("<H", hdr, 0x1C, 9)
        ab_off = 0x72
        n_ab = 256
        fx_off = ab_off + n_ab * 0x38
        struct.pack_into("<I", hdr, 0x64, ab_off)
        struct.pack_into("<H", hdr, 0x68, n_ab)
        struct.pack_into("<I", hdr, 0x6A, fx_off)
        struct.pack_into("<HH", hdr, 0x6E, 0, 0)
        abilities = bytearray()
        for _ in range(n_ab):
            ab = bytearray(0x38)
            ab[0] = 3
            ab[0x0C] = 5  # self / drink
            struct.pack_into("<H", ab, 0x1E, 255)
            struct.pack_into("<H", ab, 0x20, 0)
            abilities.extend(ab)
        # 255 benign stat-bonus effects (opcode 19, param1=1, timing=0, du=60)
        shared_fx = fx(19, 1, tm=0, du=60).to_bytes() * 255
        resources["M___EEEX.LUA"] = b"-- eeex\n"
        resources["POTN29.ITM"] = bytes(hdr + abilities + shared_fx)
        game = self.game(resources)
        self.install(game, 331)
        patched = game.snapshot()["POTN29.ITM"]
        p_ab_off = struct.unpack_from("<I", patched, 0x64)[0]
        p_ab_cnt = struct.unpack_from("<H", patched, 0x68)[0]
        p_fx_off = struct.unpack_from("<I", patched, 0x6A)[0]
        self.assertEqual(256, p_ab_cnt)
        total_fx = (len(patched) - p_fx_off) // 48
        self.assertEqual(256, total_fx)
        self.assertEqual(402, struct.unpack_from("<H", patched, p_fx_off)[0])
        self.assertEqual(b"CBRPGUNQ", patched[p_fx_off + 0x14:p_fx_off + 0x1C])
        for i in range(p_ab_cnt):
            cnt, first = struct.unpack_from("<HH", patched, p_ab_off + i * 0x38 + 0x1E)
            self.assertEqual((256, 0), (cnt, first))

    def test_r22_unreadable_linked_spl_allocates_no_clone(self):
        resources = synthetic(bardic=False)
        resources["M___EEEX.LUA"] = b"-- eeex\n"
        resources["POTN29.ITM"] = item(fx(146, 1, tm=1, res="BADLNK"))
        bad_spl = bytearray(0x72)
        bad_spl[:8] = b"SPL V1  "
        struct.pack_into("<I", bad_spl, 0x64, 0x72)
        struct.pack_into("<H", bad_spl, 0x68, 0)
        struct.pack_into("<I", bad_spl, 0x6A, 0x7FFFFFF0)
        struct.pack_into("<HH", bad_spl, 0x6E, 0, 1)
        resources["BADLNK.SPL"] = bytes(bad_spl)
        game = self.game(resources)
        self.install(game, 331)
        after = game.snapshot()
        self.assertEqual(bytes(bad_spl), after["BADLNK.SPL"])
        clones = [k for k in after if k.startswith("CBRPG") and k.endswith(".SPL")]
        self.assertEqual([], clones)
        self.assertIn(b"BADLNK", after["POTN29.ITM"])

    def test_r23_target1_dose_converted_in_place_and_grenade_preserved(self):
        # One target=1 drink/dose ability (no target=5) + one target=4 grenade ability.
        resources = synthetic(bardic=False)
        resources["M___EEEX.LUA"] = b"-- eeex\n"
        hdr = bytearray(0x72)
        hdr[:8] = b"ITM V1  "
        struct.pack_into("<H", hdr, 0x1C, 9)
        struct.pack_into("<I", hdr, 0x64, 0x72)
        struct.pack_into("<H", hdr, 0x68, 2)
        fx_off = 0x72 + 2 * 0x38
        struct.pack_into("<I", hdr, 0x6A, fx_off)
        ab0 = bytearray(0x38)
        ab0[0] = 3; ab0[0x0C] = 1  # target=1 dose (no target=5 present)
        struct.pack_into("<HH", ab0, 0x1E, 1, 0)
        ab1 = bytearray(0x38)
        ab1[0] = 3; ab1[0x0C] = 4  # target=4 grenade
        struct.pack_into("<HH", ab1, 0x1E, 1, 1)
        effs = fx(19, 4, tm=0, du=60).to_bytes() + fx(12, 10, tm=1, du=0).to_bytes()
        resources["POTN29.ITM"] = bytes(hdr + ab0 + ab1 + effs)
        game = self.game(resources)
        self.install(game, 331)
        patched = game.snapshot()["POTN29.ITM"]
        p_ab_off = struct.unpack_from("<I", patched, 0x64)[0]
        p_ab_cnt = struct.unpack_from("<H", patched, 0x68)[0]
        # No unguarded duplicate ability created; grenade remains target=4 without op402/321 guard.
        self.assertEqual(2, p_ab_cnt)
        self.assertEqual(5, patched[p_ab_off + 0x0C])
        self.assertEqual(4, patched[p_ab_off + 0x38 + 0x0C])
        p_fx_off = struct.unpack_from("<I", patched, 0x6A)[0]
        dose_cnt, dose_first = struct.unpack_from("<HH", patched, p_ab_off + 0x1E)
        dose_ops = [struct.unpack_from("<H", patched, p_fx_off + (dose_first + j) * 48)[0] for j in range(dose_cnt)]
        self.assertTrue(any(op in (321, 326, 402) for op in dose_ops), dose_ops)
        gren_cnt, gren_first = struct.unpack_from("<HH", patched, p_ab_off + 0x38 + 0x1E)
        gren_ops = [struct.unpack_from("<H", patched, p_fx_off + (gren_first + j) * 48)[0] for j in range(gren_cnt)]
        self.assertEqual([12], gren_ops)

    def test_rereview16_p2_13_to_17_clone_collision_overlap_sig_target1_op333(self):
        # P2-13: AAA.SPL -> CBRPG000.SPL avoids overwriting CBRPG000 and stays <=8 chars.
        res13 = synthetic(bardic=False)
        res13["M___EEEX.LUA"] = b"-- eeex\n"
        res13["POTN29.ITM"] = item(fx(146, 1, tm=1, res="AAA"), fx(146, 1, tm=1, res="CBRPG000"))
        res13["AAA.SPL"] = spell(refresh("AAA"), SplEffect(opcode=19, target=1, parameter1=4, timing=0, duration=60))
        res13["CBRPG000.SPL"] = spell(refresh("CBRPG000"), SplEffect(opcode=19, target=1, parameter1=2, timing=0, duration=60))
        g13 = self.game(res13)
        self.install(g13, 331)
        snap13 = g13.snapshot()
        self.assertEqual(res13["CBRPG000.SPL"], snap13["CBRPG000.SPL"])
        clones13 = sorted(k[:-4] for k in snap13 if k.startswith("CBRPG") and k.endswith(".SPL") and k != "CBRPG000.SPL")
        self.assertEqual(2, len(clones13), clones13)
        for c in clones13:
            self.assertLessEqual(len(c), 8)
            self.assertNotEqual("CBRPG000", c)

        # P2-14: 361 overlapping abilities starting at 0 (counts 1..361) stay representable in u16.
        res14 = synthetic(bardic=False)
        res14["M___EEEX.LUA"] = b"-- eeex\n"
        hdr = bytearray(0x72)
        hdr[:8] = b"ITM V1  "
        struct.pack_into("<H", hdr, 0x1C, 9)
        struct.pack_into("<I", hdr, 0x64, 0x72)
        struct.pack_into("<H", hdr, 0x68, 361)
        fx_off = 0x72 + 361 * 0x38
        struct.pack_into("<I", hdr, 0x6A, fx_off)
        abs_buf = bytearray()
        for k in range(1, 362):
            ab = bytearray(0x38)
            ab[0] = 3; ab[0x0C] = 5
            struct.pack_into("<HH", ab, 0x1E, k, 0)
            abs_buf.extend(ab)
        fx_buf = b"".join(SplEffect(opcode=19, target=1, parameter1=1, timing=0, duration=60).to_bytes() for _ in range(361))
        res14["POTN29.ITM"] = bytes(hdr + abs_buf + fx_buf)
        g14 = self.game(res14)
        self.install(g14, 331)
        p14 = g14.snapshot()["POTN29.ITM"]
        ao14, na14, fo14 = struct.unpack_from("<IHI", p14, 0x64)
        self.assertEqual(361, na14)
        total_fx14 = (len(p14) - fo14) // 48
        self.assertEqual(362, total_fx14)
        cnt0, f0 = struct.unpack_from("<HH", p14, ao14 + 0x1E)
        self.assertEqual((2, 0), (cnt0, f0))
        self.assertEqual(402, struct.unpack_from("<H", p14, fo14)[0])
        cnt360, f360 = struct.unpack_from("<HH", p14, ao14 + 360 * 0x38 + 0x1E)
        self.assertEqual((362, 0), (cnt360, f360))

        # P2-15: Altered SPL signature padding ("SPL X1  ") still clones and strips op321.
        res15 = synthetic(bardic=False)
        res15["M___EEEX.LUA"] = b"-- eeex\n"
        res15["POTN29.ITM"] = item(fx(146, 1, tm=1, res="PADHLP"))
        pad_spl = bytearray(spell(refresh("PADHLP"), SplEffect(opcode=19, target=1, parameter1=4, timing=0, duration=60)))
        pad_spl[:8] = b"SPL X1  "
        res15["PADHLP.SPL"] = bytes(pad_spl)
        g15 = self.game(res15)
        self.install(g15, 331)
        snap15 = g15.snapshot()
        c15 = [k for k in snap15 if k.startswith("CBRPG") and k.endswith(".SPL")]
        self.assertEqual(1, len(c15))
        c15_b = snap15[c15[0]]
        self.assertNotIn(b"PADHLP", c15_b[0x72:])

        # P2-16: Potion with target=5 AND target=1 discovers helpers from both.
        res16 = synthetic(bardic=False)
        res16["M___EEEX.LUA"] = b"-- eeex\n"
        hdr16 = bytearray(0x72); hdr16[:8] = b"ITM V1  "
        struct.pack_into("<H", hdr16, 0x1C, 9)
        struct.pack_into("<I", hdr16, 0x64, 0x72); struct.pack_into("<H", hdr16, 0x68, 2)
        struct.pack_into("<I", hdr16, 0x6A, 0x72 + 2 * 0x38)
        ab_d = bytearray(0x38); ab_d[0] = 3; ab_d[0x0C] = 5; struct.pack_into("<HH", ab_d, 0x1E, 1, 0)
        ab_l = bytearray(0x38); ab_l[0] = 3; ab_l[0x0C] = 1; struct.pack_into("<HH", ab_l, 0x1E, 1, 1)
        fx16 = fx(146, 1, tm=1, res="HLPFIVE").to_bytes() + fx(146, 1, tm=1, res="HLPONE").to_bytes()
        res16["POTN29.ITM"] = bytes(hdr16 + ab_d + ab_l + fx16)
        res16["HLPFIVE.SPL"] = spell(refresh("HLPFIVE"), SplEffect(opcode=19, target=1, parameter1=4, timing=0, duration=60))
        res16["HLPONE.SPL"] = spell(refresh("HLPONE"), SplEffect(opcode=19, target=1, parameter1=4, timing=0, duration=60))
        g16 = self.game(res16)
        self.install(g16, 331)
        snap16 = g16.snapshot()
        self.assertEqual(2, len([k for k in snap16 if k.startswith("CBRPG") and k.endswith(".SPL")]))
        self.assertNotIn(b"HLPFIVE", snap16["POTN29.ITM"])
        self.assertNotIn(b"HLPONE", snap16["POTN29.ITM"])

        # P2-17: Empty op333 inside GEN.SPL discovers & redirects implicit GENB.SPL.
        res17 = synthetic(bardic=False)
        res17["M___EEEX.LUA"] = b"-- eeex\n"
        res17["POTN29.ITM"] = item(fx(146, 1, tm=1, res="GEN"))
        res17["GEN.SPL"] = spell(SplEffect(opcode=333, target=1, timing=1, resource=""))
        res17["GENB.SPL"] = spell(refresh("GENB"), SplEffect(opcode=19, target=1, parameter1=4, timing=0, duration=60))
        g17 = self.game(res17)
        self.install(g17, 331)
        snap17 = g17.snapshot()
        c17 = sorted(k for k in snap17 if k.startswith("CBRPG") and k.endswith(".SPL"))
        self.assertEqual(2, len(c17), c17)
        gen_clone = snap17[c17[0]]
        self.assertIn(c17[1][:-4].encode("ascii"), gen_clone)

    def test_rereview17_p1_8_and_p2_8_to_10(self):
        # P1-8: Successive Genius-family items with identical 1-effect dose slices at offset 0.
        res18 = synthetic(bardic=False)
        res18["M___EEEX.LUA"] = b"-- eeex\n"
        res18["DW#PTN29.ITM"] = item(SplEffect(opcode=19, target=1, parameter1=4, timing=0, duration=60))
        res18["POTN29.ITM"] = item(SplEffect(opcode=19, target=1, parameter1=4, timing=0, duration=60))
        g18 = self.game(res18)
        self.install(g18, 331)
        s18 = g18.snapshot()
        for nm in ("DW#PTN29.ITM", "POTN29.ITM"):
            b = s18[nm]
            ao, na, fo = struct.unpack_from("<IHI", b, 0x64)
            self.assertEqual(1, na, nm)
            cnt, first = struct.unpack_from("<HH", b, ao + 0x1E)
            self.assertEqual((2, 0), (cnt, first), nm)
            self.assertEqual(len(b), fo + 2 * 48, nm)
            self.assertEqual(402, struct.unpack_from("<H", b, fo)[0], nm)
            self.assertEqual(19, struct.unpack_from("<H", b, fo + 48)[0], nm)

        # P2-8: Mixed self (target=5) and recipient (target=1) doses emit op402 target=1 vs target=2.
        res28 = synthetic(bardic=False)
        res28["M___EEEX.LUA"] = b"-- eeex\n"
        h28 = bytearray(0x72); h28[:8] = b"ITM V1  "
        struct.pack_into("<H", h28, 0x1C, 9)
        struct.pack_into("<I", h28, 0x64, 0x72); struct.pack_into("<H", h28, 0x68, 2)
        struct.pack_into("<I", h28, 0x6A, 0x72 + 2 * 0x38)
        ab_self = bytearray(0x38); ab_self[0] = 3; ab_self[0x0C] = 5; struct.pack_into("<HH", ab_self, 0x1E, 1, 0)
        ab_rec = bytearray(0x38); ab_rec[0] = 3; ab_rec[0x0C] = 1; struct.pack_into("<HH", ab_rec, 0x1E, 1, 0)
        fx28 = SplEffect(opcode=19, target=2, parameter1=4, timing=0, duration=60).to_bytes()
        res28["POTN29.ITM"] = bytes(h28 + ab_self + ab_rec + fx28)
        g28 = self.game(res28)
        self.install(g28, 331)
        p28 = g28.snapshot()["POTN29.ITM"]
        ao28, na28, fo28 = struct.unpack_from("<IHI", p28, 0x64)
        self.assertEqual(2, na28)
        c0, f0 = struct.unpack_from("<HH", p28, ao28 + 0x1E)
        c1, f1 = struct.unpack_from("<HH", p28, ao28 + 0x38 + 0x1E)
        self.assertEqual(1, p28[fo28 + f0 * 48 + 2])
        self.assertEqual(2, p28[fo28 + f1 * 48 + 2])
        self.assertEqual(2, c0); self.assertEqual(2, c1)

        # P2-9: Blank op333 in GEN.SPL with absent GENB.SPL becomes explicit GENB; blank op333 in ITM discovers ITMB.SPL.
        res29 = synthetic(bardic=False)
        res29["M___EEEX.LUA"] = b"-- eeex\n"
        res29["POTN29.ITM"] = item(fx(146, 1, tm=1, res="GEN"), fx(333, 1, tm=1, res=""))
        res29["GEN.SPL"] = spell(SplEffect(opcode=333, target=1, timing=1, resource=""))
        res29["POTN29B.SPL"] = spell(refresh("POTN29B"), SplEffect(opcode=19, target=1, parameter1=4, timing=0, duration=60))
        g29 = self.game(res29)
        self.install(g29, 331)
        s29 = g29.snapshot()
        c29 = sorted(k for k in s29 if k.startswith("CBRPG") and k.endswith(".SPL"))
        self.assertEqual(2, len(c29), c29)
        gen_c29 = s29[c29[0]]
        gao29, _, gfo29 = struct.unpack_from("<IHI", gen_c29, 0x64)
        self.assertEqual(b"GENB", gen_c29[gfo29 + 0x14:gfo29 + 0x1C].rstrip(b"\x00"))
        # POTN29's blank op333 must have been redirected to the cloned POTN29B.
        self.assertIn(c29[1][:-4].encode("ascii"), s29["POTN29.ITM"])

        # P2-10: Shared 32,800-record casting + ability slice compacts ONCE to 32,799 (not 65,598).
        res30 = synthetic(bardic=False)
        res30["M___EEEX.LUA"] = b"-- eeex\n"
        res30["POTN29.ITM"] = item(fx(146, 1, tm=1, res="BIGGEN"))
        sh = bytearray(0x72); sh[:8] = b"SPL V1  "
        struct.pack_into("<I", sh, 0x64, 0x72); struct.pack_into("<H", sh, 0x68, 1)
        struct.pack_into("<I", sh, 0x6A, 0x72 + 0x28)
        struct.pack_into("<HH", sh, 0x6E, 0, 32800)
        sab = bytearray(0x28); sab[0] = 1; struct.pack_into("<HH", sab, 0x1E, 32800, 0)
        ctrl_fx = refresh("BIGGEN").to_bytes()
        keep_fx = SplEffect(opcode=19, target=1, parameter1=1, timing=0, duration=60).to_bytes()
        res30["BIGGEN.SPL"] = bytes(sh + sab + ctrl_fx + keep_fx * 32799)
        g30 = self.game(res30)
        self.install(g30, 331)
        s30 = g30.snapshot()
        c30 = [k for k in s30 if k.startswith("CBRPG") and k.endswith(".SPL")]
        self.assertEqual(1, len(c30), c30)
        cb30 = s30[c30[0]]
        cao30, _, cfo30 = struct.unpack_from("<IHI", cb30, 0x64)
        eq_f30, eq_c30 = struct.unpack_from("<HH", cb30, 0x6E)
        ab_c30, ab_f30 = struct.unpack_from("<HH", cb30, cao30 + 0x1E)
        self.assertEqual((0, 32799), (eq_f30, eq_c30))
        self.assertEqual((32799, 0), (ab_c30, ab_f30))
        self.assertEqual(len(cb30), cfo30 + 32799 * 48)

    def test_rereview18_recipient_op321_reinstall_collision_op333_op324(self):
        # P2: Ordinary POTN60 with self (target=5) + recipient (target=1) emits op321 target=1 on self, target=2 on recipient.
        res_r = synthetic(bardic=False)
        h_r = bytearray(0x72); h_r[:8] = b"ITM V1  "; struct.pack_into("<H", h_r, 0x1C, 9)
        struct.pack_into("<I", h_r, 0x64, 0x72); struct.pack_into("<H", h_r, 0x68, 2); struct.pack_into("<I", h_r, 0x6A, 0x72 + 2 * 0x38)
        ab_s = bytearray(0x38); ab_s[0] = 3; ab_s[0x0C] = 5; struct.pack_into("<HH", ab_s, 0x1E, 1, 0)
        ab_t = bytearray(0x38); ab_t[0] = 3; ab_t[0x0C] = 1; struct.pack_into("<HH", ab_t, 0x1E, 1, 1)
        fx_r = SplEffect(opcode=19, target=1, parameter1=2, timing=0, duration=60).to_bytes() + SplEffect(opcode=19, target=2, parameter1=2, timing=0, duration=60).to_bytes()
        res_r["POTN60.ITM"] = bytes(h_r + ab_s + ab_t + fx_r)
        g_r = self.game(res_r)
        self.install(g_r, 330)
        pr = g_r.snapshot()["POTN60.ITM"]
        ao_r, _, fo_r = struct.unpack_from("<IHI", pr, 0x64)
        _, f0 = struct.unpack_from("<HH", pr, ao_r + 0x1E)
        _, f1 = struct.unpack_from("<HH", pr, ao_r + 0x38 + 0x1E)
        self.assertEqual((321, 1), (struct.unpack_from("<H", pr, fo_r + f0 * 48)[0], pr[fo_r + f0 * 48 + 2]))
        self.assertEqual((321, 2), (struct.unpack_from("<H", pr, fo_r + f1 * 48)[0], pr[fo_r + f1 * 48 + 2]))

        # P2: Reinstalling 331 reuses CBRPG000 in place and avoids ITM/EFF collisions; zero-duration op324 remaps to clone.
        res_c = synthetic(bardic=False)
        res_c["M___EEEX.LUA"] = b"-- eeex\n"
        res_c["CBRPG000.ITM"] = item(SplEffect(opcode=19, target=1, parameter1=1, timing=0, duration=60))
        res_c["POTN29.ITM"] = item(fx(146, 1, tm=1, res="GEN"))
        res_c["GEN.SPL"] = spell(
            SplEffect(opcode=324, target=1, timing=0, duration=0, resource="GEN"),
            SplEffect(opcode=19, target=1, parameter1=4, timing=0, duration=60),
        )
        g_c = self.game(res_c)
        self.install(g_c, 331)
        s1 = g_c.snapshot()
        self.assertNotIn("CBRPG000.SPL", s1)
        c1 = [k for k in s1 if k.startswith("CBRPG") and k.endswith(".SPL")]
        self.assertEqual(1, len(c1), c1)
        clone_name = c1[0][:-4]
        self.assertIn(clone_name.encode("ascii"), s1[c1[0]])  # zero-duration op324 remapped
        # Re-apply 331 directly on patched output -> clone identity stays stable (no second clone).
        res_c2 = {k: v for k, v in s1.items()}
        g_c2 = self.game(res_c2)
        self.install(g_c2, 331)
        s2 = g_c2.snapshot()
        c2 = [k for k in s2 if k.startswith("CBRPG") and k.endswith(".SPL")]
        self.assertEqual(c1, c2)

        # P2: CBRPG00.SPL with blank op333 pointing to absent CBRPG00B.SPL never gets allocated CBRPG00B.
        res_b = synthetic(bardic=False)
        res_b["M___EEEX.LUA"] = b"-- eeex\n"
        for i in range(11):  # occupy CBRPG000..CBRPG00A
            res_b[f"CBRPG00{'0123456789A'[i]}.SPL"] = spell(SplEffect(opcode=19, target=1, parameter1=1, timing=0, duration=60))
        res_b["POTN29.ITM"] = item(fx(146, 1, tm=1, res="CBRPG00"))
        res_b["CBRPG00.SPL"] = spell(SplEffect(opcode=333, target=1, timing=1, resource=""))
        g_b = self.game(res_b)
        self.install(g_b, 331)
        s_b = g_b.snapshot()
        self.assertNotIn("CBRPG00B.SPL", s_b)
        self.assertIn("CBRPG00C.SPL", s_b)

        # Round 19 P2 #6: Absent explicit op146 target CBRPG000.SPL is reserved and not reused for ALPHA.
        res_abs = synthetic(bardic=False)
        res_abs["M___EEEX.LUA"] = b"-- eeex\n"
        res_abs["POTN29.ITM"] = item(fx(146, 1, tm=1, res="ALPHA"))
        res_abs["ALPHA.SPL"] = spell(
            fx(146, 1, tm=1, res="CBRPG000"),
            SplEffect(opcode=19, target=1, parameter1=4, timing=0, duration=60),
        )
        g_abs = self.game(res_abs)
        self.install(g_abs, 331)
        s_abs = g_abs.snapshot()
        self.assertNotIn("CBRPG000.SPL", s_abs)
        self.assertIn("CBRPG001.SPL", s_abs)

        # Round 19 P2 #7: Shared foreign CBRPG000.SPL after CBRPGUNQ without M_CBRPGU.CLONES is preserved.
        res_for = synthetic(bardic=False)
        res_for["M___EEEX.LUA"] = b"-- eeex\n"
        foreign_spl = spell(SplEffect(opcode=19, target=1, parameter1=7, timing=0, duration=60))
        res_for["CBRPG000.SPL"] = foreign_spl
        res_for["POTN29.ITM"] = item(fx(402, 1, tm=1, res="CBRPGUNQ"), fx(146, 1, tm=1, res="CBRPG000"))
        g_for = self.game(res_for)
        self.install(g_for, 331)
        s_for = g_for.snapshot()
        self.assertEqual(foreign_spl, s_for["CBRPG000.SPL"])
        self.assertIn("CBRPG001.SPL", s_for)

        # Round 19 P2 #8: Reapply after introducing colliding CBRPG000.ITM reassigns clone & drops CBRPG000 from M_CBRPGU.lua.
        res_re1 = synthetic(bardic=False)
        res_re1["M___EEEX.LUA"] = b"-- eeex\n"
        res_re1["POTN29.ITM"] = item(fx(146, 1, tm=1, res="GEN"))
        res_re1["GEN.SPL"] = spell(SplEffect(opcode=19, target=1, parameter1=4, timing=0, duration=60))
        g_re1 = self.game(res_re1)
        self.install(g_re1, 331)
        s_re1 = g_re1.snapshot()
        self.assertIn("CBRPG000.SPL", s_re1)
        res_re2 = dict(s_re1)
        res_re2["CBRPG000.ITM"] = item(SplEffect(opcode=19, target=1, parameter1=1, timing=0, duration=60))
        g_re2 = self.game(res_re2)
        self.install(g_re2, 331)
        s_re2 = g_re2.snapshot()
        self.assertIn("CBRPG001.SPL", s_re2)
        lua_re2 = s_re2["M_CBRPGU.LUA"].decode("utf-8")
        self.assertIn('"CBRPG001"', lua_re2)
        self.assertNotIn('"CBRPG000"', lua_re2)

        # Round 21 P2 #7: Quoted Lua example containing CBRPGU.CLONES does not authorize overwriting foreign CBRPG000.SPL.
        res_cm = synthetic(bardic=False)
        res_cm["M___EEEX.LUA"] = b"-- eeex\n"
        res_cm["M_CBRPGU.lua"] = b'CBRPGU = { CLONES = { "CBRPG000" } }\nlocal example = \'CBRPGU.CLONES = { "CBRPG000" }\'\nCBRPGU.CLONES = { "CBRPG000" }\nCBRPGU = {}\n-- CBRPGU.CLONES = { "CBRPG000", }\nCBRPGU.CLONES = {}\n'
        foreign_cm = spell(refresh("CBRPG000"), SplEffect(opcode=19, target=1, parameter1=7, timing=0, duration=60))
        res_cm["CBRPG000.SPL"] = foreign_cm
        res_cm["POTN29.ITM"] = item(fx(146, 1, tm=1, res="CBRPG000"))
        g_cm = self.game(res_cm)
        self.install(g_cm, 331)
        s_cm = g_cm.snapshot()
        self.assertEqual(foreign_cm, s_cm["CBRPG000.SPL"])
        self.assertIn("CBRPG001.SPL", s_cm)

        # Round 21 P2 #8: Target-4 grenade -> GREN.SPL -> absent CBRPG000.SPL transitively reserves CBRPG000.
        res_gr = synthetic(bardic=False)
        res_gr["M___EEEX.LUA"] = b"-- eeex\n"
        h_gr = bytearray(0x72); h_gr[:8] = b"ITM V1  "; struct.pack_into("<H", h_gr, 0x1C, 9)
        struct.pack_into("<I", h_gr, 0x64, 0x72); struct.pack_into("<H", h_gr, 0x68, 2); struct.pack_into("<I", h_gr, 0x6A, 0x72 + 2 * 0x38)
        ab_dr = bytearray(0x38); ab_dr[0] = 3; ab_dr[0x0C] = 5; struct.pack_into("<HH", ab_dr, 0x1E, 1, 0)
        ab_gn = bytearray(0x38); ab_gn[0] = 2; ab_gn[0x0C] = 4; struct.pack_into("<HH", ab_gn, 0x1E, 1, 1)
        fx_gr = fx(146, 1, tm=1, res="ALPHA").to_bytes() + fx(146, 2, tm=1, res="GREN").to_bytes()
        res_gr["POTN29.ITM"] = bytes(h_gr + ab_dr + ab_gn + fx_gr)
        res_gr["GREN.SPL"] = spell(fx(146, 2, tm=1, res="CBRPG000"))
        res_gr["ALPHA.SPL"] = spell(SplEffect(opcode=19, target=1, parameter1=4, timing=0, duration=60))
        g_gr = self.game(res_gr)
        self.install(g_gr, 331)
        s_gr = g_gr.snapshot()
        self.assertNotIn("CBRPG000.SPL", s_gr)
        self.assertIn("CBRPG001.SPL", s_gr)

        # Round 22 P2 #10: do local CBRPGU = {}; CBRPGU.CLONES = {"CBRPG000"} end does NOT grant ownership of foreign CBRPG000.SPL.
        res_loc = synthetic(bardic=False)
        res_loc["M___EEEX.LUA"] = b"-- eeex\n"
        res_loc["M_CBRPGU.lua"] = b'CBRPGU = {}\ndo\n  local CBRPGU = {}\n  CBRPGU.CLONES = {"CBRPG000"}\nend\n'
        foreign_loc = spell(refresh("CBRPG000"), SplEffect(opcode=19, target=1, parameter1=7, timing=0, duration=60))
        res_loc["CBRPG000.SPL"] = foreign_loc
        res_loc["POTN29.ITM"] = item(fx(146, 1, tm=1, res="CBRPG000"))
        g_loc = self.game(res_loc)
        self.install(g_loc, 331)
        s_loc = g_loc.snapshot()
        self.assertEqual(foreign_loc, s_loc["CBRPG000.SPL"])
        self.assertIn("CBRPG001.SPL", s_loc)

        # Round 22 P2 #11: existing registered clone referenced by both a drink and a preserved grenade is NOT overwritten.
        res_sh = synthetic(bardic=False)
        res_sh["M___EEEX.LUA"] = b"-- eeex\n"
        res_sh["M_CBRPGU.lua"] = b'CBRPGU = {}\nCBRPGU.CLONES = {"CBRPG000"}\n'
        shared_cl = spell(refresh("CBRPG000"), SplEffect(opcode=19, target=1, parameter1=9, timing=0, duration=60))
        res_sh["CBRPG000.SPL"] = shared_cl
        h_sh = bytearray(0x72); h_sh[:8] = b"ITM V1  "; struct.pack_into("<H", h_sh, 0x1C, 9)
        struct.pack_into("<I", h_sh, 0x64, 0x72); struct.pack_into("<H", h_sh, 0x68, 2); struct.pack_into("<I", h_sh, 0x6A, 0x72 + 2 * 0x38)
        ab_sh_dr = bytearray(0x38); ab_sh_dr[0] = 3; ab_sh_dr[0x0C] = 5; struct.pack_into("<HH", ab_sh_dr, 0x1E, 1, 0)
        ab_sh_gn = bytearray(0x38); ab_sh_gn[0] = 2; ab_sh_gn[0x0C] = 4; struct.pack_into("<HH", ab_sh_gn, 0x1E, 1, 1)
        res_sh["POTN29.ITM"] = bytes(h_sh + ab_sh_dr + ab_sh_gn + fx(146, 1, tm=1, res="CBRPG000").to_bytes() + fx(146, 2, tm=1, res="CBRPG000").to_bytes())
        g_sh = self.game(res_sh)
        self.install(g_sh, 331)
        s_sh = g_sh.snapshot()
        self.assertEqual(shared_cl, s_sh["CBRPG000.SPL"])
        self.assertIn("CBRPG001.SPL", s_sh)

        # Round 23 P2 #5 + Round 24 P2 #7: unrelated scroll (with heroism=0) and equipped op232 on non-potion protect shared CBRPG000.SPL.
        res_sc = synthetic(bardic=False)
        res_sc["M___EEEX.LUA"] = b"-- eeex\n"
        res_sc["M_CBRPGU.lua"] = b'CBRPGU = {}\nCBRPGU.CLONES = {"CBRPG000"}\n'
        sc_shared = spell(refresh("CBRPG000"), SplEffect(opcode=19, target=1, parameter1=5, timing=0, duration=60))
        res_sc["CBRPG000.SPL"] = sc_shared
        res_sc["POTN29.ITM"] = item(fx(146, 1, tm=1, res="CBRPG000"))
        # Scroll category 11 with op146 -> CBRPG000.SPL
        h_scr = bytearray(0x72); h_scr[:8] = b"ITM V1  "; struct.pack_into("<H", h_scr, 0x1C, 11)
        struct.pack_into("<I", h_scr, 0x64, 0x72); struct.pack_into("<H", h_scr, 0x68, 1); struct.pack_into("<I", h_scr, 0x6A, 0x72 + 0x38)
        ab_scr = bytearray(0x38); ab_scr[0] = 3; ab_scr[0x0C] = 1; struct.pack_into("<HH", ab_scr, 0x1E, 1, 0)
        res_sc["SCRL99.ITM"] = bytes(h_scr + ab_scr + fx(146, 1, tm=1, res="CBRPG000").to_bytes())
        g_sc = self.game(res_sc)
        self.install(g_sc, 331)
        s_sc = g_sc.snapshot()
        self.assertEqual(sc_shared, s_sc["CBRPG000.SPL"])
        self.assertIn("CBRPG001.SPL", s_sc)

        # Actual equipped-effect op232 on non-potion ring protects registered CBRPG000.SPL.
        res_eq = synthetic(bardic=False)
        res_eq["M___EEEX.LUA"] = b"-- eeex\n"
        res_eq["M_CBRPGU.lua"] = b'CBRPGU = {}\nCBRPGU.CLONES = {"CBRPG000"}\n'
        res_eq["CBRPG000.SPL"] = sc_shared
        res_eq["POTN29.ITM"] = item(fx(146, 1, tm=1, res="CBRPG000"))
        h_eq = bytearray(0x72); h_eq[:8] = b"ITM V1  "; struct.pack_into("<H", h_eq, 0x1C, 10)
        struct.pack_into("<I", h_eq, 0x64, 0x72); struct.pack_into("<H", h_eq, 0x68, 0); struct.pack_into("<I", h_eq, 0x6A, 0x72)
        struct.pack_into("<HH", h_eq, 0x6E, 0, 1)
        res_eq["RING99.ITM"] = bytes(h_eq + fx(232, 1, tm=2, res="CBRPG000").to_bytes())
        g_eq = self.game(res_eq)
        self.install(g_eq, 331)
        s_eq = g_eq.snapshot()
        self.assertEqual(sc_shared, s_eq["CBRPG000.SPL"])
        self.assertIn("CBRPG001.SPL", s_eq)

        # Round 24 P2 #6: indexed revocation CBRPGU.CLONES[1] = nil revokes ownership so foreign CBRPG000.SPL stays untouched.
        res_rv = synthetic(bardic=False)
        res_rv["M___EEEX.LUA"] = b"-- eeex\n"
        res_rv["M_CBRPGU.lua"] = b'CBRPGU = {}\nCBRPGU.CLONES = {"CBRPG000"}\nCBRPGU.CLONES[1] = nil\n'
        res_rv["CBRPG000.SPL"] = sc_shared
        res_rv["POTN29.ITM"] = item(fx(146, 1, tm=1, res="CBRPG000"))
        g_rv = self.game(res_rv)
        self.install(g_rv, 331)
        s_rv = g_rv.snapshot()
        self.assertEqual(sc_shared, s_rv["CBRPG000.SPL"])
        self.assertIn("CBRPG001.SPL", s_rv)

        # Round 24 P2 #8: grenade-only POTN29 (target=4 only) stays untouched with HOOK_ACTIVE=false.
        res_gr = synthetic(bardic=False)
        res_gr["M___EEEX.LUA"] = b"-- eeex\n"
        h_gr = bytearray(0x72); h_gr[:8] = b"ITM V1  "; struct.pack_into("<H", h_gr, 0x1C, 9)
        struct.pack_into("<I", h_gr, 0x64, 0x72); struct.pack_into("<H", h_gr, 0x68, 1); struct.pack_into("<I", h_gr, 0x6A, 0x72 + 0x38)
        ab_gr = bytearray(0x38); ab_gr[0] = 2; ab_gr[0x0C] = 4; struct.pack_into("<HH", ab_gr, 0x1E, 1, 0)
        gr_bytes = bytes(h_gr + ab_gr + fx(19, 2, tm=0, du=60).to_bytes())
        res_gr["POTN29.ITM"] = gr_bytes
        g_gr = self.game(res_gr)
        self.install(g_gr, 331)
        s_gr = g_gr.snapshot()
        self.assertEqual(gr_bytes, s_gr["POTN29.ITM"])
        self.assertIn("CBRPGU.HOOK_ACTIVE = (0 == 1)", s_gr["M_CBRPGU.LUA"].decode("utf-8"))

        # Round 24 P2 #9: permanent timing=9, duration=0 op206 ward on linked Genius helper is stripped.
        res_pw = synthetic(bardic=False)
        res_pw["M___EEEX.LUA"] = b"-- eeex\n"
        res_pw["GENHLP.SPL"] = spell(
            SplEffect(opcode=206, target=1, timing=9, duration=0, resource="GENHLP"),
            SplEffect(opcode=19, target=1, parameter1=4, timing=0, duration=60),
        )
        potn_wt3 = bytearray(item(fx(146, 1, tm=1, res="GENHLP")))
        struct.pack_into("<I", potn_wt3, 0x4C, 3)  # weight = 3
        res_pw["POTN29.ITM"] = bytes(potn_wt3)
        g_pw = self.game(res_pw)
        self.install(g_pw, 331)
        s_pw = g_pw.snapshot()
        self.assertIn("CBRPG000.SPL", s_pw)
        cl_pw = s_pw["CBRPG000.SPL"]
        pw_ab = struct.unpack_from("<I", cl_pw, 0x64)[0]
        pw_fx = struct.unpack_from("<I", cl_pw, 0x6A)[0]
        pw_cnt = struct.unpack_from("<H", cl_pw, pw_ab + 0x1E)[0]
        pw_ops = [struct.unpack_from("<H", cl_pw, pw_fx + i * 0x30)[0] for i in range(pw_cnt)]
        self.assertNotIn(206, pw_ops)
        self.assertIn(19, pw_ops)
        # Round 24 P3 #2: edited weight-3 Genius potion reflects actual weight in description.
        wt3_ref = struct.unpack_from("<I", s_pw["POTN29.ITM"], 0x54)[0]
        self.assertIn("Weight: 3", strings(g_pw.tlk)[wt3_ref])

        # Round 23 P2 #6: uncalled function & bracket-form reassignment do not claim foreign CBRPG000.SPL.
        res_fn = synthetic(bardic=False)
        res_fn["M___EEEX.LUA"] = b"-- eeex\n"
        res_fn["M_CBRPGU.lua"] = b'CBRPGU = {}\nCBRPGU.CLONES = {"CBRPG000"}\nCBRPGU["CLONES"] = {}\nfunction unused() CBRPGU.CLONES = {"CBRPG000"} end\n'
        fn_shared = spell(refresh("CBRPG000"), SplEffect(opcode=19, target=1, parameter1=6, timing=0, duration=60))
        res_fn["CBRPG000.SPL"] = fn_shared
        res_fn["POTN29.ITM"] = item(fx(146, 1, tm=1, res="CBRPG000"))
        g_fn = self.game(res_fn)
        self.install(g_fn, 331)
        s_fn = g_fn.snapshot()
        self.assertEqual(fn_shared, s_fn["CBRPG000.SPL"])
        self.assertIn("CBRPG001.SPL", s_fn)

        # Round 23 P2 #10 & P3 #2: toggle-aware Genius description under EEex, and HOOK_ACTIVE=false on overflow.
        p_desc_ref = struct.unpack_from("<I", s_fn["POTN29.ITM"], 0x54)[0]
        p_desc_txt = strings(g_fn.tlk)[p_desc_ref]
        self.assertIn("StrictPotions", p_desc_txt)

        res_ovf = synthetic(bardic=False)
        res_ovf["M___EEEX.LUA"] = b"-- eeex\n"
        h_ov = bytearray(0x72); h_ov[:8] = b"ITM V1  "; struct.pack_into("<H", h_ov, 0x1C, 9)
        struct.pack_into("<I", h_ov, 0x64, 0x72); struct.pack_into("<H", h_ov, 0x68, 1); struct.pack_into("<I", h_ov, 0x6A, 0x72 + 0x38)
        struct.pack_into("<HH", h_ov, 0x6E, 0, 65535)
        ab_ov = bytearray(0x38); ab_ov[0] = 3; ab_ov[0x0C] = 5; struct.pack_into("<HH", ab_ov, 0x1E, 1, 65534)
        fx_ov = fx(19, 1, tm=0, du=60).to_bytes() * 65535
        res_ovf["POTN29.ITM"] = bytes(h_ov + ab_ov + fx_ov)
        g_ov = self.game(res_ovf)
        self.install(g_ov, 331)
        pgu_lua = g_ov.snapshot()["M_CBRPGU.LUA"].decode("utf-8")
        self.assertIn("CBRPGU.HOOK_ACTIVE = (0 == 1)", pgu_lua)


if __name__ == "__main__":
    unittest.main()
