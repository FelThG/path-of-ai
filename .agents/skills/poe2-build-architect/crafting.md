# PoE 2 Crafting & Base Selection Playbook (Zero-Hallucination)

Read this guide whenever the user asks to **craft, modify, price-check a crafted item, remove/swap a modifier, or buy a crafting base**. Always fetch **live currency prices** via `poe2_economy_overview` (`Currency`, `Ritual`, `Essences`, `Abyss`, `Verisium`) before quoting costs.

## 1. Mandatory Pre-Click Safety Warnings

**NEVER tell the user to click a crafting currency without stating first:**
1. **Whether it can remove/replace an existing modifier** (destructive vs additive-only).
2. **Which Omen (if any) restricts which side (`Prefix`/`Suffix`/`Desecrated`) is affected.**
3. **Live cost vs expected value** (compare against buying a finished or pre-fractured base on Trade2).

| Currency / Action | Effect | Safe on Existing Mods? |
| :--- | :--- | :--- |
| **`Exalted Orb` / `Greater` / `Perfect`** | Adds 1 mod (`Greater`/`Perfect` raise **min tier only**, NOT mod type!) | ✅ **Additive only** (zero risk) |
| **`Omen of Dextral/Sinistral Exaltation`** | Forces next Exalt onto `Suffix` / `Prefix` *(skip buying if the other side is already `3/3` full!)* | ✅ **Additive only** |
| **`Omen of Greater Exaltation`** | Next Exalt adds **2 mods** at once | ✅ **Additive only** |
| **`Omen of Dextral/Sinistral Necromancy` + `Bone`** | Forces **`Desecrated`** mod onto `Suffix` / `Prefix` (**choose 1 of 3** at Well of Souls) | ✅ **Safe on open slot** |
| **`Greater` / `Perfect Essence`** | **Guarantees mod type**, **removes 1 random mod** | ⚠️ **DESTRUCTIVE** — warn & pair with `Dextral/Sinistral Crystallisation` if needed |
| **`Verisium Alloy` / `Runic Alloy` / `Liquid Verisium`** | Applies crafted `Verisium` / `Runic Ward` mod — **can replace/remove an existing mod!** | ⚠️ **DESTRUCTIVE** — always warn before clicking! |
| **`Orb of Annulment`** | Removes 1 random non-fractured mod | ⚠️ **DESTRUCTIVE** |
| **`Omen of Light` + `Orb of Annulment`** | Removes **ONLY a `Desecrated`** mod (100% surgical; check live price — often `15+ div`!) | ⚠️ Destructive to Desecrated only |
| **`Omen of Dextral/Sinistral Annulment` + `Annul`** | Removes 1 random non-fractured **`Suffix` / `Prefix`** | ⚠️ **DESTRUCTIVE** (check live price!) |
| **`Omen of Whittling` + `Chaos Orb`** | Removes the **lowest mod-level** mod (verify exact mod levels first!) | ⚠️ **DESTRUCTIVE** |
| **`Divine Orb`** | Rerolls numeric values **inside the same tier** (never upgrades tier) | ✅ Values only |
| **`Fracturing Orb`** | Locks 1 random mod (requires **4+ mods** → `25%` chance → **EV = `4×` live price!**) | ⚠️ **Irreversible lock** |

> **Rule:** No Essence in PoE 2 upgrades an existing mod's tier in place (e.g., `T3 → T2`).

## 2. PoE 2 1.0 & League Mechanics (`Conquerors of Wraeclast`)

- **`Verisium Anvil` (`Runeforged` / `Runic Ward`):**
  - Transforms Armour/Helmet/Boots/Gloves/Shield/Focus into a **`Runeforged`** base granting **`Runic Ward`**.
  - At `ilvl >= 56`, trades a portion of base Armour/Evasion/ES for a larger **Runic Ward** pool — **always check the base's `Runic Ward` / defence values in PoB2 `Data/Bases/`** before suggesting a base change (different bases yield different Runic Ward pools!).
  - **Corrupted items CANNOT be Runeforged.**
  - `% increased Runic Ward` (`Verisium`) is a **Crafted Prefix** — keep 1 open prefix if planning to apply it!
- **`Forgemarking` / `Bloodvials` (`Varric's Reforging Bench`):**
  - Marks unwanted mods and sacrifices them to roll new **`Fractured` (`forgemarked=True`)** mods.
  - **Each item can ONLY be `Forgemarked` ONCE.**
  - Always inspect `item.forgemarked` and every mod's `flags` (`fractured`, `forgemarked`, `desecrated`, `crafted`) in Trade2 JSON before recommending a base.
- **Item-Granted Skills (`Decompose`, `Toxic Pustules`, etc.):**
  - Rare boots (`ilvl 65+`) gain **`Grants Skill: Decompose`** via the **`"of Blood"` suffix** (`Bloodvials` / `Forgemarking`), **NOT** automatically from being `Daggerfoot Shoes` or `Runeforged`.
  - **Never** assume a base grants a skill without verifying `grantedSkills` / `explicitMods` in the item JSON!
  - **Do not** advise leveling or applying **`Gemcutter's Prism` (Quality)** to **item-granted skills** (`Toxic Pustules`, `Decompose`, `Tear Through Reality`, `Parry`, `Sword Slash`) **OR tree/ascendancy-granted skills (`fromTree = true` in `Data/Skills/*.lua`**, e.g., **`Archon of Chayula`**, `Into the Breach`, `Time Freeze`, `Manifest Weapon`). Even when `Data/Skills/*.lua` defines a `qualityStats` block, they are **not** standalone Skill Gems, so `Gemcutter's Prism` cannot be clicked onto them.
- **Skill & Support Gem Audit, Safe Leveling & Paper-DPS Trap Gate (MANDATORY):**
  - **Optimal Safe Level per Active Gem (NEVER blindly say "level everything to L20"!):** Before advising **ANY** gem level-up, inspect EVERY active gem's `reqStr`/`reqDex`/`reqInt` at target levels vs the character's current `Str`/`Dex`/`Int` **and** evaluate its actual per-level scaling. Many utility/buff gems (e.g., `Eternal Rage` Lv 20 = `137 Str`, `Wind Dancer` Lv 17 = `126 Dex`, `Ghost Dance`, `Whispers of the Damned`) spike attribute requirements for marginal gains — **always state the exact safe cap level** (the highest level that fits `current_Attr`, e.g., *"keep `Eternal Rage` at Lv 14 (`<= 107 Str`)"*) and flag if leveling breaks a tight attribute margin!
  - **Support Gem Attribute/Spirit Weight:** Every active support gem adds to required `Str`/`Dex`/`Int` (typically **`+5`** for pure single-attribute supports) **AND** certain support gems reserve flat **Spirit** (`spiritReservationFlat > 0` in `Data/Skills/sup_*.lua`, e.g., `Clarity I +10`, `Precision I +10`, `Refraction I/II +10`, `Subjugation +10`, `Cannibalism I +15`, `Herbalism I +15`, `Warm Blooded +15`, `Mysticism I +15`, `Upwelling I +15`, `Vitality I +20`, `Direstrike I +20`, `Deadly Herald +20`, `Atmospheric Mana +30`, tier II = `2×`). **Always verify `new_Req <= current_Stat` AND `added_Spirit <= SpiritUnreserved`** before recommending!
  - **Sub-Skill Validation (NO False "Dead Support" Calls):** Always inspect **ALL** sub-skills in `activeSkillList` for a `socketGroup` before calling a support gem inactive (e.g., `Archon of Chayula` spawns `Chayula's Will`; `Wind Dancer` spawns `Gale Force`; `Earthrend` spawns `Buried Blade`).
  - **Lineage & Conditional Paper-DPS Trap Check (`Data/Skills/*.lua`):** PoB2 evaluates several Lineage/conditional supports optimistically by default. **ALWAYS read the exact `Data/Skills/*.lua` definition** before recommending any top PoB2 support swap:
    - **Glory / Life-spent gate:** e.g., `Zerphi's Infamy` requires `50 Glory` built from Life spent (`0` Life spent = uncastable!).
    - **Resource wipe / anti-synergy:** e.g., `Prototype Seventeen` removes **100% of Rage on Crit**, breaking `Rageforged II`.
    - **Ramp-up / conditional uptime:** e.g., `Inexorable Critical` (`+10% Crit/s` up to 10s ramp — unrealistic on fast spam skills).
    - **Self-damage / Life drain:** e.g., `Medved's Felling` (`1% Life lost per 5 Rage per cast` — compare against `NetLifeSustain` & `Life`!).
    - **`gemFamily` conflicts:** e.g., `Rigwald's Ferocity` + `Rapid Attacks II` share `gemFamily = "RapidAttacks"` (second gem silently ignored!).
    - **Culling-only inflation:** Always report **both** `CombinedDPS` and raw `TotalDPS` (without Culling) for `Bounty Hunter` / `Execute` / `Culling Strike` comparisons.
- **Passive Tree, Weapon Set, Config Parity & Augment Database Gates (MANDATORY — ZERO GUESSING):**
  - **NEVER suggest `*Boon` passive nodes** (`Vorana's Boon`, `Uhtred's Boon`, `Medved's Boon`, etc.) — they are practically unobtainable in normal gameplay (do **NOT** treat them as free tree points even when `pob2_search_tree` / `pob2_analyze_build` lists them!).
  - **Passive reachability, Phantom Points & Weapon-Set Attribute Locks:**
    - NEVER suggest a passive node from a raw `group=` lookup alone! Confirm via `pob2_search_tree(eval_mode="path")` + `TreeData/1_0/tree.lua` that: (1) every hop in `path_node_ids` connects from an **actually allocated node**, (2) it is **NOT** already allocated in another Weapon Set or equivalent `isSwitchable` slot, and (3) if `isSwitchable=true`, read the exact `options[ClassName]` label for the user's class.
    - **Phantom unspent point warning:** Never tell the user they "have 1 free passive point" solely because PoB2's `tree_points - allocated_nodes = 1` (campaign quest point counts can diverge by 1 from in-game) — verify or frame as *"para o próximo nível ou respec"*.
    - **Attribute swaps (`Int`/`Str`/`Dex` nodes):** Before telling the user to flip an attribute travel node, inspect `<WeaponSet1>` and `<WeaponSet2>` vs the `MAIN` tree in the XML! **Only suggest flipping `MAIN`-tree attribute nodes** — flipping an attribute node locked inside `WeaponSet1`/`WeaponSet2` causes in-game Weapon Set errors or only applies to one weapon set.
    - **Active Weapon Set slot verification:** Always check which Weapon Set (`Weapon 1/2` vs `Weapon 1/2 Swap`) the main skill actually uses before auditing DPS/Crit tree splits or simulating weapon upgrades!
    - Always validate charge/keystone mechanics live via `pob2_test_custom_mods` (never assume PoE 1 behavior like Power Charge = Crit Chance!).
  - **Apples-to-Apples `Configuration` & `modDB` Parity:** When comparing the user's build against a `poe.ninja` / friend build, **ALWAYS dump `configTab.input`** (`windDancerStacks`, charges, `enemyIsBoss`) **and `modDB` (`BASE` / `% INC` / `% MORE`)** side-by-side before diagnosing gaps! (e.g., `windDancerStacks = 3` vs `0` is **`1.30x MORE Evasion`**; `Mageblood` `Legacy of Jade` adds **`+2,840–2,940` flat BASE Evasion**; `Atziri's Communion` on `Eternal Rage` enables native `Low Life` without `Coward's Legacy`.)
  - **Anoint `unlockConstraint` & Full Recipe Rule (MANDATORY):** Before recommending ANY anoint, check `TreeData/1_0/tree.lua` and reject any node with `unlockConstraint` (e.g., `Oracle` / *The Unseen Path* nodes like `Relinquish Your Life`). **ALWAYS output the complete 3-emotion recipe in exact order (`tree.nodes[id].recipe`) with official PoE 2 1.0 Liquid Emotion names** (never just bare words like `Envy + Guilt + Ire`!) and live total cost via `poe2_economy_overview(category="Delirium")`:
    - `Ire` → `Diluted Liquid Ire` | `Guilt` → `Diluted Liquid Guilt` | `Greed` → `Diluted Liquid Greed`
    - `Paranoia` → `Liquid Paranoia` | `Envy` → `Liquid Envy` | `Disgust` → `Liquid Disgust` | `Despair` → `Liquid Despair`
    - `Melancholy` → `Potent Liquid Melancholy` | `Contempt` → `Potent Liquid Contempt` | `Ferocity` → `Potent Liquid Ferocity`
    - `Fear` → `Concentrated Liquid Fear` | `Suffering` → `Concentrated Liquid Suffering` | `Isolation` → `Concentrated Liquid Isolation`
  - **Augment `limitId` check (`AncientAugment`):** Before recommending ANY Rune, Soul Core, Idol, or Abyssal Eye, check `Data/ModRunes.lua` for **`limit`** and **`limitId`** across **ALL** currently equipped items (`Ulaman's Gaze`, `Tecrod's Gaze`, `Amanamu's Gaze`, `Carved Majesty`, etc. share **`limit = 1, limitId = "AncientAugment"`** — only **1** total per character!). Also check `canSocketInCorruptedSanctified` when targeting corrupted gear.
  - **Catalyst check (`CurrencyNames.lua`):** Verify exact PoE 2 catalyst names in `Data/CurrencyNames.lua` (`Reaver`, `Adaptive`, `Sibilant`, `Chayula's`, `Tul's`, `Carapace`, `Xoph's`, `Flesh`, `Esh's`, `Neural`, `Necrotic`, `Uul-Netol's`, `Skittering`). **Never** suggest PoE 1 catalysts like `Unstable Catalyst` or `Prismatic Catalyst`.
  - **PoE 2 Unique & Drop-Source Check (`Data/Uniques/*.lua`):** **NEVER** assume PoE 1 mechanics for shared-name uniques AND **NEVER** assume `poe.ninja`'s currency tab equals the in-game drop source! Always verify directly (e.g., PoE 2 **`Mageblood`** rolls **4 `Mage's Legacy` mods** such as `Legacy of Jade/Diamond/Silver/Quicksilver`; **`Omen of Light`** is grouped under `Ritual` on `poe.ninja` but drops from **Abyss** Amanamu black-cloud rares — pull rare OUT of black cloud before killing!; **`Fracturing Orb`** drops from **Cleansed** map `Immured Fury` minibosses; **`Flesh Crucible`** drops from `Atziri` / Vaal Temple).

## 3. Trade2 Queries, Stash Regex, Loot Filters & Rate Limits

- **Keep options open (mechanics strict, tastes flexible):** Flag missing sockets, skills, resists, or higher-tier alternatives objectively — let the user choose between `1S`/`2S`, craft-starter vs finished item, or budget vs endgame tier.
- **Check `2S` bases alongside `1S`/fractured starters** when shopping endgame Boots/Helmets/Body Armour for crafting, stating the price/trade-off of each option.
- **Never anchor only on `price asc`:** when pricing a strong crafted item (e.g., `6x T1`, `2S`, `Runic Ward`, `Chaos Res`, `IIR`), **ALWAYS run `price desc` too** (with `max_price` filter to exclude `99999999 div` troll listings!) to inspect true top-of-market comps.
- **Always check `item.corrupted`, `item.forgemarked`, `item.fractured`, `item.grantedSkills`, and prefix/suffix counts** before recommending any item to craft or buy. When searching **unfractured crafting bases**, explicitly set **`misc_filters.corrupted="false"` AND `misc_filters.fractured="false"`** (and drop any result with `forgemarked=True` unless the user asks for fractured/forgemarked bases).
- **Trade2 Stat ID Precision (Local vs Global) & Direct `total: 1` Links:**
  - Always resolve stat IDs from local `_refs/poe2brain-ref/data/ee2/trade2_official_stats.json` (keys: `explicit`, `pseudo`, `implicit`, etc.) instead of repeatedly calling `/data/stats`.
  - Distinguish **Local vs Global** hashes: Global Crit (`explicit.stat_587431675`, Helmets) vs Weapon Base Crit (`explicit.stat_518292764`, `Benevolence`) vs Weapon Local `%` Crit (`explicit.stat_2375316951`); Global Flat Evasion (`explicit.stat_2144192055`, Rings) vs Local (`explicit.stat_53045048`); Global `%` Evasion (`explicit.stat_2106365538`, Amulets/Jewels) vs Local (`explicit.stat_124859000`); Weapon Flat Chaos (`explicit.stat_2223678961`).
  - **NEVER pass `"name"` for Rare items on Trade2** (returns `HTTP 400 Unknown item name`). Filter `"type"` + exact `equipment_filters` (`min == max`) + exact stat `min == max` + `rune_sockets` / `corrupted` so the returned URL resolves to **`total: 1`**.
- **PoE 2 Stash / Waystone Regex Word Order:** PoE 2 Waystone/Tablet headers format stats as **`Label: +XX%`** (number **after** label), e.g., `"pack size: .[2-9][0-9]|pack size: .1"` and `"rarity: .[6-9][0-9]|rarity: .1"` — always verify actual clipboard text before writing regexes!
- **Custom Loot Filter Hygiene:** Never overwrite original/online NeverSink filters (clone into a separate `.filter`). When unhiding low-tier runes/currencies (`tier->e`), add subtle visual cues (`SetBackgroundColor` / `PlayEffect` / `MinimapIcon`) so drops aren't invisible. For catch-all color overrides (e.g., pink Splinters), place a clean `BaseType "Splinter"` rule at the top of `[[2900]]` without overly restrictive `Class` filters.
- **Rate Limits:** GGG Trade2 enforces `5:10:60, 15:60:300, 30:300:1800`. Space calls **`>= 4.5–5.0s`** (prefer local `trade2_official_stats.json` over hitting `/data/stats`), and check `x-rate-limit-ip-state` / `retry-after` before retrying after `429`.
