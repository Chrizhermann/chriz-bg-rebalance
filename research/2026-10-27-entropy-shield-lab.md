# Entropy Shield: what really removes it (lab, 2026-10-27)

Research date: 2026-10-27 (Asia/Seoul). Continues the static
[2026-10-06 Entropy Shield research](2026-10-06-entropy-shield.md). Christopher reported
that in play almost nothing except Secret Word seemed to take the shield down, and that
"a few immunities are great, but all of them is overkill". This record establishes in a
disposable lab what each counter removes, alone and next to other spell protections.

Upstream work credited here: Entropy Shield comes from IWDification (the IWD spell
import by DavidW and the G3 contributors); Sword Coast Stratagems by DavidW adds its
abjuration immunity and makes it a spell protection; Spell Revisions by Demivrgvs and the
G3 contributors owns the counter spells; EEex by Bubb runs the lab harness.

## Lab and provenance

<!-- LAB-SECTION -->

## What the shield contains

The installed spell (`CLERIC_ENTROPY_SHIELD`, `SPPR620` on this install) has ten ability
headers. Each carries the same set of protections with power 6 and dispel/bypass flags 3;
only the duration grows with the caster level (66 to 120 seconds).

| Protection | Effects | Origin |
|---|---|---|
| +6 Armor Class | opcode 0 | IWD |
| +2 to all saving throws | opcode 325 | IWD |
| 50% acid, cold, electricity and fire resistance | opcodes 27 to 30 | IWD |
| Immunity to missile weapons: arrows, bolts, bullets, darts, thrown daggers and axes, spears and their named variants | 75 × opcode 83 (projectile immunity) | IWD, list fixed by IWDification |
| Immunity to missile spells: Magic Missile, Chromatic Orb, Melf's Acid Arrow, Flame Arrow, Icelance, Magical Stone, Sol's Searing Orb and SCS innate copies | opcode 318 per resource | IWD, resources adapted by IWDification |
| Immunity to Flame Strike | opcode 318 on the Flame Strike damage resource | IWDification |
| Immunity to the abjuration school | 3 × opcode 204 school 1, plus opcode 282 (`WIZARD_SPELL_IMMUNITY` 1) | SCS |
| AI markers | opcode 328: `ENTROPY_SHIELD` 30, `SI_ABJURATION` 56, `BUFF_PRO_SPELLS` 66, `PRO_SPELLS_LEVEL_SIX_SEVEN_EIGHT` 186, `SPELL_PROTECTION` 187 | SCS detectable spells |

SCS changes the secondary type to spell protections (1), so Secret Word and the stronger
anti-spell attacks can remove it. Those counters are secondary type 4 (magic attack); the
abjuration immunity cannot block that category.

<!-- RESULTS-SECTION -->

## What the SCS AI reads from the shield

- `ENTROPY_SHIELD` (30) means "immune to arrows, Magic Missile and Flame Strike" to the
  AI: `ArrowSafe`, `MagicMissile` and `FlameStrike` in `ssl/library_iwd_divine.slb`, and
  the ranged-attack checks of `genai/ssl/shoot.ssl` (compiled into every SCS creature
  script, for example `!CheckSpellState([PC],ENTROPY_SHIELD)` before shooting).
- `SIAbjuration` reads `CheckStat(target,1,WIZARD_SPELL_IMMUNITY)`, which only the
  shield's opcode 282 sets. SCS mages and priests skip Breach, Dispel/Remove Magic,
  Imprisonment and Trap the Soul against such a target (`mage/ssl/combatblocks/*`,
  `priest/ssl/combatblocks/remove_magic.ssl`).
- The priest renewal block (`priest/ssl/generalblocks/renew.ssl:149-160`) recasts the
  shield when `!CheckStat(Myself,1,WIZARD_SPELL_IMMUNITY)`. In this install about 100
  compiled SCS priest scripts (`DW#PR*`, `DW#CM*` and others) contain it.
- `BUFF_PRO_SPELLS` (66) makes the target an anti-spell target (`SpellProtectionTarget`,
  `DispelTarget`).
- The SCS prebuff copy (`DWSP620`, listed as `CLERIC_ENTROPY_SHIELD_PREBUFF` in
  `weidu_external/data/STRATAGEMS/instant_prebuff_spells.2da`) carries the same
  protections without the visual; enemy priests use it before a fight.

<!-- DECISION-SECTION -->
