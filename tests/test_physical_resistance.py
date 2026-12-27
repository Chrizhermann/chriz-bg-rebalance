"""Core behavior of the physical-resistance soft cap, without a live game.

The Lua simulator deliberately calls the production Apply entry point directly.
It proves the curve, party scope, and rebuild marker semantics, NOT that a native
engine hook reaches this entry point before the engine's 100% clamp. In particular,
the 95% cases pass untruncated inputs; engine integration needs separate evidence.
"""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_cbrapr_listener import _find_lua


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "chriz-bg-rebalance/lua/M_CBRRES.lua"
SIM = ROOT / "tests/lua/physical_resistance_sim.lua"


class PhysicalResistanceCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.lua = _find_lua()
        if cls.lua is None:
            raise unittest.SkipTest("no Lua interpreter found (set CBR_LUA to enable)")

    def run_scenario(self, scenario: str, cap: int = 90, state: int = 242) -> dict[str, str]:
        with tempfile.TemporaryDirectory(prefix="cbr-resistance-core-") as temporary:
            root = Path(temporary)
            listener = root / "M_CBRRES.lua"
            source = TEMPLATE.read_text(encoding="ascii")
            source = source.replace("%CBR_RES_CAP%", str(cap))
            source = source.replace("%CBR_RES_STATE%", str(state))
            listener.write_text(source, encoding="ascii", newline="\n")
            process = subprocess.run(
                [self.lua, str(SIM), str(listener), str(state), scenario],
                cwd=root, capture_output=True, text=True, timeout=30, check=False,
            )
            transcript = f"{process.stdout}\n{process.stderr}"
            self.assertEqual(process.returncode, 0, transcript)
            observations = dict(
                line.split("\t", 1) for line in process.stdout.splitlines() if "\t" in line
            )
            self.assertEqual(observations.get("forbidden_calls"), "0", transcript)
            return observations

    def test_half_effectiveness_above_eighty_and_ninety_cap(self) -> None:
        seen = self.run_scenario("curve")
        expected = {
            -100: -100, -1: -1, 0: 0, 79: 79, 80: 80, 81: 80,
            82: 81, 89: 84, 90: 85, 99: 89, 100: 90,
            101: 90, 109: 90, 110: 90, 200: 90,
        }
        for raw, result in expected.items():
            with self.subTest(raw=raw):
                self.assertEqual(seen[f"raw_{raw}"], str(result))
        self.assertEqual(seen["monotonic"], "true")

    def test_optional_ninety_five_cap_requires_untruncated_110_input(self) -> None:
        seen = self.run_scenario("curve", cap=95)
        for raw, result in {80: 80, 90: 85, 100: 90, 101: 90, 109: 94, 110: 95, 200: 95}.items():
            with self.subTest(raw=raw):
                self.assertEqual(seen[f"raw_{raw}"], str(result))
        self.assertEqual(seen["monotonic"], "true")

    def test_four_damage_types_are_transformed_independently(self) -> None:
        seen = self.run_scenario("mixed")
        self.assertEqual(seen["physical"], "80,85,90,-20")
        self.assertEqual(seen["other_unchanged"], "true")
        self.assertEqual(seen["base_unchanged"], "true")
        self.assertEqual(seen["temp_unchanged"], "true")
        self.assertEqual(seen["effects_unchanged"], "true")

    def test_fast_passes_do_not_repeatedly_reduce_resistance(self) -> None:
        seen = self.run_scenario("cadence")
        self.assertEqual(seen["first"], "85,85,85,85")
        self.assertEqual(seen["after_200_passes"], seen["first"])
        self.assertEqual(seen["same_value_fresh_rebuild"], "82,82,82,82")
        self.assertEqual(seen["buff_applied"], "90,90,90,90")
        self.assertEqual(seen["buff_expired"], "70,70,70,70")

    def test_marker_survives_passes_and_clears_with_stats_rebuild(self) -> None:
        seen = self.run_scenario("marker")
        self.assertEqual(seen["after_apply"], "1")
        self.assertEqual(seen["before_reapply"], "0")
        self.assertEqual(seen["after_reapply"], "1")
        self.assertEqual(seen["sibling_states_preserved"], "true")

    def test_alternate_allocated_marker_including_bit31(self) -> None:
        for state in (1, 31, 32, 127, 255):
            with self.subTest(state=state):
                seen = self.run_scenario("marker", state=state)
                self.assertEqual(seen["after_reapply"], "1")
                self.assertEqual(seen["sibling_states_preserved"], "true")

    def test_enemies_neutrals_summons_and_clones_are_not_party_members(self) -> None:
        seen = self.run_scenario("nonparty")
        self.assertEqual(seen["writes"], "0")
        self.assertEqual(seen["markers"], "0")
        self.assertEqual(seen["all_unchanged"], "true")

    def test_join_exit_and_rejoin_use_current_membership(self) -> None:
        seen = self.run_scenario("membership")
        self.assertEqual(seen["before_join"], "100,100,100,100")
        self.assertEqual(seen["after_join"], "90,90,90,90")
        self.assertEqual(seen["writes_after_exit"], "0")
        self.assertEqual(seen["exit_without_rebuild"], "90,90,90,90")
        self.assertEqual(seen["exit_after_rebuild"], "100,100,100,100")
        self.assertEqual(seen["after_rejoin"], "90,90,90,90")

    def test_new_sprite_after_save_load_does_not_reuse_old_derived_state(self) -> None:
        seen = self.run_scenario("save_load")
        self.assertEqual(seen["before_load"], "90,90,90,90")
        self.assertEqual(seen["after_load"], "85,85,85,85")
        self.assertEqual(seen["old_untouched"], "true")

    def test_unreadable_fields_are_local_and_other_sprites_continue(self):
        fields = ("missing_field", "string_field", "nan_field", "infinite_field")
        for scenario in (*fields, "missing_stats", "missing_states", "missing_get", "missing_set",
                         "copy_states", "bad_portrait_index"):
            with self.subTest(scenario=scenario):
                seen = self.run_scenario(scenario)
                self.assertEqual(seen["writes"], "3" if scenario in fields else "0")
                self.assertEqual(seen["failed"], "false")
                self.assertEqual(seen["failure_logs"], "0" if scenario == "bad_portrait_index" else "1")
                self.assertEqual(seen["later_healthy_unchanged"], "false")

    def test_module_reload_does_not_restore_an_old_failure_fuse(self):
        seen = self.run_scenario("failure_reload")
        self.assertEqual(seen["failed"], "false")
        self.assertEqual(seen["failure_logs"], "1")
        self.assertEqual(seen["writes"], "3")

    def test_registered_callback_applies_once_per_rebuild(self) -> None:
        seen = self.run_scenario("registered_callback")
        self.assertEqual(seen["listeners"], "1")
        self.assertEqual(seen["physical"], "90,90,90,90")
        self.assertEqual(seen["after_fast_passes"], seen["physical"])

    def test_successful_module_reload_keeps_one_live_callback(self) -> None:
        seen = self.run_scenario("successful_reload")
        self.assertEqual(seen["listeners"], "1")
        self.assertEqual(seen["after_reload"], "90,90,90,90")
        self.assertEqual(seen["fresh_after_reload"], "85,85,85,85")

    def test_charmed_hostile_party_member_still_uses_the_player_rule(self) -> None:
        seen = self.run_scenario("party_hostile_ea")
        self.assertEqual(seen["physical"], "90,90,90,90")
        self.assertEqual(seen["marker"], "1")

    def test_short_immunity_window_keeps_native_value(self) -> None:
        seen = self.run_scenario("window_set")
        self.assertEqual(seen["divine_protection"], "100,100,100,100")
        self.assertEqual(seen["native_passthrough"], "100,95,87,81")
        self.assertEqual(seen["increment_100"], "100,100,100,100")
        self.assertEqual(seen["increment_150"], "100,100,100,100")
        self.assertEqual(seen["set_120"], "100,100,100,100")

    def test_window_covers_only_its_own_damage_types(self) -> None:
        seen = self.run_scenario("window_partial")
        self.assertEqual(seen["piercing_only"], "90,90,100,90")
        self.assertEqual(seen["slashing_and_missile"], "100,90,90,100")
        self.assertEqual(seen["crushing_among_others"], "90,100,90,90")

    def test_stacking_permanent_delayed_and_completed_effects_are_not_windows(self) -> None:
        seen = self.run_scenario("not_windows")
        for name in (
            "set_99", "increment_99", "percentage_200", "two_increments_of_50",
            "timing_0_unapplied", "timing_1_permanent", "timing_2_equipped",
            "timing_3_delayed", "timing_4_delayed", "timing_9_permanent", "timing_10_ticks",
            "done_integer", "done_boolean", "opcode_177_wrapper", "other_resistances",
        ):
            with self.subTest(candidate=name):
                self.assertEqual(seen[name], "90,90,90,90")

    def test_equipped_effects_never_open_a_window(self) -> None:
        self.assertEqual(self.run_scenario("equipped_list_ignored")["physical"], "90,90,90,90")

    def test_window_starts_and_ends_with_the_effect_itself(self) -> None:
        seen = self.run_scenario("window_lifecycle")
        self.assertEqual(seen["before_cast"], "85,85,85,85")
        self.assertEqual(seen["before_fast_passes"], "85,85,85,85")
        self.assertEqual(seen["cast_rebuild"], "100,100,100,100")
        self.assertEqual(seen["during_fast_passes"], "100,100,100,100")
        self.assertEqual(seen["during_periodic_rebuild"], "100,100,100,100")
        self.assertEqual(seen["expired_rebuild"], "85,85,85,85")
        self.assertEqual(seen["after_fast_passes"], "85,85,85,85")
        self.assertEqual(seen["completed_not_purged"], "85,85,85,85")
        self.assertEqual(seen["recast_rebuild"], "100,100,100,100")
        self.assertEqual(seen["removed_rebuild"], "85,85,85,85")

    def test_window_passes_later_penalties_through(self) -> None:
        self.assertEqual(self.run_scenario("window_negative_after")["physical"], "85,85,85,85")

    def test_effect_list_is_scanned_only_when_the_curve_would_lower_a_value(self) -> None:
        seen = self.run_scenario("scan_scope")
        self.assertEqual(seen["visited_nothing_lowered"], "0")
        self.assertEqual(seen["not_lowered"], "80,80,80,80")
        self.assertEqual(seen["visited_one_scan"], "64")
        self.assertEqual(seen["window_81"], "81,81,81,81")
        self.assertEqual(seen["visited_fast_passes"], "0")
        self.assertEqual(seen["visited_nonparty"], "0")
        self.assertEqual(seen["nonparty"], "100,100,100,100")
        self.assertEqual(seen["visited_early_exit"], "4")
        self.assertEqual(seen["early"], "100,100,100,100")

    def test_registered_callback_honours_and_releases_window(self) -> None:
        seen = self.run_scenario("window_registered_callback")
        self.assertEqual(seen["with_window"], "100,100,100,100")
        self.assertEqual(seen["after_window"], "90,90,90,90")

    def test_window_rule_is_the_same_for_the_reserved_95_curve(self) -> None:
        seen = self.run_scenario("window_lifecycle", cap=95)
        self.assertEqual(seen["before_cast"], "85,85,85,85")
        self.assertEqual(seen["cast_rebuild"], "100,100,100,100")
        self.assertEqual(seen["expired_rebuild"], "85,85,85,85")

    def test_unreadable_effect_does_not_disable_other_channels_or_sprites(self):
        for scenario in ("missing_timed_list", "bad_effect_opcode", "bad_effect_amount",
                         "bad_effect_mode", "bad_effect_timing", "bad_effect_done"):
            with self.subTest(scenario=scenario):
                seen = self.run_scenario(scenario)
                self.assertEqual(seen["writes"], "0" if scenario == "missing_timed_list" else "4")
                self.assertEqual(seen["failed"], "false")
                self.assertEqual(seen["failure_logs"], "1" if scenario == "missing_timed_list" else "0")
                self.assertEqual(seen["later_healthy_unchanged"], "false")

    def test_missing_effect_list_iterator_disables_the_module_at_load(self) -> None:
        seen = self.run_scenario("missing_iterate")
        self.assertEqual(seen["failed"], "true")
        self.assertEqual(seen["listeners"], "0")
        self.assertEqual(seen["failure_logs"], "1")
        self.assertEqual(seen["apply_defined"], "false")

    def test_setter_failure_rolls_back_partial_stat_writes_and_marker(self) -> None:
        seen = self.run_scenario("setter_failure")
        self.assertEqual(seen["after_failure"], "100,100,100,100")
        self.assertEqual(seen["physical"], "90,90,90,90")
        self.assertEqual(seen["marker"], "1")
        self.assertEqual(seen["failed"], "false")
        self.assertEqual(seen["failure_logs"], "1")
        self.assertEqual(seen["later_healthy_unchanged"], "false")

    def test_live_toggle_via_cbrchm_and_set_enabled(self) -> None:
        from lupa import LuaRuntime
        lua = LuaRuntime(unpack_returned_tuples=True)
        g = lua.globals()
        source = TEMPLATE.read_text(encoding="ascii").replace("%CBR_RES_CAP%", "90").replace("%CBR_RES_STATE%", "242")
        g["_py_band"] = lambda a, b: int(a) & int(b)
        g["_py_bor"] = lambda a, b: int(a) | int(b)
        lua.execute("""
        EEex_Opcode_AddListsResolvedListener = function() end
        EEex_Sprite_GetPortraitIndex = function(s) return s.portrait end
        EEex_Utility_IterateCPtrList = function() end
        EEex_BAnd = function(a, b) return _py_band(a, b) end
        EEex_BOr = function(a, b) return _py_bor(a, b) end
        EEex_LShift = function(a, b) return a * (2 ^ b) end
        """)
        lua.execute(source)
        lua.execute("""
        local function makeSprite(v)
            local words = { [0]=0,[1]=0,[2]=0,[3]=0,[4]=0,[5]=0,[6]=0,[7]=0 }
            local st = {
                m_nResistSlashing = v, m_nResistCrushing = v,
                m_nResistPiercing = v, m_nResistMissile = v,
                m_spellStates = { get = function(_, i) return words[i] end, set = function(_, i, val) words[i] = val end },
            }
            return { portrait = 0, m_derivedStats = st, m_timedEffectList = {} }
        end
        CBRPhysRes.SetEnabled(false)
        local s1 = makeSprite(100)
        CBRPhysRes.Apply(s1)
        assert(s1.m_derivedStats.m_nResistSlashing == 100, "disabled should leave DR uncapped")
        CBRPhysRes.SetEnabled(true)
        CBRPhysRes.Apply(s1)
        assert(s1.m_derivedStats.m_nResistSlashing == 90, "re-enabled should cap DR")
        local active = false
        local chmOn = true
        CBRCHM = {
            OPTION_DEFAULTS = { PhysicalResCap = 1 },
            IsActive = function() return chmOn end,
            IsRuleActive = function(k) return chmOn and k == "PhysicalResCap" and active end,
        }
        local s2 = makeSprite(100)
        CBRPhysRes.Apply(s2)
        assert(s2.m_derivedStats.m_nResistSlashing == 100, "CBRCHM off overrides SetEnabled(true)")
        active = true
        CBRPhysRes.Apply(s2)
        assert(s2.m_derivedStats.m_nResistSlashing == 90, "CBRCHM on enforces cap")
        -- When Challenge Mode master switch is off, Gameplay toggle works independently.
        chmOn = false
        active = false
        local s3 = makeSprite(100)
        CBRPhysRes.Apply(s3)
        assert(s3.m_derivedStats.m_nResistSlashing == 90, "Gameplay toggle still applies when Challenge Mode is off")
        """)

    def test_live_toggle_restores_immediately_without_forbidden_calls_and_wires_hub(self) -> None:
        seen = self.run_scenario("toggle")
        self.assertEqual(seen["hub_id"], "cbr_physical_res_cap")
        self.assertEqual(seen["option_id"], "CBRRES_Enabled")
        self.assertEqual(seen["warning_wired"], "true")
        self.assertEqual(seen["capped"], "90,85,80,90")
        self.assertEqual(seen["marker_capped"], "1")
        self.assertEqual(seen["restored"], "100,90,80,110")
        self.assertEqual(seen["marker_restored"], "0")
        self.assertEqual(seen["allow_list_off"], "1")
        self.assertEqual(seen["ini_off"], "0")
        self.assertEqual(seen["synced_off"], "PhysicalResCap=0")
        self.assertEqual(seen["still_raw"], "100,90,80,110")
        self.assertEqual(seen["recapped"], "90,85,80,90")
        self.assertEqual(seen["marker_recapped"], "1")
        self.assertEqual(seen["allow_list_on"], "1")
        self.assertEqual(seen["ini_on"], "1")


if __name__ == "__main__":
    unittest.main()
