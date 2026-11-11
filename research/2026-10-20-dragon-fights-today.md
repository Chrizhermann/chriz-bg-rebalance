# The five dragon fights today

2026-10-20. Read-only inspection of Christopher's installed CEBG game (EET on 2.7.3.0,
SCS 35.21, Spell Revisions v4.21-chriz.5, Ascension, cdtweaks, this mod v0.4.0) for the
[dragon fights redesign](../docs/plans/2026-10-20-dragon-fights-redesign.md). Paths are
relative to the game folder; resources are the effective `override` copies. Nothing was
written to the game or launched. The fight shapes are read from SCS's scripts, not played.

## SCS dragon difficulty: correction

The SCS in-game menu names the steps `DEFAULT, BASIC, IMPROVED, TACTICAL, HARDCORE,
INSANE, INSANE PLUS, LEGACY OF BHAAL` for values 0–7
(`weidu_external/lang/STRATAGEMS/ENGLISH/DIFFICULTY.TRA`, @1050–@1057). For dragons it
offers only 1–5 (`stratagems/lib/data/difficulty_controls.2da`, row `dragon`: 6 and 7 are
−1). **Value 5 is Insane, the top dragon step,** not Hardcore; research 05 §4's mapping
(Hardcore = 5, Insane = 7) is wrong. Christopher's game runs dragons at 5.

What each step adds (`stratagems/ssl/difficulty.slb`, `stratagems/dragon/ssl/dragonsetup.ssl`,
descriptions @201–@205):

| Step | Value | Adds |
|---|---:|---|
| Basic | 1 | Vanilla-like, no sequencers or triggers |
| Improved | 2 | Sequencers and triggers, pre-emptive attacks |
| Tactical | 3 | `dw#innat`: instant innate casting, no spell failure |
| Hardcore | 4 | `dw#drahp`: max HP ×3 (opcode 18, 300 %, self-refreshing) |
| Insane | 5 | Breath accelerator: 50 % chance each round to regain the breath |

Value 0 follows the game slider: Hardcore's HP from game Hard up, Insane's breath only on
game Insane.

**Consequence for component 110:** its gate (explicit 5/6/7, or 0 with game Hard/Insane)
is active only at SCS dragon **Insane**, or when SCS follows a Hard/Insane game slider. The
README's "Hardcore and Insane (including the intermediate setting)" is wrong: Hardcore (4)
does not activate it, and there is no step between them.

## Shared facts

- Dragon weapons need at least +4 enchantment (`stratagems/dragon/dragon_shared.tph:8-13`):
  DRAGRED1 +4 (Firkraag, Saladrex), DRAGBLAW +5 (Nizidramanii'yt, Thaxll'ssillyia),
  DRAGGRE1 +4 (guardian). Protection from Magical Weapons blocks all of them.
- All five have THAC0 0 (SCS's `CRE_enforce_thac0`, `stratagems/sfo/filetype/lib_cre.tpa:1598-1620`).
- Breath cooldown `dragonbreath` is 12, 18 or 24 seconds at random (`dragondef.ssl:246-291`);
  the first breath is ready at once. Insane's accelerator resets it when `faster_breath`
  (6 s) runs out.
- Every script includes `dragondef`, `dragonsetup`, `wingbuffet` and `melee`. The spell
  lists are in `stratagems/dragon/dragon.tpa:108-214`.
- **SCS already has "Lower Fire Resistance"** (`DRAGON_LOWER_FIRE`, `SPIN682.SPL`), cast by
  Firkraag and Saladrex as top priority on the party (`dragred.ssl:115-119`, `gorsal.ssl:95`):
  fire resistance −50 for 36 seconds (6 rounds), area, **save vs. spell at −3 negates**
  (opcodes 30 and 142, savetype 1, bonus −3). High-level characters often save, and stacked
  resistance above 150 % stays immune.

## Firkraag (`FIRKRA02`, red)

- **Where:** `AR1203`. In the lair stands Conster (`FIRMAG01`, level-16 mage, neutral), the
  servant Firkraag sends after Garren's child (`FIRKRA02.DLG` state 15). Whether Conster
  joins the fight is unverified. Human form `FIRKRA01` in `AR0406`.
- **Stats:** HP 184 (×3 = 552 from Hardcore up), AC −11, APR 3, saves 3/5/4/4/6, MR 65,
  fire 100, level 23, XP 64,000.
- **SCS spells** (`stratagems/dragon/dragon.tpa:108-117`): Magic Missile ×4, Melf's Acid Arrow ×3, Dispel ×2,
  Slow, Haste, Greater Malison, Secret Word, Improved Invisibility, Breach ×2, Death Spell,
  Power Word Silence, Dragon Stoneskin, Lower Fire Resistance, Improved Haste, Dragon
  Silence, Warding Whip, a sequencer (Dispel Magic, Haste, Spell Deflection) and a Magic
  Missile sequencer.
- **Breath:** `SPIN693`, 24d10+12 fire (opcode 12), save vs. breath for half, bypasses Mirror
  Image.
- **Fight shape:** Dragon Fear, the sequencer, a Stoneskin contingency and Lower Fire
  Resistance first; then breath on cooldown, Secret Word and Warding Whip against casters,
  Breach, Death Spell and melee.
- **Dialogue:** 38 states with a clear decision point before the fight (state 24, "Do you
  still demand a battle?"), a natural place for a hint.

## Thaxll'ssillyia (`SHADRA01`, shadow)

- **Where:** `AR1402`, alone.
- **Stats:** HP 184 (vanilla 160; the raise is unattributed), AC −12, APR 3, MR 60, cold
  100, level 23, XP 45,000.
- **SCS spells:** Chromatic Orb, Dispel, Haste, Greater Malison, Chaos, Breach ×2, Death
  Spell, Protection from Magical Weapons, Dragon Stoneskin; shadows (`SPIN687`) on self.
- **Breath:** `SPIN893`, level drain without damage: opcode 216 with 2 levels behind a
  breath save, plus a second opcode 216 with 4 levels and **no save bits** (to verify; by
  this repo's rule no save is rolled).
- **Dialogue:** one line, then combat.

## Nizidramanii'yt (`DRAGBLAC`, black)

- **Where:** `AR2807`; the dialogue names Irenicus and the Goblet of Life.
- **Stats:** HP 200, AC −12, **APR 4**, MR 45, acid 100, fire/cold/electricity 20, level 23,
  XP 52,000.
- **SCS spells:** Magic Missile ×2, Melf's Acid Arrow ×2, Dispel, Haste, Dire Charm ×2,
  Dragon Stoneskin, an acid-arrow sequencer, insect and plant summons.
- **Breath:** `SPIN691`, 24d4 acid, save for half.
- **Dialogue:** 13 states; the party can bargain or taunt.

## Saladrex (`GORSAL`, red, Watcher's Keep)

- **Where:** `AR3018`.
- **Stats:** HP 244 (×3 = 732), AC −12, APR 3, saves 3/4/3/3/5, MR 65, fire 100, **level 26**,
  XP 64,000.
- **SCS spells:** the largest list: Magic Missile ×5, Melf's Acid Arrow ×3, Dispel ×2, Slow,
  Greater Malison, Breach ×3, Death Spell, Dragon Stoneskin ×3, Dragon Silence, Protection
  from Magical Weapons ×2, Power Word Blind, Lower Fire Resistance, Ruby Ray of Reversal ×2,
  a trigger (Improved Haste, Spell Deflection) and two sequencers.
- **Low HP:** below 50 % a Stoneskin/Spell Deflection/Dispel sequencer; below 40 %
  Protection from Magical Weapons (`gorsal.ssl:57-80`).
- **Breath:** as Firkraag's.
- **Dialogue:** 24 states of banter (Lum the Mad's machine, Carston), retreat possible.

## Watcher's Keep guardian (`FSDRAGON`, green)

- **Where:** `AR3024`; hostile from the start; guards the seal (Warrior's Skull dialogue).
- **Stats:** HP 234 (×3 = 702), AC −10, APR 3, MR 55, acid 50, level 24, XP 62,000.
- **SCS spells:** priest and mage: Unholy Blight ×2, Defensive Harmony ×2, True Sight, Heal,
  Magic Missile ×4, Melf's Acid Arrow ×4, Dispel ×2, Spell Thrust ×2, Breach ×2, Domination,
  Death Spell, Power Word Silence, Warding Whip, Power Word Stun, Dragon Stoneskin ×3,
  Insect Plague, plant summons and two sequencers.
- **Breath:** `DRGRBRHT`, 24d6 poison, save for half.
- **Fight shape:** Stoneskin and Protection from Magic Energy at the start, Heal below 60 %,
  Protection from Magical Weapons below 40 %.

## Open points

- Whether Conster fights beside Firkraag.
- Thaxll'ssillyia's second level drain without save bits: intended, or a bug to report.
- The Shadow dragon's HP raise from 160 to 184.
