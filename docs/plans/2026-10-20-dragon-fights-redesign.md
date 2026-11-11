# Dragon fights redesign

Started 2026-10-20 with Christopher. **Design in progress; nothing implemented.** This
document builds on the [September decisions](2026-09-06-dragons-design-update.md), which
stay valid where it does not change them. Implementation starts per dragon only after
Christopher signs it off.

## Ground rules

Christopher's boss-design rules (2026-10-18, recorded for Ascension in the script engine
plan, `chriz-bg-script-engine` `docs/plans/2026-10-14-combat-intent-on-scs.md`, item 9)
apply to the dragons:

- No hidden rule changes: an ability named like a real spell follows that spell's rules.
- A boss that needs more gets its own ability, with its own name, a description (damage,
  save, what helps) and its own look.
- Strength comes from visible means: caster level, more spells, faster casting, clever
  use, teamwork.
- Especially hard abilities are announced a round ahead and can be countered (distance,
  a specific protection, interruption).
- Hints let players prepare.

## The problem (Christopher, 2026-10-20)

- Players who know SCS well find that dragons lack punch next to SCS's hardest fights, such
  as an SCS lich with its summons. Even in vanilla they were optional, atmospheric foes
  rather than real threats.
- At SCS's highest settings the fight is routine: buff everything, breach the Stoneskin,
  kill. A melee character under Protection from Magical Weapons or a similar protection is
  out of the dragon's reach, and a party prepared for fire is immune to a red dragon's
  breath. Preparation should help; it should not make the dragon harmless.
- Target: a cool, tense, dangerous fight, not necessarily the strongest in the game.
  Firkraag should challenge a party about to leave for the Underdark or Spellhold late in
  chapter 3, or even one with the Underdark behind it. Christopher's picture is D&D 5e,
  where an ancient dragon can nearly wipe a party with one breath; the dragons need not
  copy that literally.

## Decisions (2026-10-20)

1. **Don't wait for the script engine.** Now: the design per dragon and the content that
   does not depend on the engine (named and described abilities, numbers, escorts, hints,
   small announce-then-strike sequences at the top of the dragon scripts). Later, with the
   engine: behaviour (timing, phases, target choice, dodging, coordination with escorts).
   Requirements go into the script engine repo only after agreeing them with Christopher.
2. **Lethal bite (component 110): same mechanics, made visible (option B).**
   - Chances, saves and the permanent-death result stay: Firkraag 15 % with save vs. death
     at −4; Nizidramanii'yt and Saladrex 10 % at −2; Thaxll'ssillyia and the Watcher's
     Keep guardian 5 % at −2.
   - Visible: a name, a description, text when it triggers, a hint before the fight.
   - Counters: the save; weapon immunity such as Protection from Magical Weapons, which
     stops the hit and with it the bite; fitting items, which improve the save against
     exactly this ability by 2 to 5 depending on the item. Items are found by what they do,
     not by file name, so other mods' items count too. Death Ward, Stoneskin and death
     immunity still don't help.
3. **Scope:** the five dragons of the first pass: Firkraag, Thaxll'ssillyia,
   Nizidramanii'yt, Saladrex and the Watcher's Keep guardian. Adalon and the ToB dragons
   (with Ascension) come later.
4. **Balance target: Insane, for challenge runners.** The dragon changes belong to
   Challenge Mode. Lower settings may use them but are not balanced for. Christopher plays
   the game on Insane (never Legacy of Bhaal) with every SCS setting at its highest. Our
   dragons should override SCS's difficulty-dependent dragon changes instead of following
   SCS's tiers: SCS will be replaced later, and this mod may get its own creature changes
   and difficulty steps. How exactly is an open question below.
5. **Loot and XP stay unchanged.**
6. **No deadline.** Christopher: "Es ist fertig, wenn es fertig ist."

## Findings that shape the decisions

- **What the EEex effect menu shows** (LShift-hover over a creature; `B3EffMen.lua`, read
  in EEex v1.2.0 in Christopher's game, to recheck on v1.3.1): the name and icon of each
  spell affecting the creature, taken from the effect's source SPL (`genericName` and the
  ability icon). It skips effects with timing mode 9 and spells without an icon, and it
  shows no description. Today's 110 profile spells have no name, no icon and a timing-9
  rider, so they never appear. The description therefore needs another channel, such as
  the journal, the combat log or a hint before the fight.
- **A save bonus against exactly this ability** cannot be an ordinary save bonus, which
  would help against every death save. Candidates: roll the save in the existing EEex
  callback with the item bonus added, which also lets the game say when a bite was
  resisted, or a native route still to be researched.
- **SCS's tiers** ([today's fights](../../research/2026-10-20-dragon-fights-today.md)):
  `dw#innat` from Tactical (3) up; `dw#drahp` sets max HP to 300 % from Hardcore (4) up and
  refreshes itself; Insane (5), the top dragon step, adds the breath accelerator.
  Christopher's game runs dragons at Insane. Research 05's mapping (Hardcore = 5) was
  wrong, and so is the README's claim that 110 activates at Hardcore: today it activates
  only at SCS dragon Insane, or at game Hard/Insane when SCS follows the slider. Setting our
  own numbers over SCS's means absolute values that survive `dw#drahp`'s refresh. SCS's
  combat AI keeps its tier behaviour until the engine replaces it.
- **SCS already lowers fire resistance:** Firkraag and Saladrex open with "Lower Fire
  Resistance", −50 for 6 rounds in an area, negated by a save vs. spell at −3. High-level
  characters often save, and resistance stacked above 150 % stays immune.

## Ideas under discussion

From Christopher's voice message (2026-10-20) and the proposals answering it. None is
decided. Each would follow the ground rules: own name, description and look.

1. **Resistance-eroding aura,** per dragon and element: near Firkraag, fire resistance
   drops by 10 per round (or every second round), down to −50. Immunity becomes a clock
   instead of a wall. Counter: distance. Open: does the loss recover outside the aura? It
   would be the steady, stronger form of SCS's existing Lower Fire Resistance; replace that
   spell or keep both.
2. **A breath that still matters against immunity:** part of the damage is not the
   element; or the breath burns away elemental protection spells (items stay); or only
   through the aura (1). More raw breath damage is debatable; it is already high.
3. **Scales instead of more Stoneskin:** permanent physical resistance against most damage
   types, thickest on the oldest dragons. Needs a visible counter so the fight does not
   just get longer, for example acid or blunt weapons weakening the scales.
4. **Announced great breath** (proposal for Christopher's 5e picture): the dragon visibly
   draws breath; a round later comes a devastating breath. Distance, spreading out or a
   protection save the party; ignoring the warning nearly wipes it.
5. **Signature spells:** some dragons, not all, cast certain spells often. No endless
   dispels and no overpowered spell lists.

**Later:**
- **Wing buffet:** Christopher finds even the 18-second spacing (component 111) too
  frequent; his target is about once per fight. To discuss later.
- **Randomiser hoards:** with Randomiser, a dragon hoard may hold about five items, three
  of them strong. A Randomiser topic for later that must work with this mod; loot without
  Randomiser stays unchanged.

## Open questions

- Which ideas Firkraag gets as the template.
- Which items count as fitting, and how much each gives.
- Show a bite that the save resisted, or only the kill?
- Where the description and the hint go: journal, the dragon's dialogue, a rumour, a book
  found earlier.
- Overriding SCS in detail: active whenever installed, or tied to the game's difficulty?
  Absolute numbers versus SCS's ×3 HP.

## Dragons

One sheet and the decisions per dragon, Firkraag first as the template. What SCS does
today is in [research: the five dragon fights today](../../research/2026-10-20-dragon-fights-today.md).

### Firkraag

Pending. Notes: Conster, a level-16 mage, stands in the lair (whether he fights is
unverified); the dialogue's "Do you still demand a battle?" is a natural place for a hint.

### Thaxll'ssillyia

Pending.

### Nizidramanii'yt

Pending.

### Saladrex

Pending.

### Watcher's Keep guardian

Pending.

## Requirements for the script engine

Collected here first and agreed with Christopher before anything goes into the script
engine repo.

- Draft: Rebalance's dragon blocks sit at the top of the dragon scripts, above the engine
  hook, and keep running while the engine drives a dragon.
