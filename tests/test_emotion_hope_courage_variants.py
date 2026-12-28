"""Compatibility variants for component 301 (Emotion, Courage / Emotion, Hope).

Audit 2026-10-08 item 2: component 301 must validate only what its rebuild
and installer depend on, rebuild every ability header, and describe each
spell from its actual header.  These tests exercise valid alternate layouts
(casting time, range, school, several level headers, reordered records) on
both layers: the hermetic transformer harness and the public installer on a
synthetic BG2:EE game.  They also pin the canonical description text and the
authored results for edited input and unreadable-file boundaries.
"""

from __future__ import annotations

import re
import shutil
import struct
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path

from tests import test_emotion_hope_courage_installer as installer_tests
from tests.ie_formats import SPL_ABILITY_SIZE, SplEffect, SplFile, TwoDA, read_spl
from tests.test_emotion_hope_courage import (
    COURAGE,
    COURAGE_CHROME,
    COURAGE_FOREIGN_MARKER,
    COURAGE_MECHANICS,
    COURAGE_STATE,
    EXTRA_FOREIGN_MARKER,
    FEAR,
    HOPE,
    HOPE_CHROME,
    HOPE_FOREIGN_MARKER,
    HOPE_MECHANICS,
    HOPE_STATE,
    HOPELESSNESS,
    HORROR,
    INNATE_HORROR,
    PRODUCTION_TPA,
    ROOT,
    SECOND_HEADER_PROJECTILE_DELTA,
    SECOND_HEADER_REQUIRED_LEVEL,
    SYMBOL,
    FixtureOptions,
    HarnessResult,
    _assert_exact_partition_coverage,
    _cleanse,
    _marker,
    _masked,
    _raw_partition_coverage,
    _raw_tree,
    _transition,
    apply_beneficial_variant,
    build_fixture,
    materialized,
    overlap_casting_and_first_ability,
    share_last_header_slice,
)
from tests.test_emotion_hope_courage_installer import (
    COURAGE_RESREF,
    COURAGE_SYMBOL,
    FEAR_RESREF,
    HOPE_RESREF,
    HOPE_SYMBOL,
    HORROR_RESREF,
    SYMBOL_HOPELESS_RESREF,
    GameOptions,
    _raw_tree as _override_tree,
    _tlk_string,
    _tlk_strings,
    spell_resref,
)


TRA = ROOT / "chriz-bg-rebalance" / "languages" / "english" / "setup.tra"

# The exact description text component 301 installed before descriptions
# were generated from the spell header.  Canonical spells must keep it byte
# for byte so existing installations reuse the same TLK strings.
CANONICAL_COURAGE_DESCRIPTION = (
    "Emotion, Courage\n(Enchantment/Charm)\n\nLevel: 4\nRange: 50 ft.\n"
    "Duration: 300 seconds (50 rounds)\nCasting Time: 4\n"
    "Area of Effect: 7-foot radius\nSaving Throw: None\n\n"
    "This spell fills allies in the area with steadfast courage. For the duration, "
    "affected creatures gain +1 to THAC0, +3 to damage, and +5 Hit Points. It also "
    "ends fear and morale failure, including effects caused by Emotion, Fear, Horror, "
    "and Innate Horror.\n\n"
    "A creature can be affected by only one of Emotion, Courage and Emotion, Hope at "
    "a time. Applying either spell removes the other."
)
CANONICAL_HOPE_DESCRIPTION = (
    "Emotion, Hope\n(Enchantment/Charm)\n\nLevel: 4\nRange: 50 ft.\n"
    "Duration: 300 seconds (50 rounds)\nCasting Time: 4\n"
    "Area of Effect: 7-foot radius\nSaving Throw: None\n\n"
    "This spell inspires allies in the area with supernatural hope. For the duration, "
    "affected creatures gain +2 morale, +2 to THAC0, +2 to damage, and +2 to all "
    "saving throws. It also ends effects caused by Emotion, Hopelessness and Symbol, "
    "Hopelessness.\n\n"
    "A creature can be affected by only one of Emotion, Courage and Emotion, Hope at "
    "a time. Applying either spell removes the other."
)

# BG2:EE's English school spellings for SPL header 0x25 values 1-8.
SCHOOL_NAMES = {
    1: "Abjuration",
    2: "Conjuration/Summoning",
    3: "Divination",
    4: "Enchantment/Charm",
    5: "Illusion/Phantasm",
    6: "Evocation",
    7: "Necromancy",
    8: "Alteration",
}
PRESENTATION_OPCODES = {61, 141, 142, 174, 215}

ERR_BENEFICIAL_TARGET = "CBR_EM_ERR_BENEFICIAL_TARGET"
ERR_BENEFICIAL_NO_ABILITY = "CBR_EM_ERR_BENEFICIAL_NO_ABILITY"
ERR_BENEFICIAL_PARTITION = "CBR_EM_ERR_BENEFICIAL_PARTITION"

# Non-text header bytes and non-partition ability bytes are preserved.
HEADER_TEXT_FIELDS = ((0x08, 0x10), (0x50, 0x54))
ABILITY_PARTITION_FIELDS = ((0x1E, 0x22),)


def expected_description(
    canonical: str,
    *,
    school: int = 4,
    level: int = 4,
    range_: int = 50,
    casting_time: int = 4,
) -> str:
    """Independent oracle for the generated description text."""
    text = canonical
    replacements = (
        ("(Enchantment/Charm)\n", f"({SCHOOL_NAMES[school]})\n" if school in SCHOOL_NAMES else ""),
        ("\nLevel: 4\n", f"\nLevel: {level}\n"),
        ("\nRange: 50 ft.\n", f"\nRange: {range_} ft.\n"),
        ("\nCasting Time: 4\n", f"\nCasting Time: {casting_time}\n"),
    )
    for old, new in replacements:
        if text.count(old) != 1:
            raise AssertionError((old, text))
        text = text.replace(old, new)
    return text


def expected_slice(
    donor: tuple[SplEffect, ...],
    *,
    courage: bool,
    own: str,
    other: str,
    cleanses: tuple[str, ...],
    state: int | None,
) -> tuple[SplEffect, ...]:
    """Independent oracle for one rebuilt recipient header (provider spell)."""
    effects = [_transition(own), _transition(other)]
    effects.extend(_cleanse(resource) for resource in cleanses)
    effects.extend(effect for effect in donor if effect.opcode in PRESENTATION_OPCODES)
    effects.extend(COURAGE_MECHANICS if courage else HOPE_MECHANICS)
    if state is not None:
        effects.append(_marker(state))
    effects.extend(
        effect
        for effect in donor
        if effect.opcode == 328 and (state is None or effect.parameter2 != state)
    )
    return tuple(effects)


def _canonical(effects: tuple[SplEffect, ...]) -> tuple[tuple[object, ...], ...]:
    return tuple(effect.canonical() for effect in effects)


def _owned_semantics(effects: tuple[SplEffect, ...]) -> tuple[tuple[object, ...], ...]:
    """Owned records of a rebuilt header: everything except presentation and
    foreign (non-owned) markers."""
    return tuple(
        effect.canonical()
        for effect in effects
        if effect.opcode not in PRESENTATION_OPCODES
        and not (effect.opcode == 328 and effect.parameter2 not in {
            COURAGE_STATE, HOPE_STATE, 211, 213,
        })
    )


class EmotionVariantTransformerTests(unittest.TestCase):
    """Hermetic file-backed transformation with valid alternate layouts."""

    def run_harness(
        self,
        *,
        courage_variant: tuple[str, ...] = (),
        hope_variant: tuple[str, ...] = (),
    ) -> tuple[HarnessResult, Path]:
        holder = tempfile.TemporaryDirectory(prefix="cbr-emotion-variant-")
        self.addCleanup(holder.cleanup)
        fixture = Path(holder.name) / "fixture"
        build_fixture(fixture)
        for resref, variant in ((COURAGE, courage_variant), (HOPE, hope_variant)):
            if variant:
                path = fixture / f"{resref}.SPL"
                path.write_bytes(apply_beneficial_variant(path.read_bytes(), variant))
        result = HarnessResult(fixture)
        self.addCleanup(result.cleanup)
        self.assertTrue(PRODUCTION_TPA.is_file())
        return result, fixture

    def assert_rebuilt_per_header(self, result: HarnessResult, fixture: Path) -> None:
        for resref, courage, own, other, cleanses, state in (
            (COURAGE, True, COURAGE, HOPE, (FEAR, HORROR, INNATE_HORROR), COURAGE_STATE),
            (HOPE, False, HOPE, COURAGE, (HOPELESSNESS, SYMBOL), HOPE_STATE),
        ):
            before_raw = (fixture / f"{resref}.SPL").read_bytes()
            after_raw = (result.output / f"{resref}.SPL").read_bytes()
            _assert_exact_partition_coverage(self, after_raw, SPL_ABILITY_SIZE)
            before = SplFile.from_bytes(before_raw)
            after = SplFile.from_bytes(after_raw)
            self.assertEqual(
                _masked(before.header_raw, *HEADER_TEXT_FIELDS),
                _masked(after.header_raw, *HEADER_TEXT_FIELDS),
                f"{resref} non-text header bytes",
            )
            self.assertEqual(
                [effect.to_bytes() for effect in before.casting_effects],
                [effect.to_bytes() for effect in after.casting_effects],
                f"{resref} casting-feature prefix",
            )
            self.assertEqual(len(before.abilities), len(after.abilities))
            for index, (old, new) in enumerate(zip(before.abilities, after.abilities, strict=True)):
                self.assertEqual(
                    _masked(old.raw, *ABILITY_PARTITION_FIELDS),
                    _masked(new.raw, *ABILITY_PARTITION_FIELDS),
                    f"{resref} header {index} non-effect fields",
                )
                expected = expected_slice(
                    old.effects,
                    courage=courage,
                    own=own,
                    other=other,
                    cleanses=cleanses,
                    state=state,
                )
                self.assertEqual(
                    _canonical(expected), _canonical(new.effects), f"{resref} header {index}"
                )
                # Retained presentation and foreign markers are byte-exact.
                self.assertEqual(
                    [effect.to_bytes() for effect in old.effects if effect.opcode in PRESENTATION_OPCODES],
                    [effect.to_bytes() for effect in new.effects if effect.opcode in PRESENTATION_OPCODES],
                    f"{resref} header {index} presentation bytes",
                )

    def test_single_field_variants_keep_their_field_and_the_canonical_mechanics(self) -> None:
        canonical, _fixture = self.run_harness()
        self.assertTrue(canonical.succeeded, canonical.transcript)
        canonical_tree = _raw_tree(canonical.output)
        for variant in ("casting_time_3", "range_60", "school_8"):
            with self.subTest(variant=variant):
                result, fixture = self.run_harness(
                    courage_variant=(variant,), hope_variant=(variant,)
                )
                self.assertTrue(result.succeeded, result.transcript)
                self.assertNotIn("CBR_EM_ERR", result.transcript)
                self.assert_rebuilt_per_header(result, fixture)
                tree = _raw_tree(result.output)
                self.assertEqual(set(canonical_tree), set(tree))
                for name, payload in tree.items():
                    if name in {f"{COURAGE}.SPL", f"{HOPE}.SPL"}:
                        # Identical owned rebuild; only the varied field differs.
                        self.assertEqual(
                            apply_beneficial_variant(canonical_tree[name], (variant,)),
                            payload,
                            f"{name} differs from the canonical rebuild beyond {variant}",
                        )
                        self.assertNotEqual(canonical_tree[name], payload)
                    else:
                        self.assertEqual(canonical_tree[name], payload, name)
                spell = read_spl(result.output / f"{HOPE}.SPL")
                ability_raw = spell.abilities[0].raw
                field = {
                    "casting_time_3": (struct.unpack_from("<H", ability_raw, 0x12)[0], 3),
                    "range_60": (struct.unpack_from("<H", ability_raw, 0x0E)[0], 60),
                    "school_8": (spell.header_raw[0x25], 8),
                }[variant]
                self.assertEqual(field[1], field[0])

    def test_every_level_header_is_rebuilt_with_its_own_presentation(self) -> None:
        result, fixture = self.run_harness(
            courage_variant=("two_headers",), hope_variant=("two_headers",)
        )
        self.assertTrue(result.succeeded, result.transcript)
        self.assert_rebuilt_per_header(result, fixture)
        for resref, foreign in ((COURAGE, COURAGE_FOREIGN_MARKER), (HOPE, HOPE_FOREIGN_MARKER)):
            spell = read_spl(result.output / f"{resref}.SPL")
            self.assertEqual(2, len(spell.abilities))
            first, second = spell.abilities
            self.assertEqual(_owned_semantics(first.effects), _owned_semantics(second.effects))
            self.assertEqual(SECOND_HEADER_REQUIRED_LEVEL, second.required_level)
            self.assertEqual(first.projectile + SECOND_HEADER_PROJECTILE_DELTA, second.projectile)
            self.assertEqual(0x5A, second.raw[0x01])
            self.assertEqual(3, struct.unpack_from("<H", second.raw, 0x22)[0])
            # The second header keeps its own presentation, not a copy of the first.
            self.assertNotEqual(
                [e.to_bytes() for e in first.effects if e.opcode in PRESENTATION_OPCODES],
                [e.to_bytes() for e in second.effects if e.opcode in PRESENTATION_OPCODES],
            )
            self.assertEqual(
                [foreign.parameter2],
                [e.parameter2 for e in first.effects if e.opcode == 328 and e.duration != 300],
            )
            self.assertEqual(
                [foreign.parameter2 + 100],
                [e.parameter2 for e in second.effects if e.opcode == 328 and e.duration != 300],
            )

    def test_reordered_presentation_and_foreign_markers_keep_donor_order(self) -> None:
        result, fixture = self.run_harness(
            courage_variant=("reordered",), hope_variant=("reordered",)
        )
        self.assertTrue(result.succeeded, result.transcript)
        self.assert_rebuilt_per_header(result, fixture)
        for resref, chrome, foreign in (
            (COURAGE, COURAGE_CHROME, COURAGE_FOREIGN_MARKER),
            (HOPE, HOPE_CHROME, HOPE_FOREIGN_MARKER),
        ):
            effects = read_spl(result.output / f"{resref}.SPL").abilities[0].effects
            self.assertEqual(
                _canonical(tuple(reversed(chrome))),
                _canonical(tuple(e for e in effects if e.opcode in PRESENTATION_OPCODES)),
            )
            self.assertEqual(
                [EXTRA_FOREIGN_MARKER.canonical(), foreign.canonical()],
                [
                    e.canonical()
                    for e in effects
                    if e.opcode == 328 and e.parameter2 not in {COURAGE_STATE, HOPE_STATE}
                ],
            )

    def test_combined_variants_repeat_application_is_byte_exact(self) -> None:
        combined = ("two_headers", "reordered", "casting_time_3", "range_60", "school_8")
        first, fixture = self.run_harness(courage_variant=combined, hope_variant=combined)
        self.assertTrue(first.succeeded, first.transcript)
        self.assert_rebuilt_per_header(first, fixture)
        second = HarnessResult(first.output)
        self.addCleanup(second.cleanup)
        self.assertTrue(second.succeeded, second.transcript)
        self.assertEqual(_raw_tree(first.output), _raw_tree(second.output))

    def assert_rejected(self, result: HarnessResult, token: str, *details: str) -> None:
        self.assertFalse(result.succeeded, "unsupported beneficial layout was accepted")
        self.assertIn("NOT INSTALLED DUE TO ERRORS", result.transcript)
        self.assertIn(token, result.transcript)
        self.assertNotIn(ERR_BENEFICIAL_PARTITION, result.transcript)
        for detail in details:
            self.assertIn(detail, result.transcript)
        self.assertFalse((result.output / "CBR_TEST.OK").exists())
        self.assertEqual({}, _raw_tree(result.output), "failed preflight did not roll back")

    def test_changed_target_type_is_overwritten(self):
        for cv, hv, resref in ((("target_1",), (), COURAGE), ((), ("second_target_1",), HOPE)):
            result, _ = self.run_harness(courage_variant=cv, hope_variant=hv)
            self.assertTrue(result.succeeded, result.transcript)
            self.assertTrue(all(a.target == 4 for a in read_spl(result.output / f"{resref}.SPL").abilities))

    def test_beneficial_spell_without_ability_header_gets_the_package(self):
        result, _ = self.run_harness(hope_variant=("no_abilities",))
        self.assertTrue(result.succeeded, result.transcript)
        spell = read_spl(result.output / f"{HOPE}.SPL")
        self.assertEqual(1, len(spell.abilities))
        self.assertEqual(4, spell.abilities[0].target)
        self.assertTrue(any(f.opcode == 325 and f.parameter1 == 2 for f in spell.abilities[0].effects))

    def test_empty_effect_table_with_zero_offset_rebuilds(self):
        # Round 24 P2 #4: 1 ability with 0 effects, 0 casting effects, and effect_offset == 0.
        def _empty_zero(data: bytes) -> bytes:
            hdr = bytearray(data[:0x72])
            ab = bytearray(0x28)
            ab[0] = 2; ab[2] = 2; ab[0x0C] = 4
            struct.pack_into("<IHIHH", hdr, 0x64, 0x72, 1, 0, 0, 0)
            return bytes(hdr + ab)

        holder = tempfile.TemporaryDirectory(prefix="cbr-emotion-zero-")
        self.addCleanup(holder.cleanup)
        fixture = Path(holder.name) / "fixture"
        build_fixture(fixture, FixtureOptions())
        (fixture / f"{COURAGE}.SPL").write_bytes(_empty_zero((fixture / f"{COURAGE}.SPL").read_bytes()))
        res = HarnessResult(fixture)
        self.addCleanup(res.cleanup)
        self.assertTrue(res.succeeded, res.transcript)
        sp = read_spl(res.output / f"{COURAGE}.SPL")
        self.assertEqual(1, len(sp.abilities))
        self.assertTrue(any(f.opcode == 54 and f.parameter1 == 1 for f in sp.abilities[0].effects))

    def test_eeex_casting_prefix_retires_opposite_emotion_remover(self):
        # Round 24 P2 #5: casting-prefix op321 targeting Hope is stripped on Courage while unrelated casting effect stays.
        holder = tempfile.TemporaryDirectory(prefix="cbr-emotion-cast321-")
        self.addCleanup(holder.cleanup)
        fixture = Path(holder.name) / "fixture"
        build_fixture(fixture, FixtureOptions())
        (fixture / "M___EEEX.LUA").write_bytes(b"-- eeex\n")
        raw_c = bytearray((fixture / f"{COURAGE}.SPL").read_bytes())
        ab_off, ab_cnt, fx_off, _cf, cc = struct.unpack_from("<IH IHH", raw_c, 0x64)
        bad_cast = bytearray(48)
        struct.pack_into("<HBB", bad_cast, 0, 321, 1, 0)
        bad_cast[0x0C] = 1
        bad_cast[0x14 : 0x14 + len(HOPE)] = HOPE.encode("ascii")
        raw_c[fx_off:fx_off] = bad_cast
        struct.pack_into("<H", raw_c, 0x70, cc + 1)
        for ai in range(ab_cnt):
            f0 = struct.unpack_from("<H", raw_c, ab_off + ai * 0x28 + 0x20)[0]
            struct.pack_into("<H", raw_c, ab_off + ai * 0x28 + 0x20, f0 + 1)
        (fixture / f"{COURAGE}.SPL").write_bytes(bytes(raw_c))
        res = HarnessResult(fixture)
        self.addCleanup(res.cleanup)
        self.assertTrue(res.succeeded, res.transcript)
        sp = read_spl(res.output / f"{COURAGE}.SPL")
        cast_ops = [(f.opcode, f.resource) for f in sp.casting_effects]
        self.assertNotIn((321, HOPE), cast_ops)
        self.assertIn((146, "CRGCAST"), cast_ops)


class EmotionSliceLayoutTests(unittest.TestCase):
    """Valid SPL storage layouts whose ability slices share effect records.

    The engine reads every ability header's (first, count) independently, so
    two headers may reference the same records, a header may start inside
    another header's slice, and a header may reuse casting-feature records.
    Component 301 must rebuild each header from its own view of the table,
    exactly as it rebuilds the same spell stored with disjoint copies.
    """

    def run_layout(
        self,
        transforms: dict[str, Callable[[bytes], bytes]],
        *,
        options: FixtureOptions = FixtureOptions(),
    ) -> tuple[HarnessResult, Path]:
        holder = tempfile.TemporaryDirectory(prefix="cbr-emotion-layout-")
        self.addCleanup(holder.cleanup)
        fixture = Path(holder.name) / "fixture"
        build_fixture(fixture, options)
        for name, transform in transforms.items():
            path = fixture / name
            path.write_bytes(transform(path.read_bytes()))
        self.assertTrue(PRODUCTION_TPA.is_file())
        return self.run_fixture(fixture), fixture

    def run_fixture(self, fixture: Path) -> HarnessResult:
        result = HarnessResult(fixture)
        self.addCleanup(result.cleanup)
        return result

    def materialized_copy(self, fixture: Path) -> Path:
        holder = tempfile.TemporaryDirectory(prefix="cbr-emotion-materialized-")
        self.addCleanup(holder.cleanup)
        copy = Path(holder.name) / "fixture"
        shutil.copytree(fixture, copy)
        for path in copy.glob("*.SPL"):
            path.write_bytes(materialized(path.read_bytes()))
        return copy

    def assert_shares_records_without_orphans(self, data: bytes) -> None:
        count, coverage = _raw_partition_coverage(data, SPL_ABILITY_SIZE)
        self.assertEqual(list(range(count)), sorted(set(coverage)), "fixture orphans a record")
        self.assertNotEqual(len(coverage), len(set(coverage)), "fixture shares no record")

    def assert_layout_rebuilds_like_materialized(
        self, transforms: dict[str, Callable[[bytes], bytes]]
    ) -> tuple[HarnessResult, Path]:
        result, fixture = self.run_layout(transforms)
        for name in transforms:
            self.assert_shares_records_without_orphans((fixture / name).read_bytes())
        self.assertTrue(result.succeeded, result.transcript)
        self.assertNotIn("CBR_EM_ERR", result.transcript)
        # Same per-header views stored disjointly: byte-identical output.
        disjoint = self.run_fixture(self.materialized_copy(fixture))
        self.assertTrue(disjoint.succeeded, disjoint.transcript)
        self.assertEqual(_raw_tree(disjoint.output), _raw_tree(result.output))
        # A repeat application of the rebuilt (now disjoint) tree is byte-exact.
        repeat = self.run_fixture(result.output)
        self.assertTrue(repeat.succeeded, repeat.transcript)
        self.assertEqual(_raw_tree(result.output), _raw_tree(repeat.output))
        return result, fixture

    def assert_untargeted_files_match_stock(
        self, result: HarnessResult, targeted: set[str]
    ) -> None:
        stock, _fixture = self.run_layout({})
        self.assertTrue(stock.succeeded, stock.transcript)
        stock_tree = _raw_tree(stock.output)
        tree = _raw_tree(result.output)
        self.assertEqual(set(stock_tree), set(tree))
        for name, payload in tree.items():
            if name not in targeted:
                self.assertEqual(stock_tree[name], payload, name)

    def test_p2_18_empty_casting_first_ffff_and_257_shared_abilities_stay_in_u16(self) -> None:
        def _mut_hope(data: bytes) -> bytes:
            buf = bytearray(data)
            ao = struct.unpack_from("<I", buf, 0x64)[0]
            ab_cnt = 257
            fx_cnt = 255
            hdr = bytearray(buf[:0x72])
            struct.pack_into("<IHIHH", hdr, 0x64, 0x72, ab_cnt, 0x72 + ab_cnt * SPL_ABILITY_SIZE, 0xFFFF, 0)
            ab0 = bytearray(buf[ao : ao + SPL_ABILITY_SIZE])
            struct.pack_into("<HH", ab0, 0x1E, fx_cnt, 0)
            abs_all = bytes(ab0) * ab_cnt
            one_fx = bytearray(48)
            struct.pack_into("<H", one_fx, 0, 174)
            fxs = bytes(one_fx) * fx_cnt
            return bytes(hdr) + abs_all + fxs
        result, _fixture = self.run_layout({f"{HOPE}.SPL": _mut_hope})
        self.assertTrue(result.succeeded, result.transcript)
        rebuilt = read_spl(result.output / f"{HOPE}.SPL")
        self.assertEqual(257, len(rebuilt.abilities))
        raw = (result.output / f"{HOPE}.SPL").read_bytes()
        fo = struct.unpack_from("<I", raw, 0x6A)[0]
        total_fx = (len(raw) - fo) // 48
        self.assertLessEqual(total_fx, 0xFFFF)
        self.assertEqual(rebuilt.abilities[0].effects, rebuilt.abilities[256].effects)
        self.assertTrue((result.output / f"{COURAGE}.SPL").is_file())

    def test_rereview17_p2_11_and_p2_12_exact_sizes_and_rollback(self) -> None:
        def _make_spl(abilities: list[tuple[int, int]], fx_bytes: bytes, trailer: bytes = b"") -> bytes:
            hdr = bytearray(0x72); hdr[:8] = b"SPL V1  "
            struct.pack_into("<I", hdr, 0x64, 0x72)
            struct.pack_into("<H", hdr, 0x68, len(abilities))
            struct.pack_into("<I", hdr, 0x6A, 0x72 + len(abilities) * 0x28)
            ab_buf = bytearray()
            for idx, (cnt, first) in enumerate(abilities):
                ab = bytearray(0x28)
                ab[0] = 2; ab[2] = 2; ab[0x0C] = 4
                struct.pack_into("<H", ab, 0x10, idx + 1)
                struct.pack_into("<HH", ab, 0x1E, cnt, first)
                ab_buf.extend(ab)
            return bytes(hdr + ab_buf + fx_bytes + trailer)

        # P2-11a: Overlapping 40,000-record slices of replaceable op19 effects rebuild cleanly and preserve trailer.
        op19 = SplEffect(opcode=19, target=2, parameter1=1, timing=0, duration=60).to_bytes()
        trailer_a = b"CBRTRAIL_SUCCESS"
        big_hope = _make_spl([(40000, 0), (40000, 10000)], op19 * 50000, trailer=trailer_a)
        res_a, _ = self.run_layout({f"{HOPE}.SPL": lambda _: big_hope})
        self.assertTrue(res_a.succeeded, res_a.transcript)
        raw_a = (res_a.output / f"{HOPE}.SPL").read_bytes()
        self.assertTrue(raw_a.endswith(trailer_a))
        sp_a = SplFile.from_bytes(raw_a[: -len(trailer_a)])
        self.assertEqual(2, len(sp_a.abilities))
        self.assertLess(len(sp_a.all_effects()), 64)

        # P2-11b: 4,096 empty Hope abilities stay independent (not deduplicated) when exact rebuilt count fits.
        many_hope = _make_spl([(0, 0) for _ in range(4096)], b"")
        res_b, _ = self.run_layout({f"{HOPE}.SPL": lambda _: many_hope})
        self.assertTrue(res_b.succeeded, res_b.transcript)
        raw_b = (res_b.output / f"{HOPE}.SPL").read_bytes()
        sp_b = SplFile.from_bytes(raw_b)
        self.assertEqual(4096, len(sp_b.abilities))
        ao_b = struct.unpack_from("<I", raw_b, 0x64)[0]
        firsts = [struct.unpack_from("<H", raw_b, ao_b + i * 0x28 + 0x20)[0] for i in range(4096)]
        self.assertEqual(4096, len(set(firsts)))

        # P2-12: Two distinct 32,765-record presentation slices + trailer restore exact untouched bytes on overflow.
        op61 = SplEffect(opcode=61, target=2, parameter1=1, timing=0, duration=60).to_bytes()
        op61_b = SplEffect(opcode=61, target=2, parameter1=2, timing=0, duration=60).to_bytes()
        trailer_c = b"CBRTRAIL12345678"
        ovf_hope = _make_spl([(32765, 0), (32765, 32765)], op61 * 32765 + op61_b * 32765, trailer=trailer_c)
        res_c, _ = self.run_layout({f"{HOPE}.SPL": lambda _: ovf_hope})
        self.assertTrue(res_c.succeeded, res_c.transcript)
        self.assertEqual(ovf_hope, (res_c.output / f"{HOPE}.SPL").read_bytes())

        # Round 23 P2 #10: under eeex_live=1, M_CBREMO.lua reports HOOK_ACTIVE=false on overflow and true when both fit.
        import subprocess
        from tests.test_emotion_hope_courage import WEIDU as EM_WEIDU
        for label, want_hope, expect_active in (("ovf", ovf_hope, "0 == 1"), ("ok", None, "1 == 1")):
            with tempfile.TemporaryDirectory(prefix=f"cbr-em-hook-{label}-") as td:
                tp = Path(td)
                fx_dir = tp / "in"
                build_fixture(fx_dir, FixtureOptions())
                if want_hope is not None:
                    (fx_dir / f"{HOPE}.SPL").write_bytes(want_hope)
                tp2 = tp / "em_hook.tp2"
                tp2.write_text(
                    "BACKUP ~backup~\nAUTHOR ~test~\nBEGIN ~em_hook~\n"
                    f"INCLUDE ~{PRODUCTION_TPA.as_posix()}~\n"
                    "LAF cbr_apply_emotion_hope_courage\n"
                    f"  INT_VAR courage_spell_state={COURAGE_STATE} hope_spell_state={HOPE_STATE} eeex_live=1\n"
                    f"  STR_VAR resource_dir=~{fx_dir.as_posix()}~ courage_resref=~{COURAGE}~ hope_resref=~{HOPE}~\n"
                    f"          fear_resref=~{FEAR}~ horror_resref=~{HORROR}~ innate_horror_resref=~{INNATE_HORROR}~\n"
                    f"          hopelessness_resref=~{HOPELESSNESS}~ symbol_resref=~{SYMBOL}~\n"
                    "END\n",
                    encoding="utf-8",
                )
                proc = subprocess.run(
                    [str(EM_WEIDU), str(tp2), "--nogame", "--force-install-list", "0", "--no-exit-pause", "--quick-log"],
                    cwd=tp, capture_output=True, text=True, timeout=60, check=False,
                )
                self.assertEqual(0, proc.returncode, proc.stdout + proc.stderr)
                em_lua = (fx_dir / "M_CBREMO.lua").read_text(encoding="utf-8")
                self.assertIn(f"CBREMO.HOOK_ACTIVE = ({expect_active})", em_lua, label)

        # P3-3: Two identical 32,768-effect rebuilt slices (= exactly 65,536 total) stay independent.
        op61_cnt = 32768 - 9  # Provider Hope adds 9 fixed records (2 + 2 cleanse + 4 stats + 1 state; portrait_icon = -1)
        exact_hope = _make_spl([(op61_cnt, 0), (op61_cnt, 0)], op61 * op61_cnt)
        res_d, _ = self.run_layout({f"{HOPE}.SPL": lambda _: exact_hope})
        self.assertTrue(res_d.succeeded, res_d.transcript)
        raw_d = (res_d.output / f"{HOPE}.SPL").read_bytes()
        ao_d, _, fo_d = struct.unpack_from("<IHI", raw_d, 0x64)
        c0, f0 = struct.unpack_from("<HH", raw_d, ao_d + 0x1E)
        c1, f1 = struct.unpack_from("<HH", raw_d, ao_d + 0x28 + 0x1E)
        self.assertEqual(32768, c0)
        self.assertEqual(32768, c1)
        self.assertEqual((0, 32768), (f0, f1))
        self.assertEqual(len(raw_d), fo_d + 65536 * 48)

        # Round 20 P2 #9: 65,527 casting effects + two empty abilities with different unused first indices share one 9-effect slice (= 65,536).
        hdr_e = bytearray(0x72); hdr_e[:8] = b"SPL V1  "
        struct.pack_into("<I", hdr_e, 0x64, 0x72)
        struct.pack_into("<H", hdr_e, 0x68, 2)
        struct.pack_into("<I", hdr_e, 0x6A, 0x72 + 2 * 0x28)
        struct.pack_into("<HH", hdr_e, 0x6E, 0, 65527)
        ab_e = bytearray()
        for idx, unused_first in enumerate((10, 20)):
            ab = bytearray(0x28)
            ab[0] = 2; ab[2] = 2; ab[0x0C] = 4
            struct.pack_into("<H", ab, 0x10, idx + 1)
            struct.pack_into("<HH", ab, 0x1E, 0, unused_first)
            ab_e.extend(ab)
        empty_hope = bytes(hdr_e + ab_e + op61 * 65527)
        res_e, _ = self.run_layout({f"{HOPE}.SPL": lambda _: empty_hope})
        self.assertTrue(res_e.succeeded, res_e.transcript)
        raw_e = (res_e.output / f"{HOPE}.SPL").read_bytes()
        ao_e, _, fo_e = struct.unpack_from("<IHI", raw_e, 0x64)
        ec0, ef0 = struct.unpack_from("<HH", raw_e, ao_e + 0x1E)
        ec1, ef1 = struct.unpack_from("<HH", raw_e, ao_e + 0x28 + 0x1E)
        self.assertEqual((9, 9), (ec0, ec1))
        self.assertEqual((65527, 65527), (ef0, ef1))
        self.assertEqual(len(raw_e), fo_e + 65536 * 48)

        # Round 21 P2 #9: 65,527 casting effects + two abilities with replaceable op19 at different indices share one 9-effect slice (= 65,536).
        hdr_f = bytearray(0x72); hdr_f[:8] = b"SPL V1  "
        struct.pack_into("<I", hdr_f, 0x64, 0x72)
        struct.pack_into("<H", hdr_f, 0x68, 2)
        struct.pack_into("<I", hdr_f, 0x6A, 0x72 + 2 * 0x28)
        struct.pack_into("<HH", hdr_f, 0x6E, 0, 65527)
        ab_f = bytearray()
        for idx, src_first in enumerate((65527, 65528)):
            ab = bytearray(0x28)
            ab[0] = 2; ab[2] = 2; ab[0x0C] = 4
            struct.pack_into("<H", ab, 0x10, idx + 1)
            struct.pack_into("<HH", ab, 0x1E, 1, src_first)
            ab_f.extend(ab)
        trailer_f = b"CBRTRAIL_R21P29"
        rep_hope = bytes(hdr_f + ab_f + op61 * 65527 + op19 * 2 + trailer_f)
        res_f, _ = self.run_layout({f"{HOPE}.SPL": lambda _: rep_hope})
        self.assertTrue(res_f.succeeded, res_f.transcript)
        raw_f = (res_f.output / f"{HOPE}.SPL").read_bytes()
        self.assertTrue(raw_f.endswith(trailer_f))
        ao_f, _, fo_f = struct.unpack_from("<IHI", raw_f, 0x64)
        fc0, ff0 = struct.unpack_from("<HH", raw_f, ao_f + 0x1E)
        fc1, ff1 = struct.unpack_from("<HH", raw_f, ao_f + 0x28 + 0x1E)
        self.assertEqual((9, 9), (fc0, fc1))
        self.assertEqual((65527, 65527), (ff0, ff1))
        self.assertEqual(len(raw_f) - len(trailer_f), fo_f + 65536 * 48)

        # Adverse P2 #9: FEAR.SPL with 65,533 casting effects + two abilities at different indices/counts
        # (ability 0: op24 + owned op321 COURAGE at 65533; ability 1: op24 at 65535).
        # Independent rebuild would need 65,537 (> 65,536); sharing one 2-effect slice fits in 65,535 and preserves trailer.
        op24 = SplEffect(opcode=24, target=2, parameter1=1, timing=0, duration=60).to_bytes()
        op321_c = SplEffect(opcode=321, target=2, timing=1, resource=COURAGE).to_bytes()
        hdr_g = bytearray(0x72); hdr_g[:8] = b"SPL V1  "
        struct.pack_into("<I", hdr_g, 0x64, 0x72)
        struct.pack_into("<H", hdr_g, 0x68, 2)
        struct.pack_into("<I", hdr_g, 0x6A, 0x72 + 2 * 0x28)
        struct.pack_into("<HH", hdr_g, 0x6E, 0, 65533)
        ab_g = bytearray()
        for idx, (src_cnt, src_first) in enumerate(((2, 65533), (1, 65535))):
            ab = bytearray(0x28)
            ab[0] = 2; ab[2] = 2; ab[0x0C] = 4
            struct.pack_into("<H", ab, 0x10, idx + 1)
            struct.pack_into("<HH", ab, 0x1E, src_cnt, src_first)
            ab_g.extend(ab)
        trailer_g = b"CBRTRAIL_ADV_R21"
        adv_fear = bytes(hdr_g + ab_g + op61 * 65533 + op24 + op321_c + op24 + trailer_g)
        res_g, _ = self.run_layout({f"{FEAR}.SPL": lambda _: adv_fear})
        self.assertTrue(res_g.succeeded, res_g.transcript)
        raw_g = (res_g.output / f"{FEAR}.SPL").read_bytes()
        self.assertTrue(raw_g.endswith(trailer_g))
        ao_g, _, fo_g = struct.unpack_from("<IHI", raw_g, 0x64)
        gc0, gf0 = struct.unpack_from("<HH", raw_g, ao_g + 0x1E)
        gc1, gf1 = struct.unpack_from("<HH", raw_g, ao_g + 0x28 + 0x1E)
        self.assertEqual((2, 2), (gc0, gc1))
        self.assertEqual((65533, 65533), (gf0, gf1))
        self.assertEqual(len(raw_g) - len(trailer_g), fo_g + 65535 * 48)

    def test_stock_layout_is_its_own_materialized_form(self) -> None:
        # Control for the oracle below: the stock fixture is already disjoint.
        result, fixture = self.run_layout({})
        self.assertTrue(result.succeeded, result.transcript)
        for path in fixture.glob("*.SPL"):
            self.assertEqual(path.read_bytes(), materialized(path.read_bytes()), path.name)
            _assert_exact_partition_coverage(self, path.read_bytes(), SPL_ABILITY_SIZE)

    def test_level_headers_sharing_one_slice_get_independent_rebuilt_slices(self) -> None:
        shared = {
            f"{resref}.SPL": lambda data: apply_beneficial_variant(data, ("shared_slice",))
            for resref in (COURAGE, HOPE)
        }
        result, fixture = self.assert_layout_rebuilds_like_materialized(shared)
        EmotionVariantTransformerTests.assert_rebuilt_per_header(self, result, fixture)
        for resref in (COURAGE, HOPE):
            before = read_spl(fixture / f"{resref}.SPL")
            after = read_spl(result.output / f"{resref}.SPL")
            self.assertEqual(2, len(after.abilities))
            # One shared input slice yields two equal but separate output slices.
            self.assertEqual(before.abilities[0].effects, before.abilities[1].effects)
            first, second = after.abilities
            self.assertEqual(
                [e.to_bytes() for e in first.effects], [e.to_bytes() for e in second.effects]
            )
            self.assertEqual(SECOND_HEADER_REQUIRED_LEVEL, second.required_level)
            self.assertEqual(first.projectile + SECOND_HEADER_PROJECTILE_DELTA, second.projectile)
        self.assert_untargeted_files_match_stock(result, {f"{COURAGE}.SPL", f"{HOPE}.SPL"})

    def test_partly_overlapping_slices_are_rebuilt_from_each_headers_view(self) -> None:
        overlap = {
            f"{resref}.SPL": lambda data: apply_beneficial_variant(data, ("overlap_slice",))
            for resref in (COURAGE, HOPE)
        }
        result, fixture = self.assert_layout_rebuilds_like_materialized(overlap)
        EmotionVariantTransformerTests.assert_rebuilt_per_header(self, result, fixture)
        for resref in (COURAGE, HOPE):
            before = read_spl(fixture / f"{resref}.SPL")
            after = read_spl(result.output / f"{resref}.SPL")
            old_first, old_second = before.abilities
            # The second header starts inside the first and runs past it.
            shared = old_first.effects[len(old_first.effects) // 2 :]
            self.assertEqual(shared, old_second.effects[: len(shared)])
            self.assertGreater(len(old_second.effects), len(shared))
            self.assertEqual(
                [e.to_bytes() for e in old_second.effects if e.opcode in PRESENTATION_OPCODES],
                [e.to_bytes() for e in after.abilities[1].effects if e.opcode in PRESENTATION_OPCODES],
            )
            self.assertEqual(
                _owned_semantics(after.abilities[0].effects),
                _owned_semantics(after.abilities[1].effects),
            )
        self.assert_untargeted_files_match_stock(result, {f"{COURAGE}.SPL", f"{HOPE}.SPL"})

    def test_casting_record_shared_with_the_first_header_is_kept_in_both(self) -> None:
        # Formerly rejected as the "beneficial_overlap" partition defect.
        transforms = {
            f"{resref}.SPL": overlap_casting_and_first_ability for resref in (COURAGE, HOPE)
        }
        result, fixture = self.assert_layout_rebuilds_like_materialized(transforms)
        EmotionVariantTransformerTests.assert_rebuilt_per_header(self, result, fixture)
        for resref in (COURAGE, HOPE):
            before = read_spl(fixture / f"{resref}.SPL")
            after = read_spl(result.output / f"{resref}.SPL")
            shared = before.casting_effects[-1]
            self.assertEqual(shared, before.abilities[0].effects[0])
            self.assertEqual(215, shared.opcode)
            self.assertEqual(before.casting_effects, after.casting_effects)
            self.assertEqual(
                1, [e.to_bytes() for e in after.abilities[0].effects].count(shared.to_bytes())
            )

    def test_adverse_headers_sharing_one_slice_each_receive_their_remover(self) -> None:
        cases = ((FEAR, COURAGE), (HOPELESSNESS, HOPE), (SYMBOL, HOPE))
        transforms = {
            f"{resref}.SPL": lambda data: share_last_header_slice(data, 0)
            for resref, _positive in cases
        }
        result, fixture = self.assert_layout_rebuilds_like_materialized(transforms)
        for resref, positive in cases:
            with self.subTest(resref=resref):
                before = read_spl(fixture / f"{resref}.SPL")
                after = read_spl(result.output / f"{resref}.SPL")
                _assert_exact_partition_coverage(
                    self, (result.output / f"{resref}.SPL").read_bytes(), SPL_ABILITY_SIZE
                )
                self.assertEqual(before.abilities[0].effects, before.abilities[-1].effects)
                self.assertEqual(len(before.abilities), len(after.abilities))
                self.assertEqual(
                    [e.to_bytes() for e in after.abilities[0].effects],
                    [e.to_bytes() for e in after.abilities[-1].effects],
                )
                for index, (old, new) in enumerate(
                    zip(before.abilities, after.abilities, strict=True)
                ):
                    self.assertEqual(
                        1,
                        sum(
                            1
                            for e in new.effects
                            if e.opcode == 321 and e.resource == positive
                        ),
                        f"{resref} header {index}",
                    )
                    self.assertEqual(
                        _masked(old.raw, *ABILITY_PARTITION_FIELDS),
                        _masked(new.raw, *ABILITY_PARTITION_FIELDS),
                    )
        for untouched in (HORROR, INNATE_HORROR):
            self.assertEqual(
                (fixture / f"{untouched}.SPL").read_bytes(),
                (result.output / f"{untouched}.SPL").read_bytes(),
            )

    def test_orphaned_records_do_not_gate_rebuild(self):
        for variant in ("beneficial_gap", "beneficial_trailing"):
            result, _ = self.run_layout({}, options=FixtureOptions(malformed=variant))
            self.assertTrue(result.succeeded, result.transcript)
            spell = read_spl(result.output / f"{COURAGE}.SPL")
            self.assertTrue(any(f.opcode == 18 and f.parameter1 == 5 for f in spell.abilities[0].effects))


class EmotionVariantInstallerTests(unittest.TestCase):
    """The public installer on synthetic games with valid alternate layouts."""

    # Borrow the public-installer assertions.  The TestCase class itself is
    # not imported into this module, so unittest does not rerun its tests.
    make_game = installer_tests.EmotionHopeCourageInstallerTests.make_game
    assert_spell_ids_contract = installer_tests.EmotionHopeCourageInstallerTests.assert_spell_ids_contract
    assert_failed_atomically = installer_tests.EmotionHopeCourageInstallerTests.assert_failed_atomically
    assert_adverse_outputs = installer_tests.EmotionHopeCourageInstallerTests.assert_adverse_outputs
    assert_matches_transformer_oracle = installer_tests.EmotionHopeCourageInstallerTests.assert_matches_transformer_oracle
    target_scrolls = installer_tests.EmotionHopeCourageInstallerTests.target_scrolls
    assert_publication_delta = installer_tests.EmotionHopeCourageInstallerTests.assert_publication_delta

    def install(self, options: GameOptions):
        game = self.make_game(options)
        process = game.run_install()
        transcript = game.transcript(process)
        self.assertEqual(0, process.returncode, transcript)
        self.assertIn("SUCCESSFULLY INSTALLED", transcript)
        self.assertNotIn("INSTALLED WITH WARNINGS", transcript)
        self.assertRegex(game.active_log(), r"(?m)#0\s+#301\b")
        game.assert_engine_inputs_stable(self)
        self.assert_spell_ids_contract(game)
        return game, transcript

    def descriptions(self, game) -> dict[str, str]:
        ids = game.effective_ids()
        found = {}
        for symbol in (COURAGE_SYMBOL, HOPE_SYMBOL):
            resref = spell_resref(ids.value(symbol), symbol)
            header = read_spl(game.override / f"{resref}.SPL").header_raw
            found[symbol] = _tlk_string(game.lang_tlk, struct.unpack_from("<i", header, 0x50)[0])
        return found

    def assert_provider_variant_semantics(self, game) -> None:
        """Both spells are installed providers here; check every header."""
        options = game.options
        cleanses = {
            COURAGE_RESREF: tuple(
                resref
                for resref in (FEAR_RESREF, HORROR_RESREF, game.innate_horror_resref)
                if resref != options.missing_adverse
            ),
            HOPE_RESREF: tuple(
                resref
                for resref in (game.hopelessness_resref, SYMBOL_HOPELESS_RESREF)
                if resref != options.missing_adverse
            ),
        }
        for resref, courage, other, state in (
            (COURAGE_RESREF, True, HOPE_RESREF, 211),
            (HOPE_RESREF, False, COURAGE_RESREF, 213),
        ):
            before = SplFile.from_bytes(game.original_bytes(resref, "SPL"))
            after = read_spl(game.override / f"{resref}.SPL")
            self.assertEqual(
                _masked(before.header_raw, *HEADER_TEXT_FIELDS),
                _masked(after.header_raw, *HEADER_TEXT_FIELDS),
                f"{resref} non-text header bytes",
            )
            self.assertEqual(len(before.abilities), len(after.abilities))
            for index, (old, new) in enumerate(zip(before.abilities, after.abilities, strict=True)):
                self.assertEqual(
                    _masked(old.raw, *ABILITY_PARTITION_FIELDS),
                    _masked(new.raw, *ABILITY_PARTITION_FIELDS),
                    f"{resref} header {index} non-effect fields",
                )
                self.assertEqual(
                    _canonical(
                        expected_slice(
                            old.effects,
                            courage=courage,
                            own=resref,
                            other=other,
                            cleanses=cleanses[resref],
                            state=state,
                        )
                    ),
                    _canonical(new.effects),
                    f"{resref} header {index}",
                )
            if len(after.abilities) > 1:
                owned = {_owned_semantics(ability.effects) for ability in after.abilities}
                self.assertEqual(1, len(owned), f"{resref} headers differ in owned semantics")
        self.assert_adverse_outputs(game, COURAGE_RESREF, HOPE_RESREF)
        self.assert_matches_transformer_oracle(game, COURAGE_RESREF, HOPE_RESREF)
        scrolls = self.target_scrolls(game, {COURAGE_RESREF, HOPE_RESREF})
        self.assert_publication_delta(game, {COURAGE_RESREF, HOPE_RESREF}, scrolls)

    def test_canonical_descriptions_keep_the_previous_exact_text(self) -> None:
        for symbols in ("both", "neither"):
            with self.subTest(symbols=symbols):
                game, _transcript = self.install(GameOptions(symbols=symbols, markers="present"))
                self.assertEqual(
                    {
                        COURAGE_SYMBOL: CANONICAL_COURAGE_DESCRIPTION,
                        HOPE_SYMBOL: CANONICAL_HOPE_DESCRIPTION,
                    },
                    self.descriptions(game),
                )
                strings = _tlk_strings(game.lang_tlk)
                self.assertEqual(
                    ["", "Emotion, Courage", CANONICAL_COURAGE_DESCRIPTION,
                     "Emotion, Hope", CANONICAL_HOPE_DESCRIPTION],
                    strings[:5],
                )
                self.assertFalse(any("%cbr_em_desc" in value for value in strings))

    def test_casting_time_range_and_school_variants_install_with_true_descriptions(self) -> None:
        canonical, _ = self.install(GameOptions(symbols="both", markers="present"))
        canonical_tree = _override_tree(canonical.override)
        cases = (
            (
                GameOptions(symbols="both", hope_variant=("casting_time_3",)),
                CANONICAL_COURAGE_DESCRIPTION,
                expected_description(CANONICAL_HOPE_DESCRIPTION, casting_time=3),
            ),
            (
                GameOptions(symbols="both", courage_variant=("range_60",)),
                expected_description(CANONICAL_COURAGE_DESCRIPTION, range_=60),
                CANONICAL_HOPE_DESCRIPTION,
            ),
            (
                GameOptions(
                    symbols="both", courage_variant=("school_8",), hope_variant=("school_8",)
                ),
                expected_description(CANONICAL_COURAGE_DESCRIPTION, school=8),
                expected_description(CANONICAL_HOPE_DESCRIPTION, school=8),
            ),
        )
        for options, courage_text, hope_text in cases:
            with self.subTest(courage=options.courage_variant, hope=options.hope_variant):
                game, _transcript = self.install(options)
                self.assert_provider_variant_semantics(game)
                self.assertEqual(
                    {COURAGE_SYMBOL: courage_text, HOPE_SYMBOL: hope_text},
                    self.descriptions(game),
                )
                # Same owned rebuild as the canonical install; only the varied
                # header field (and the description strref) may differ.
                for resref, variant in (
                    (COURAGE_RESREF, options.courage_variant),
                    (HOPE_RESREF, options.hope_variant),
                ):
                    name = f"{resref}.SPL"
                    expected = canonical_tree[name]
                    if variant:
                        expected = apply_beneficial_variant(expected, variant)
                    self.assertEqual(
                        _masked(expected, (0x50, 0x54)),
                        _masked(_override_tree(game.override)[name], (0x50, 0x54)),
                        name,
                    )

    def test_two_level_headers_install_with_identical_owned_semantics(self) -> None:
        game, _transcript = self.install(
            GameOptions(
                symbols="both",
                courage_variant=("two_headers",),
                hope_variant=("two_headers", "reordered"),
            )
        )
        self.assert_provider_variant_semantics(game)
        for resref in (COURAGE_RESREF, HOPE_RESREF):
            spell = read_spl(game.override / f"{resref}.SPL")
            self.assertEqual(2, len(spell.abilities))
            self.assertEqual(SECOND_HEADER_REQUIRED_LEVEL, spell.abilities[1].required_level)
        self.assertEqual(
            {
                COURAGE_SYMBOL: CANONICAL_COURAGE_DESCRIPTION,
                HOPE_SYMBOL: CANONICAL_HOPE_DESCRIPTION,
            },
            self.descriptions(game),
        )

    def test_shared_and_overlapping_slices_install_with_canonical_descriptions(self) -> None:
        game, _transcript = self.install(
            GameOptions(
                symbols="both",
                courage_variant=("shared_slice",),
                hope_variant=("overlap_slice",),
            )
        )
        for resref in (COURAGE_RESREF, HOPE_RESREF):
            count, coverage = _raw_partition_coverage(
                game.original_bytes(resref, "SPL"), SPL_ABILITY_SIZE
            )
            self.assertEqual(list(range(count)), sorted(set(coverage)), resref)
            self.assertNotEqual(len(coverage), len(set(coverage)), resref)
            self.assertEqual(2, len(read_spl(game.override / f"{resref}.SPL").abilities))
        self.assert_provider_variant_semantics(game)
        self.assertEqual(
            {
                COURAGE_SYMBOL: CANONICAL_COURAGE_DESCRIPTION,
                HOPE_SYMBOL: CANONICAL_HOPE_DESCRIPTION,
            },
            self.descriptions(game),
        )

    def test_disagreeing_headers_describe_first_without_warning(self):
        game, transcript = self.install(GameOptions(symbols="both", hope_variant=("two_headers_disagree",)))
        self.assert_provider_variant_semantics(game)
        self.assertEqual(CANONICAL_HOPE_DESCRIPTION, self.descriptions(game)[HOPE_SYMBOL])
        self.assertNotIn("INSTALLED WITH WARNINGS", transcript)

    def test_unknown_school_omits_the_school_line_without_warning(self) -> None:
        game, transcript = self.install(
            GameOptions(symbols="both", courage_variant=("school_11",))
        )
        self.assert_provider_variant_semantics(game)
        self.assertEqual(
            {
                COURAGE_SYMBOL: expected_description(CANONICAL_COURAGE_DESCRIPTION, school=11),
                HOPE_SYMBOL: CANONICAL_HOPE_DESCRIPTION,
            },
            self.descriptions(game),
        )
        self.assertTrue(self.descriptions(game)[COURAGE_SYMBOL].startswith("Emotion, Courage\n\nLevel: 4\n"))
        self.assertNotRegex(transcript, r"WARNING:.*spell school")

    def test_public_changed_target_type_is_overwritten(self):
        for options, resref in ((GameOptions(symbols="both", courage_variant=("target_1",)), COURAGE_RESREF),
                                (GameOptions(symbols="both", hope_variant=("second_target_1",)), HOPE_RESREF)):
            game, _ = self.install(options)
            self.assertTrue(all(a.target == 4 for a in read_spl(game.override / f"{resref}.SPL").abilities))

    def test_existing_private_status_row_is_rewritten_with_variant_descriptions(self) -> None:
        # Reuse the existing private icon row while publishing both descriptions.
        variant = ("two_headers", "casting_time_3", "range_60", "school_8", "reordered")
        game, _ = self.install(
            GameOptions(
                symbols="hope_only",
                hope_variant=variant,
                statdesc_layout="courage_d_collision",
            )
        )
        self.assertEqual(
            {
                COURAGE_SYMBOL: CANONICAL_COURAGE_DESCRIPTION,
                HOPE_SYMBOL: expected_description(
                    CANONICAL_HOPE_DESCRIPTION, school=8, casting_time=3, range_=60
                ),
            },
            self.descriptions(game),
        )
        courage = spell_resref(game.effective_ids().value(COURAGE_SYMBOL), COURAGE_SYMBOL)
        table = TwoDA.from_text(game.effective_bytes("STATDESC", "2DA").decode("ascii"))
        self.assertEqual(f"{courage}D", table.cell("201", "BAM_FILE"))
        self.assertEqual("Courage", _tlk_string(game.lang_tlk, int(table.cell("201", "DESCRIPTION"))))
        effects = [f for f in read_spl(game.override / f"{courage}.SPL").all_effects() if f.opcode == 142]
        self.assertEqual([201], [f.parameter2 for f in effects])

    def test_variant_force_reinstall_is_byte_stable_and_uninstall_restores(self) -> None:
        game, _transcript = self.install(
            GameOptions(
                symbols="both",
                courage_variant=("two_headers", "range_60"),
                hope_variant=("casting_time_3", "school_8", "reordered"),
            )
        )
        first_override = _override_tree(game.override)
        first_tlk = game.lang_tlk.read_bytes()
        self.assertEqual(
            {
                COURAGE_SYMBOL: expected_description(CANONICAL_COURAGE_DESCRIPTION, range_=60),
                HOPE_SYMBOL: expected_description(
                    CANONICAL_HOPE_DESCRIPTION, school=8, casting_time=3
                ),
            },
            self.descriptions(game),
        )
        second = game.run_reinstall()
        self.assertEqual(0, second.returncode, game.transcript(second))
        self.assertIn("SUCCESSFULLY INSTALLED", game.transcript(second))
        self.assertEqual(first_override, _override_tree(game.override))
        self.assertEqual(first_tlk, game.lang_tlk.read_bytes())
        uninstall = game.run_uninstall()
        self.assertEqual(0, uninstall.returncode, game.transcript(uninstall))
        self.assertNotRegex(game.active_log(), r"(?m)#0\s+#301\b")
        self.assertEqual(game.pre_override, _override_tree(game.override))
        self.assertEqual(first_tlk, game.lang_tlk.read_bytes())
        game.assert_engine_inputs_stable(self)


class EmotionDescriptionSourceTests(unittest.TestCase):
    def test_translation_uses_header_placeholders_and_standard_school_names(self) -> None:
        tra = TRA.read_text(encoding="utf-8")
        for ref in (3012, 3014):
            body = re.search(rf"(?ms)^@{ref}\s*=\s*~(?P<body>[^~]*)~", tra)
            self.assertIsNotNone(body, ref)
            text = body.group("body")  # type: ignore[union-attr]
            for placeholder in (
                "%cbr_em_desc_school_line%",
                "Level: %cbr_em_desc_level%",
                "Range: %cbr_em_desc_range% ft.",
                "Casting Time: %cbr_em_desc_casting_time%",
            ):
                self.assertEqual(1, text.count(placeholder), (ref, placeholder))
            self.assertNotIn("(Enchantment/Charm)", text)
            self.assertIn("Area of Effect: 7-foot radius", text)
        for school, name in SCHOOL_NAMES.items():
            self.assertRegex(tra, rf"(?m)^@{3030 + school}\s*=\s*~{re.escape(name)}~")


if __name__ == "__main__":
    unittest.main()
