# Changelog

## v0.8.23 — 2026-12-30

- **Choose Your Run (component 370)** now opens on the actual New Game or Import action in the default and SoD-style EET menus, LeUI, Infinity UI++ and Dragonspear UI++. Opening a submenu leaves the choice for the next click. Multiplayer New Game uses the same picker.
- Gold, Silver and Custom carry the chosen difficulty through character creation. The game uses the menu's own Venture Forth or multiplayer Done action automatically. A UI that reaches the difficulty screen without a choice still offers the picker there.
- Fixed a first-frame skin error in Infinity UI++ on EET and a voice list sorting error when importing a character.
- Load, Continue, character pre-generation and returning to the start screen after abandoning character creation clear the previous choice.

## v0.8.22 — 2026-12-29

- **Run Modes & Certificate Modal UI layout fix (`370`, `CBRRUN.menu`, `CBRRUN.lua`, `CBRCRT.menu`, `CBRCRT.lua`):**
  - Rebuilt `CBRRUN_MENU` and `CBRRUN_CUSTOM_MENU` on native `GUICREDT` (`1024×768`) with `rectangle 0` cards, native `GUIOSTCL` (`300×44`), `GUIOSTUL` (`232×44`), and `GUIOSTUR` (`238×44`) buttons, and native `ROUNDBUT` checkboxes (`frames 0/2`).
  - Rebuilt `CBRCRT_MENU` with an opaque dark panel (`fill 14 16 22 244`), `rectangle 4` outer border, inner `rectangle 0` body frame, `GUIOSTCL` (`300×44`) Close button, and nil-safe `CBRCRT.GetModalBody()`.
  - Replaced unsupported `·` (`U+00B7`) middle-dots in `CBRRUN.lua` with ASCII `|` separators so BG2:EE bitmap fonts render zero missing-glyph boxes.
  - Popped `CBRRUN_MENU` when opening `CBRRUN_CUSTOM_MENU` and restored it cleanly on `BackFromCustomMenu()` so background menu text never bleeds behind *Custom Run*.
  - Added automated `.menu` asset-size, bitmap-glyph, and menu-stack regression tests in `tests/test_run_modes_and_certificates.py`.

## v0.8.21 — 2026-12-28

- **Choose Your Run, Honestman Ironman & Run Certificates (`370`, `CBRCHM.lua`, `CBRIRN.lua`, `CBRRUN.lua`/`CBRRUN.menu`, `CBRCRT.lua`/`CBRCRT.menu`):**
  - Expands Challenge Mode to 17 official rules (11 baseline + 6 brutal) plus 4 non-downgrading optional rules (`BlockWands`, `TimeStopNoHostile`, `DungeonPursuit` default ON, `BugEmergencyConsole`) and a manual snapshot certificate export button under *EEex Options -> Challenge Mode*.
  - Adds per-save `CEBG_RunProfile` marshalling on `Player1` (plus legacy save migration), positive EN/DE *Switch to Custom Run?* confirmation modal, mid-run `Infinity_ChangeOption` guard (Difficulty/Story Mode/Max HP) with 30-tick drift check, combat cheat hotkey muting (`Ctrl+Y/R/T/Q/K/1..7`), and non-downgrading `BugEmergencyConsole` (`Ctrl+Space`/`Ctrl+J`/`Infinity_LuaConsoleInput` intervention counter).
  - Adds local Ironman backup and `<runId>.json` journal tracking (`CBRIRN.lua`): single active autosave slot with chapter-start and rolling 15-min/area backups, read-error quarantine, and rollback-safe swap/commit (best-effort within Infinity Engine's local file saves; never deletes player saves, zero penalty for non-combat crashes).
  - Adds *Choose Your Run* New Game flow (`CBRRUN.lua`) with Gold (*Chriz Challenge*) / Silver (*Adventurer's Run*) Uncharted & Classic cards, Ironman checkbox, modular *Randomized World* status line (explicit CIR default validation checking `original_template_id`, `original_choices`, `original_options`, and `original_fit_sha256`), per-run CIR disarm without altering `next.lua`, and unobtrusive *Custom Run* modal. Purely hooked via `EEex_Menu_Find` + `Get/SetItemFunction` (zero `cir.tp2` scanner conflicts).
  - Adds self-contained 1200×675 HTML (SVG crest, escaped names, zero external URLs) + JSON Run Certificate generation (`CBRCRT.lua`) for BG1, SoD, SoA, ToB (`AR6200` `StartEndBios` hook), and manual snapshots, plus *Unbroken* and *Certifiably Insane* bonus badges.
- **Live-switchable Challenge rules (`110`, `301`, `331`):**
  - **110 (`M_CBRDVG.lua`):** Gates lethal dragon vorpal strikes on `CBRCHM.IsRuleActive("LethalDragonMelee")`.
  - **301 (`emotion_hope_courage.tpa`):** Under EEex, replaces cross-spell `op321` with `op402 CBREMOEX` and emits `override/M_CBREMO.lua` gated on `EmotionNoStack`.
  - **331 (`potion_uniqueness.tpa`):** Under EEex (`genius_exempt = 1`), prepends `op402 CBRPGUNQ` on `pu_genius` drink abilities and emits `override/M_CBRPGU.lua` (exempt standalone; enforces `StrictPotions` when `CBRCHM` is installed).

## v0.8.20 — 2026-12-28

- **Expanded Challenge Mode live menu (`370`, `CBRCHM.lua`):** Expands the *Options -> EEex Options -> Challenge Mode* tab to 15 live switches (adding *Chapter XP Caps & XP Bank*, *Once-per-Spell Scribing XP*, *Store Vigilance & Fence Lock*, *Block Quick Loot in Combat*, and *Party Physical DR Cap*), adds a bilingual EN/DE `CBRCHM_TAINT_CONFIRM` modal confirming before disabling any Core Purity rule on an active pure save, and synchronizes Modpack companion modules (`CZSTL`, `CZCombatQuickLoot`, `CZSpellLearnXP`, `CBMBank`) and `CBRPhysRes` live.
- **Live EEex Gameplay & QoL toggles (`310`, `360`, `361`):**
  - **Party Physical DR Cap (`310`, `M_CBRRES.lua`):** Adds live toggle under *Gameplay* (`_G.CBR_Gameplay_Options`), immediately capping or restoring raw resistance values across portraits `0..5` even while paused, keeping 2-way sync + purity confirmation with `CBRCHM` when Challenge Mode is active while remaining independently toggleable when Challenge Mode is off.
  - **True Time Stop, Haste & Slow Clocks (`360`, `CBRTC.lua` / `M_CBRTC.lua`):** Adds live toggle under *Gameplay* (`[Gameplay] TrueTimeStop`); toggles made mid-Time-Stop defer cleanly until Time Stop ends.
  - **Personal Round Clock (`361`, `CBRRC.lua` / `M_CBRRC.lua`):** Adds live toggle under the shared *Chriz QoL* tab (`_G.CZQoL_Options`, `[Quality of Life] RoundClock`), with vertical single-column packing (`<= 8` entries/column) so *Chriz QoL* never clips multi-toggle widgets alongside *Summon Formations* or *Party Dialogue*.

## v0.8.19 — 2026-12-23

- **Wand Rebalance (`225`, `cbr_wand_rebalance`) — double-cast & wand-ability fixes:**
  - **Eliminated stray instant double-cast projectiles on all rebalanced wands:** Cleared residual ITM ability projectiles (`+0x2A` -> `1` None) on all 16 `op146`/`op148`-converted combat wands (`WAND02`, `RR#WND01`, `WAND03`, `WAND12_`, `WAND04`, `CBRWN04L`, `WAND05` ab0 & ab1, `WAND06`, `WAND07`, `MISC7N`, `WAND08`, `WAND09`, `WAND13`, `WAND14`, `WAND19`, `OHNWAND1`, plus `WAND18`), stopping wands from firing their old instant projectile immediately before the real timed spell cast.
  - **Wrapper delivery immunity fix:** Zeroed wrapper `op146`/`op148` power and resist/dispel (`power = 0`, `resist_dispel = 0`) so *Spell Deflection* (`op201`) and *Spell Turning* (`op200`) interact only with the actual cast spell instead of absorbing or reflecting the delivery wrapper back onto the caster.
  - **Wand of Frost (`WAND06`) cone fix:** Switched `WAND06` to point-targeted `op148` (`ab_target = 4`) -> `CBRWN06.SPL` (`ability_target = 4`, `proj = 250 CONECOLD`, `donor = SPWI503`, `BIT24` Mirror Image bypass), resolving the zero-damage `PointInCone` NaN bug.
  - **Monster Summoning I–IV & Lesser Paralyzation fixes:** Resolved Monster Summoning I–IV dynamically via `SPELL.IDS` (`WIZARD_MONSTER_SUMMONING_1..4` -> `SPWI309`, `SPWI407`, `SPWI504`, `SPWI610`), fixing mis-mapped `SPWI107`/`SPWI216`/`SPWI423` fallbacks; fixed `CBRWN04P.SPL` (*Lesser Wand of Paralyzation*) `op175` targeting from `EA.IDS = INANIMATE` (`p2 = 2`) to `GENERAL.IDS = HUMANOID` (`p2 = 3`).
  - **Real casting time for direct-effect bespoke wands & restored helper visuals:** Wrapped `WAND18`, `IRENBRCH`, `IRENPRCE`, `BDWAND01`, and `OHNWAND1` into timed helper `.SPL`s (`CBRW18A`/`B`, `CBRWIBR`, `CBRWIPR`, `CBRWBD1`, `CBRWOHN1`, remapping self-ref `op206`/`318`/`321`/`324`), and restored `proj = 48`/`52` visuals, `CBRWN11` Flame Strike VFX (`SPFLAST2`/`SPFLSRIN`), `BIT24` on `CBRWN05A`/`05B`/`06`, and `WAND05` Fireball/Scorcher icons.

## v0.8.18 — 2026-12-15

- **Challenge Mode combat exit locks & dungeon pursuit (`372`, `cbr_challenge_combat_locks`):** Adds standalone EEex Rule #24 enforcement across BG:EE, SoD, BG2:EE, and EET (`2.7.3.0` + `EEex v1.3.1`, no `BGSE` required):
  - **Boss Arenas:** Hard-seals verified trilogy boss exits — including `Type-1` script portals (`AR3015`, `AR3020`, `AR6110`) — from combat start until `0` living hostiles remain, preserving pre-existing `0x100` flags with a 15s (`225`-tick) anti-spam cooldown.
  - **Core Dungeons:** Seals all `Type-2` transitions (plus listed Watcher's Keep portals) for 1 full round (`90` ticks) on combat/sight/offensive contact, refreshing continuously while engaged and unlocking after 1 round of calm so unseen wings never softlock.
  - **Open Exits (Wilderness / Buildings):** Preserves Level-1 retreats without attacking, binds `LeaveArea` (`91`) / `LeaveAreaName` (`93`) for 1 round after offensive party actions (zero combat reset), and holds open exits via `CBRARN_ProjObserver` (`CProjectileBAM`) while hostile projectiles are airborne with exact live impact pruning over `m_lVertSortFlight` (36/24-tick safety ceiling).
  - **Native `0x200` Pursuit Curation:** Blocks NPC pursuit out of boss arenas and into peaceful city/camp hubs, allows native pursuit across curated interior dungeon transitions when `DungeonPursuit` is enabled, restores exact original `0x200` bits on toggle OFF / `OnGameDestroyed`, and excludes `AR0028`, `AR0406`, and SoD mass battles.
- **Challenge Mode live integration (`370`, `CBRCHM.lua`):** Synchronizes `372` (`CBRARN`) live under the master *Challenge Mode* and *Sync Arena Locks* toggles, adds the purity-safe *Dungeon Pursuit Through Doors* (`DungeonPursuit`, default ON) option, and yields `BGSE`'s `arena.lua` cleanly via `_G._cebgArenaLockOwner = "CBRARN"`.

## v0.8.17 — 2026-12-12

- **AoE & Scorcher ranged on-hit rider fix (`304`, `cbr_aoe_ranged_rider_fix`):** Isolates the AoE/Scorcher blast payload via `op146 (p2=1)` -> instant-arrival `CBR304P*.PRO` (`speed=255`, cleared travel BAM/WAV, or native `SCORCHER` `109`) subspell (`CBR304*.SPL`, remapped `op318`/`321`/`324` self-guards) on `AROW06`, `FRAG01`, `SECRET03`, `FRAGSAP`, `FLAM01`, `SECRET04`, `BOLT07`, `BULL07`, `SORB`, and `KUOBOLT3` so shooter `op249` riders (such as Assassin *Poison Weapon*) apply only to the primary hit target instead of broadcasting across the AoE/Scorcher path. Supports BG:EE, SoD, BG2:EE, EET, and IWD:EE without EEex.
- **Challenge Mode `AROW06` Option A & scarcity (`371`, `cbr_challenge_arrows_scarcity`):** Converts *Arrows of Detonation* (`AROW06.ITM`) to a non-magical shaft (`ench = 0`, `BIT6` `0x40` cleared), single-target flaming arrow projectile (`4`), normal attack roll (`thac0 = 0`, `1d6` missile), and hit-only `op146 (p2=1)` -> `CBRAR06.SPL` (12-ft / 192 px instant-impact blast `CBRAR06.PRO`, `3d6` fire, Power `3` blocked by *Minor Globe*, Save vs. Breath for half, Mirror Image bypass, plus `DWTROLFI` check). Restores scarce *Arrows of Detonation* availability (`RIBALD:2`, `25SPELL:2`, enemy archers `<= 3` `0x02`, `BG0511`/`AR0511`/`BD5200 <= 2`, and `AROW06*2` ~2% jackpots in `RNDMAGIC.2DA`).

## v0.8.16 — 2026-12-09

- **Challenge Mode (`370`, `CBRCHM.lua`):** Eliminated idle `15 Hz` enemy line-of-sight scans and redundant global/table writes (0 idle area LOS scans/sec when no active *Skull Traps* or *Wish* trackers exist), pre-parsed `[ENEMY]` once, cached per-tick combat status, skipped empty `ListsResolved` memorization sweeps, skipped unchanged INI writes on `EEex_Options` tab close, and restored/sorted `CBRCHM_Tab` labels across `L_en_US` translation reloads.
- **Ambient Spell Readiness (`121`, `M_CBRRDY.lua`):** Pre-compiled `"See([PC])"` once via `EEex_Trigger_ParseConditionalString` + `EEex_Trigger_EvalScriptFileConditionalAsAIBase` instead of re-parsing BAF strings on every tick.

## v0.8.15 — 2026-12-04

- Challenge Mode Wave 1 (`370`, `371`, `221`, `225`, `226`, `227`, `228`, `229`):
  - **EEex Challenge Mode runtime (`370`, `cbr_challenge_mode_runtime`):** Adds `CBRCHM.lua` / `M_CBRCHM.lua` with a live-toggleable `Options -> EEex Options -> Challenge Mode` tab and run-purity tracking (`CBR_CHM_PURE`). Enforces rogue snare/trap limits, Skull Trap caps (2 in combat / 1 out of combat), Wish multi-cast & Time Stop chain limits (plus optional 2e RAW no-hostile Time Stop rule), in-combat party reform lock, arena lock synchronization, and live-toggleable Ascension Balthazar persuasion/peaceful-exit gating (`CBR_CHM_NO_BALTH_ALLY` in `BALTH.DLG`).
  - **Challenge Mode arrow scarcity (`371`, `cbr_challenge_arrows_scarcity`):** Removes *Arrows of Detonation* (`AROW06`) from stores, replaces area container entries with `AROW08`, marks enemy `CRE` copies `0x0a` (undroppable/unstealable), and converts `RNDMAGIC.2DA` jackpots to `AROW07*2`. Removes `AROW07` (*Arrows of Dispelling*) from general shops and sets curated finite stocks (`HIGHHEDG: 2`, `STO0703: 4`, `BDSORCSC: 3`, `SHOP05: 5`, `RIBALD: 5`, `UDDROW25: 4`, `25SPELL: 5`), caps enemy archer first stacks (`<= 2`, `UNSTEALABLE`), and caps area containers (`BG0511: 5`, `BG0111: 6`, `BG0304: 4`, `BD1010: 3`, `BD7200: 5`, `AR1516: 8`, `AR3016: 8`, others `<= 5`).
  - **Improved Haste gaps closed (`221`, `cbr_wish_and_items_improved_haste`):** Routes *Ring of Gaxx* (`RING39` -> `CBRIHG`, 10s), *Amulet of Cheetah Speed*, *Improved Cloak of Protection*, and *Darkfire/Tansheron's Bow* (`AMUL26`, `CLCK31`, `BOW20`, `BOW21` -> `CBRIHS`, 138s), plus `BRAC16` if `220` was skipped, to self-only non-doubling `+1 APR` haste helpers, converts *Wish* Improved Haste (`SPWISH36`/`37`/`40`) to non-doubling `+1 APR`, and synchronizes mutual `op206` non-stacking guards across all Haste/Improved Haste aliases.
  - **Wand Rebalance (`225`, `cbr_wand_rebalance`):** Gives wands real spell casting speed & aura cooldown (`op146`/`op148` `p2=0`), finite 1–5 charges with `depletion = 1` (vanishes when empty), tiered *Monster Summoning I–IV* and *Lesser/Greater Paralyzation*, `5d6` *Wand of Fire* Fireball with zero flat bonus and Save vs. Breath for half, fixes `IRENBRCH`/`IRENPRCE` (`depletion = 1`), removes store recharging (`inf = 0`, `stock <= 1`, plus EEex `CBRWND.lua`), and applies tiered `STO`/`ARE`/`CRE`/`CIR` `fl*t*.bcs` scarcity while preserving whitelisted quest items, rods, kits, and bard flutes.
  - **Magic Protection potions & scroll (`226`, `cbr_magic_potions_and_scrolls`):** Changes `POTN33` (*Potion of Magic Blocking*) to cast *Minor Globe of Invulnerability* (`SPWI406`), `POTN34` (*Potion of Magic Protection*) to a non-additive 50% Magic Resistance floor, and `POTN35` (*Potion of Magic Shielding*) to `+5` all Saving Throws (keeping 50% resist); removes `SCRL07` (*Protection from Magic*) in Phase 1 from stores, chests, gifts (`BENTAN`/`HAFIZ` -> `POTN33`), and `fl*t*.bcs`, marking combat NPC copies `0x0a` (`UNDROPPABLE`).
  - **Protection from Undead (`227`, `cbr_protection_from_undead`):** Replaces blanket undead invisibility on `SCRL09` with 3-stage Hit Dice scaling (`<= 6 HD` completely ignored via native `op100` + EEex `CBRPU403`; `7–10 HD` actively fight with `+6 AC`, `+4` saves, 40% DR, Level Drain immunity; `11+ HD` reduced to `+2 AC`, `+2` saves, 15% DR, no concealment or Level Drain immunity) and limits availability (`1` in BG1, `3` in BG2/ToB).
  - **Slayer & Ascension Ravager rebalance (`228`, `cbr_slayer_ravager_rebalance`):** Sets `FINSLAY4.ITM` to 60% MR while keeping +250 Max HP, 5 HP/s regen, and 50% physical DR; smooths `FINSLAY3` (50% MR, 30% PR) and `FINSLAY2` (40% MR, 15% PR); replaces fire-resistable burn on `SPIN823` & `SLAYER2`/`3`/`4` with an unresistable raw-HP burn curve; fixes Ascension `4x op321` and `FINB*` `target=1 -> 2` bugs; and applies 30s *Essence Burnout* (`CBRSLYBO.SPL`) on `SPIN718` & `SPIN667` (never `SPINHUMR`).
  - **Grenade potions & instant blast rings/necklaces (`229`, `cbr_grenade_potions_and_blast_items`):**
    - Sets Speed Factor 2 on `POTN13` (*Oil of Fiery Burning*, 3d6 fire, power 2, Save vs. Breath for half), `POTN26` (*Potion of Explosions*, 4d6 fire, power 3, Save vs. Spell for half), and `POTN27` (*Potion of Firebreath*, 3d6 fire per Scorcher tick / 6d6 total, power 2, Save vs. Breath for half).
    - Removes infinite store stock on `POTN13`/`26`/`27` and caps shop supply (`<= 1` early BG1 `STO4905`/`STO1115`/`HIGHHEDG`, `<= 2` late BG1 `STO0703`/`STO3201`, `<= 3` elsewhere incl. SoD); keeps one `POTN13` (`qty <= 1`) in `OH3000.ARE` and swaps extra entries to `POTN08`; caps hostile CRE first stacks (`<= 1`, `UNSTEALABLE` `0x02`) and marks duplicates `0x0a`.
    - Sets Speed Factor 3, `charges = 5`, `depletion = 1`, `power = 3`, and explicit save-for-half on `RING20` (*The Victor*, 2d6 magic, Save vs. Spell) and `AMUL01`/`BDAMUL21` (*The One Gift Lost*, 6d6 fire, Save vs. Spell); sets Speed Factor 3, `power = 3`, Save vs. Breath for half on `op12` (5d6), and Save vs. Breath on `op235` knockback for `RING33` / `C0AUTT09` (*Ring of the Ram*, keeping 1/day); caps shop stock (`<= 1`, `inf = 0`) and extends `CBRWND.lua` store anti-recharge protection to `RING20`/`AMUL01`/`BDAMUL21`.

## v0.8.14 — 2026-11-30

- Fire Shield, Salamander & Elemental Transformation insect immunity (`303`, `cbr_fireshield_insect_immunity`):
  supports BG:EE, SoD, BG2:EE, EET, and IWD:EE (with or without Spell Revisions / SCS).
- Hardens *Summon Insects*, *Insect Plague*, *Creeping Doom* (`SPPR319/517/717` `A`/`B`/`D` and
  `IPDAM1`/`IPDAM2`), and *Black Dragon Insect Plague* (`SPIN689`/`SPIN689D`) to check `stat 125 >= 1`,
  `RED_FIRESHIELD`, and `BLUE_FIRESHIELD`, and to disperse active swarms mid-duration via `op326 -> CBRFSIN.SPL`.
- Extends Fire/Frost Shield and insect-swarm dispersal parity to all Fire/Frost Shields, Greater Sun (`SPCL237`),
  Balor/innate shields (`SPIN644`, `BALSHLD`, `FINBALOR`, `DW#SKRNG`), BG1/SoD `1TARSS` & `BDSALF01`, wild/summoned
  Fire & Frost Salamanders (`SALGRFIR`, `SALGRICE`, `HGSALF` incl. missing `op232 SPWI418D`, IWD `FSALRING`/`CSALRING`/
  `SALFIRE`/`SALFROS`), Elemental Princes (`ELEMIMIX`, `ELEMZAAM`, `ELEMCRYO`, `ELEMHYDR`), Avenger Fire Salamander
  (`SPCL634` / `PLYSALA`), Druid Elemental forms (`SPPR731`/`732`, `DRUFIR`, `DRUEAR`, `FIRERN`, `EARTHRN`, IWD
  `SPCL112`/`113`/`114` -> `FELEM`/`EELEM`/`WELEM`, `SPIN156`/`157`), and SCS shapeshift/prebuff variants (`DWSW*`,
  `DWSP*`, `DWWP*`, `DWWI*`, `DW#SH*`), placing shield effects before `op232` so engine self-immunity never
  suppresses them.

## v0.8.13 — 2026-11-29

- Ducal Palace Coronation (102, `cbr_ducal_palace_hostility_fix`, also available standalone as
  `CBR_DUCAL_PALACE`) fixes Belt and Liia Jannath's SCS `148` immunity typo and prevents
  instant ally-on-ally or confused friendly-fire Game Over triggers during the Coronation in
  `AR0108` / `BG0108`.
- Grants Belt and Liia real permanent immunity (`op101`, `op169`, and detectable spell states when
  present) against Confusion (`128`), Fear (`24`), and Charm (`5` / `241`) while keeping all
  other effects intact.
- Replaces `AttackedBy([GOODCUTOFF],DEFAULT)` betrayal triggers on Belt, Liia, and Sarevok
  with `[PC]` + `!StateCheck(LastAttackerOf(Myself),STATE_CONFUSED)` + a 6-second single-hit
  grace window (`CBR_DucalFF`) for one stray accidental AoE hit; a second non-confused hit
  after the grace window still triggers betrayal normally.

## v0.8.12 — 2026-11-18

- Round Clock (361, `cbr_time_jump_round_cooldowns`) counts elapsed world time during travel,
  rest, scripted jumps and the world-screen hour advance. It is also available as the standalone
  `CBR_ROUND_CLOCK` installer.
- Four personal timers now advance at each eligible creature's update speed. Spent spell and item
  aura recovers, the attack round after a completed swing can finish, a Hide in Shadows lockout
  can expire, and a contingency can become due for its next check. When Hide becomes available,
  the stock Stealth button refreshes on the first paused frame and accepts input.
- A zero-tick area or door move, loading a save, or an interrupted rest with zero elapsed ticks
  grants no recovery. The engine retains control of active casts, attacks, item transactions and
  the script timer set by `MakeUnselectable`.
- Component 361 supports BG:EE, SoD, BG2:EE, EET and IWD:EE on Windows x64 2.7.3.0 with
  EEex v1.2.0 or v1.3.1 and either LuaJIT or embedded Lua 5.2.

## v0.8.11 — 2026-11-08

- Every component now writes its chosen spells, items, kits, creatures and tables even when a
  player or another mod changed their old values, descriptions or effect layouts. Missing or
  extra old pieces no longer make the installer stop, warn about the old data, or skip the
  component.
- This applies to the Cleric of Tempus bundle; Spell Revisions and SCS adjustments; Emotion,
  Hope and combat clouds; and the installer setup. It also covers Flail of the Ages, weapon
  access, bard progression, dragon, elemental-arrow and potion changes.
- Actual requirements remain: the supported game, EEex where a component uses it, and a selected
  base component or kit where an option builds on one. Components still keep mechanics they do
  not choose to change and avoid installing the same standalone and full component twice.
- The bard progression tables (420) are copied by their exact file names, so WeiDU on a
  case-sensitive file system finds them. Windows was not affected.

## v0.8.10 — 2026-11-04

- Flail of the Ages (302) installs on BG2:EE / EET without Spell Revisions when SCS's
  "Haste and Slow effects cancel" spell tweak is in place. Before, it stopped with "BLUN14.SPL
  mixes Slow with other effects". The tweak moves each flail's Slow into a helper spell, with
  its THAC0 penalty, a refresh and a "Haste cancelled by Slow" branch; those now count as part
  of the Slow. The save still goes on the flail's own delivery, nothing is copied, and damage
  or other effects in a helper still stop the install with the reason.
- 302 finds the Haste and Slow secondary types from what the installed spells really carry
  and remove (Spell Revisions: the spells themselves; SCS: the spells they cast), so the
  flail's "Slow removes Haste" gets the Slow's save in both layouts.
- The +5 Flail of the Ages lets Potion of Haste and Haste rings (SPIN572) work as well as the
  Haste spells, with and without Spell Revisions. Its immunity to such an innate Haste is
  lifted when that spell, including the spell it casts, is pure Haste. The +5's
  HASTE_IMMUNITY spell state is removed when a Haste it allows checks that state; every
  other spell state (Slow, Hold, Web, Entangle immunities) stays.
- The Slow saving throws are unchanged: vs. Breath at -2 (+3), -4 (both +4) and -6 (+5).

## v0.8.9 — 2026-11-02

- Describe Pierce Magic (210) and Spellstrike (211) in Spell Revisions' layout. The
  spell's description now has the header (name, Level, School, Range, Duration, Casting
  Time, Area of Effect, Saving Throw), the intro, the list of protections it removes and
  the mechanic that 210 / 211 install (Pierce Magic: MR reduced by half for 5 rounds, at
  least 10 and at most 40 points; Spellstrike: 15% spell failure for 2 rounds), as every
  other Spell Revisions spell has; before, they had a short text with no header.
- Make everything that shows the old mechanic say the new one:
  - items that learn or cast the spell (Scroll of Pierce Magic, Scroll of Spellstrike) and
    still show the spell's old description get the new one; an item with its own text keeps
    it and the installer names it;
  - items that reach the payload through another spell (the Wand of Spell Striking, through
    SCS's wand spell) get a private copy of their text with only the Pierce Magic charge
    line replaced, when that line is recognizable; otherwise they keep their text and the
    installer names them;
  - spells that cast the same payload and show the old description (Artisan's Kitpack's
    monk Spellstrike) show the new one.
- Add components 212 (Pierce Magic) and 213 (Spellstrike) to the CBR_SR_ANTIMAGIC tail
  patch: texts only, for an installation that already has the changed mechanic from any
  source (the main installer, the 210 / 211 tail, a private tail). They refuse a payload
  without the mechanic. 213 keeps a Spellstrike text that already has the layout and states
  the 15%, and points scrolls and sibling spells at it.

## v0.8.8 — 2026-10-29

- Add Druid weapons (410) for BG2:EE and EET: druids and every druid kit may
  use axes and short bows and become Proficient in them; fighter/druids may
  also use long bows and specialize in all three. Higher limits set by other
  mods stay.
  - With Artisan's Kitpack it adds the class grants to the Kitpack's EEex
    weapon permissions (`C0PR#CL`); without it, it lifts the druid and
    fighter/druid restrictions from the matching items.
  - The English druid and fighter/druid descriptions name the new weapons.
- Add Alaghor of Clangeddin weapons (411) for BG2:EE and EET with Artisan's
  Kitpack and EEex: Yeslick NPC's Alaghor of Clangeddin kit trains and uses the
  cleric weapons and axes up to the fighter/cleric limits; the thief weapons its
  column allowed drop out, and pips already spent stay.
  - The engine reads a fighter/cleric's weapon limits from the fighter/cleric
    column even with a cleric kit. An EEex hook makes it read the kit's own
    column for fighter/clerics with this kit; everyone else stays native.
  - The English kit description names the axes.

## v0.8.7 — 2026-10-29

- Rename 360 to True Time Stop – fair Haste & Slow (it was Time Stop and Haste
  effect clocks). Its label `cbr_time_stop_haste_clocks` and its two Lua files
  stay the same.
- Add a standalone download of True Time Stop – fair Haste & Slow (360),
  `CBR_TRUE_TIMESTOP-v<version>-windows.zip`, for BG2:EE / EET 2.7.3.0 games with
  EEex and without BG Rebalance. It makes the same checks as 360 and installs
  the same two files, `CBRTC.lua` and its autoload `M_CBRTC.lua`, with its own
  `Setup-cbr_true_timestop.exe`.
- 360 now refuses to install while the standalone package is installed, and
  the package refuses while 360 is installed, so the correction is never
  installed twice.

## v0.8.6 — 2026-10-28

- Add Time Stop and Haste effect clocks (360), an EEex component for BG2:EE /
  EET 2.7.3.0 (64-bit). In a Time Stop the frozen creatures' spell and item
  durations, delayed effects, poison, disease, regeneration and repeated
  effects wait and continue afterwards; the caster and Time-Stop-immune
  creatures are unchanged. Haste and Slow no longer speed up or slow down
  regeneration, poison, disease and repeated effects; actions, attacks and
  movement stay hasted or slowed.
  - It switches itself on at every game start, with no console, and stays on
    across loads. Saved games contain nothing of it.
  - Before its first change it checks EEex, the executable and its eight code
    locations; on anything unexpected the game stays native and only
    InfinityLoader's log says why, never the game. The installer refuses
    every executable but the 2.7.3.0 build Steam and GOG ship.
  - Install it before a playthrough; adding or removing it during one is not
    supported. Saving, dispel, cure and death during a stop are not covered
    yet.

- The package scripts write the `.sha256` files with LF line endings on every
  system, so `sha256sum -c` accepts them. The published files of v0.8.1 to
  v0.8.5 end in CRLF and stay as they are; remove the carriage return before
  checking one, for example `tr -d '\r' < FILE.sha256 | sha256sum -c`.

## v0.8.5 — 2026-10-25

- Add Chris Revisions (340): Christopher's spell balance changes in one
  component, with or without Spell Revisions.
  - Aid grants 1d8 hit points +1 per caster level (maximum +10) for one turn
    per level and no longer gives +1 to attack rolls, damage and saving throws.
    Casting it again replaces the bonus. Exact copies, such as Bardic Wonders'
    Troubadour Aid, change with it.
  - Luck and its exact copies last 15 rounds; the bonuses are unchanged.
  - Bless lasts 30 seconds + 1 round per caster level (36 to 150 seconds,
    the maximum from level 20) instead of a fixed duration. Exact copies and
    SCS's instant prebuff copy change with it. Spell Revisions' druid
    exclusion is removed, so druids and rangers can cast Bless again.
  - Chaotic Commands: only Spell Revisions' druid exclusion is removed, so
    druids can cast it again at spell level 5.
  - Prayer and Recitation no longer stack: on each creature, Recitation's
    bonus or penalty replaces Prayer's of the same kind and blocks it while it
    lasts. Bless and Chant are unchanged.
  - A part whose spells are missing is skipped; a part that cannot be changed
    safely is left unchanged with a warning. Descriptions and scrolls say so.

## v0.8.4 — 2026-10-23

- Bracers of Blinding Strike (220) now keep other mods' changes to the bracers
  and to SR's Improved Haste: equipped bonuses, extra abilities, reordered or
  extra effects, level-scaled, reordered or longer SR Improved Haste and casting
  features. The SR copy lasts as long as the bracers' own activation (20 seconds
  on the stock item) and keeps the activation's chance, saving throw and power.
  Changes a self-only copy cannot represent stop the installation with a
  message instead of producing a different spell.
- Bracers of Blinding Strike (220) and SR's Haste or Improved Haste no longer
  stack when the spell is cast first. The bracers' guard now sits before the
  spell's own protection, behind which the engine ignores it; a repeat run
  moves a guard that an earlier version left there. Found in the BG2:EE
  2.7.3.0 lab.
- Elemental arrows (130) change only each arrow's bow-fired hit and find its
  elemental damage by what it does. Other damage types, helper effects, other
  abilities such as activations, reordered abilities and effects from other
  mods are kept. An arrow without that damage on its bow-fired hit is left
  unchanged with a warning; two such damage effects in one ability stop the
  installation. If another ability or the equipped effects share that damage
  record, the bow-fired hit gets its own copy, so the other ability keeps its
  damage. Descriptions change only the clauses for that damage, its save and
  the removed bonuses, in the male and female text; other riders and claims
  keep their wording.
- Emotion, Courage / Emotion, Hope (301) accept other casting times, ranges,
  schools and several level headers, also headers that share or overlap effect
  records. Their descriptions state the spell's own school, level, range and
  casting time; unchanged spells keep the old text.
- Tempus weapon training (400) completes every level header that carries
  Artisan's axe grant, wherever its effects sit, and keeps longsword or
  crossbow grants that are already there.
- Holy Power (401–403) keeps the first five Holy Power grants in any row of the
  kit table, so Artisan's Kitpack and other table layouts work; other grants in
  the table stay as they are.
- Chaos of Battle (404) builds its tides from any number of donor tiers and
  keeps other mods' visuals, sounds and markers; each tier's strength follows
  its minimum level as before. A new tide clears the previous one from every
  recipient, also when the donor has other self-removers.
- Combat cloud forms (320) change only resistances of 100% or more, to 75%.
  Lower values from other mods, including vulnerabilities, stay as they are;
  forms without regeneration or with fewer resistances are supported. The
  English genie description changes only when the worn genie form ends up at
  75% on all its resistances, with poison immunity; otherwise it is kept with a
  warning.
- Party physical resistance (310): short immunity windows keep 100%. While one
  timed effect grants full immunity to a damage type on its own, such as SCS's
  Divine Protection and Greater Divine Protection, that type is not capped. The
  exception lasts exactly as long as the effect. Stacked bonuses, equipment,
  passives and forms stay capped at 90%. Party and enemies now get the same
  Divine Protection, and its description is accurate again.

## v0.8.3 — 2026-10-14

- Add potion uniqueness (330, or 331 where Potions of Genius still stack): each
  temporary potion type works once at a time on its drinker; different types
  still combine. Potions with a temporary maximum hit point bonus (Heroism,
  Power) keep the first dose until it expires; other types restart their normal
  duration instead of stacking. Healing, cures, permanent and quest effects are
  unchanged. Potions are recognised by their effects, so SCS copies and other
  mods' potions are included; a potion whose repeat cannot be blocked cleanly
  is named during installation and left as it is.
- Add the Heroism family (332): Heroism, Greater Heroism (Bardic Wonders), their
  copies and the Potion of Heroism do not combine. The first one active on a
  creature wins, with no refresh or upgrade. Song of Heroism, Aid and the Potion
  of Power stay separate. Greater Heroism's description now says so.

## v0.8.2 — 2026-10-13

- Make Flail of the Ages (302) tolerate multiple melee abilities, multiple Slow
  effects, reordered/shared effect records, and extra effects from other mods.
  Keep their damage, proc chances, duration and unrelated abilities unchanged.
- Support single-target Slow-only SPL/EFF helpers without copying or changing
  the shared spell: save the item's delivery instead, preserving spell-specific
  immunities and refresh behavior. A mixed/area helper needs a specific adapter;
  it is not silently given a save against its unrelated damage too.
- Different description wording no longer blocks the component. Update known
  Slow lines or append a concise rule note without replacing shared TLK entries.
- Keep unrelated secondary-type dispels on non-SR installs; inspect actual Haste
  payloads and referenced effect slices when checking +5 Free Action.
- Real innate Haste spells keep working with the +5, as in v0.8.1: their
  fatigue, glow/sound, Slow-cancelling and self-guard records count as Haste.
  A Haste spell with other effects keeps the immunity, and the installer says why.

## v0.8.1 — 2026-10-07

- Add EET elemental arrows (130): acid deals 1d3; cold and fire deal 1d2.
  Remove the fire arrows' +2 attack/physical-damage bonuses. Preserve their
  original saving throws, SCS troll helpers and unrelated properties. Other
  special arrows are unchanged. This adapts SCS's BG2-strength rule for EET.
- Add Bracers of Blinding Strike compatibility (220): their once-per-day,
  self-only, 20-second activation uses Spell Revisions' +1 APR Improved Haste
  instead of native double APR. Retain reciprocal Haste exclusions and the
  installed Tempus bridge. Requires SR's main component.
- Add party physical resistance (310): values above 80% count at half strength,
  with a 90% maximum. Applies separately to the four physical damage types,
  to party members only. Requires EEex; the proposed 95% alternative is deferred.
- Add combat cloud forms (320): cloud-granted damage immunity becomes 75%
  resistance. Preserve regeneration, duration, poison immunity, AI and quest
  protections. Includes SR/SCS genies, known EE/SoD clouds, Ascension's combat
  Bodhi form and SCS tactical vampire mist. Scripted death escapes are unchanged.
- Add SR Hardiness choices: 200 restores 40% physical resistance only
  (recommended); 201 offers 30% instead; optional 202 adds SR's extra 20%
  elemental/magic-damage resistances. Both ordinary and Wish Hardiness change.
  Requires SR Revised Warrior HLAs (65).

- Add component 210: Pierce Magic halves current MR with a 10-40 percentage-point
  reduction, zero floor and upward rounding, for five rounds. Recasts renew the
  existing amount instead of compounding it. It combines with Lower Resistance.
  Requires EEex for the impact calculation and native-effect refresh.
- Add component 211: Spellstrike's guaranteed/50% failure stages become 15% for
  two rounds, refreshing without self-stacking. Does not require EEex.
- Resolve actual SR/SCS payloads and preserve protection stripping, Spell Shield
  wrappers and invisible targeting. Correct descriptions without shared-TLK edits.
- Provide independent Hardiness and anti-magic tail packages for existing
  installations. Preserve shared game text by assigning resource-local descriptions.
- Add real-WeiDU install/rollback/uninstall checks and EEex runtime-model tests.
  These are automated checks, not a new in-engine combat playtest. No saves
  are changed by these components, and already-active effects are not rewritten.

See [release notes](docs/release-notes/v0.8.1.md). The earlier 0.8.0/0.8.1
development snapshots were not separate public releases.

## v0.7.1 — 2026-09-30

- Fix Apex Dragons (110) failing to install when SCS uses its GLOBAL-based
  difficulty controls. It now follows the actual installed GLOBAL or INI checks.
- Keep the same five dragons, lethal-attack chances, difficulty thresholds and
  removal behaviour. SCS's original combat scripts remain unchanged behind our
  added blocks; this is not a replacement of the dragon AI.
- Both difficulty systems now have real-WeiDU regressions that run without private
  game captures. An optional captured-stack test also verifies installation and
  exact uninstall against the actual CEBG failure's resources in a disposable game.

See [release notes](docs/release-notes/v0.7.1.md). This fixes the mod installer;
it does not automatically repair an already-stopped CEBG installation or edit saves.

## v0.7.0 — 2026-09-29

- Add component 302: Flail of the Ages' on-hit Slow allows a save vs. breath at
  -2 for +3, -4 for either +4 version and -6 for +5. Slow's associated feedback
  and Spell Revisions Haste removal use the same save; damage stays unchanged.
- The +5 version retains protection from harmful movement effects but permits
  Haste and Improved Haste. This does not change other Free Action sources.
- Update the affected item descriptions locally, preserving shared game text.
  Install after spell/item overhauls and description changes. Unknown structures
  or descriptions are rejected rather than silently overwritten.

Thirteen focused real-WeiDU tests pass, including SR/non-SR and captured vanilla
and CEBG resources, preservation, repeated application and exact uninstall.
In-game testing will be part of the next combined CEBG install; no live game or
save was modified. All v0.6.0 components retain their existing behavior.

See [release notes](docs/release-notes/v0.7.0.md).

## v0.6.0 — 2026-09-26

- Add component 301: Emotion, Courage and Emotion, Hope are mutually exclusive on each
  creature. The last beneficial Emotion applied wins; recasting the same spell refreshes
  it. This also repairs the installed Courage defect that let it stack with itself.
- IWDification- or SCS-supplied spells are rebuilt in place, keeping their slots,
  presentation, scroll placement and SCS detectable-spell markers. Fear and Symbol,
  Hopelessness remove their matching benefit in their own save/MR domain; Emotion,
  Hopelessness keeps its unconditional Hope removal.
- Without either spell pack, 301 adds both spells in dynamic level-four slots with the
  original IWDEE icons and animation, character-sheet status entries, and point-target
  learn-scrolls stocked wherever Enchanted Weapon / Emotion, Hopelessness scrolls are sold.
- Install 301 after IWDification, SCS, Spell Revisions and other spell, scroll or store
  overhauls. It overwrites the effective Courage/Hope mechanics and English descriptions;
  a later spell mod can overwrite it again.

Validation: 369 automated tests pass; 26 capture-gated dragon tests skip on a fresh
clone. The 44 component-301 tests cover standalone, mixed-provider, provider-only,
reinstall and uninstall paths. A disposable standalone install confirmed real spell
delivery, stat changes and Hope/Courage replacement. The standalone status-list retest
and a live check on IWDification-supplied spells are not separately recorded; the user
approved this release based on earlier in-game testing, with any issue fixed in a follow-up.
All v0.5.0 components are unchanged.

See [release notes](docs/release-notes/v0.6.0.md).

## v0.5.0 — 2026-09-20

- Add component 420: shared EEex provider for native per-kit bard spell progression,
  with a registry and installer API for independent kit adapters.
- Add component 421: Bard/Jester use IWD progression through spell level 7;
  Blade/Skald use the original BG progression through spell level 6.
- Support Bardic Wonders component 3010 for its custom kit policy and descriptions,
  including optional Darkbloom. Preserve existing slot modifiers, caster levels,
  innate/HLA access and the shared CDTweaks table.
- Check actual EEex capabilities and a unique native hook signature. Accept the
  verified BG2EE/EET and IWDEE 2.7.3 layouts without a fixed file-offset/version gate.
- Record the user's successful BG2EE/EET check and focused offline installer/runtime
  checks. IWDEE in-game verification remains pending. Existing saved spellbooks use
  normal level-up calculations; no automatic migration is included.

See [release notes](docs/release-notes/v0.5.0.md) for installation and compatibility.

## v0.4.0 — 2026-09-16

- Add optional component 110: EEex + SCS Apex Dragons lethal melee attacks for five
  explicitly identified encounters. At SCS Dragon Hardcore/Insane, Firkraag uses
  15% / death save -4, Nizidramanii'yt and Saladrex 10% / -2, and Thaxll'ssillyia
  and the Watcher's Keep guardian 5% / -2. Game-slider fallback is Hard/Insane.
  A failed save can cause permanent death; normal resurrection cannot restore a
  chunked companion. Native gore/anti-chunking settings and plot minimum HP remain
  respected. This physical rider bypasses Death Ward and physical resistance.
- Add independent optional component 111: 18-second wing-buffet cooldown for the
  same five identities, at all SCS difficulty settings. No EEex required for 111.
- Preserve unrelated users of shared encounter scripts, dynamically resolve spell
  IDs, reject unsupported input shapes, and make repeated application byte-stable.
- Retain every v0.3.2 Tempus, SCS and ambient/urgent-readiness fix.
- Include the Windows setup executable and its WeiDU license in the release ZIP.

Native combat and existing-save acceptance remain pending. On 2026-09-16 the user
approved shipping these implemented optional candidates before the combined CEBG
installation test; the former standalone combat-before-release gate is superseded.
No automatic existing-game or save migration is included.

## v0.3.2 — 2026-09-07

- Fix component 401 on installations without Spell Revisions when Improved Haste
  delegates its doubling effect through opcode 146. Validate every child header,
  preserve both spells, and reject unsafe or ambiguous delivery.
- Recognize the existing non-SR Divine Power cleanup prefix and upgrade it to the
  Tempus cleanup while preserving its self-refresh and unrelated effects.
- Retain direct SR/additive and non-SR/doubling support, including opcode 317.
  SCS and Spell Revisions are optional for the Holy Power component family.
- Add captured base-game and SCS/no-SR regression fixtures, graph validation,
  override/KEY lookup, byte-exact rollback, and repeat-application coverage.

Validation: 281 automated tests pass with WeiDU 24900. Full installation tests use
captured resources in disposable synthetic games; live playthrough acceptance and
collection installation recovery remain separate.

## v0.3.1 — 2026-09-04

- Accept Artisan's legitimate `AP_C0PR#CL` grants in ordinary Tempus CLAB cells,
  preserving those grants while capping the late Holy Power uses.
