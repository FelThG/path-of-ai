# PoE 2 1.0 Tablet Crafting & Market Profit Playbook

Use this playbook whenever the user asks about **Tablet mods, crafting tablets for profit, checking which Tablet mechanics/mods are expensive, or deciding what to craft/sell on Trade2**.

## 1. Local Verified Catalog (`zero-hallucination`)

All **8 PoE 2 1.0 Tablet mechanics** (`ilvl 65+`, `3 Prefixes / 3 Suffixes` max, `310` verified mod rows, `239` exact Trade2 hashes) are stored in:
- `pob2-architect/knowledge/tablets_mods.json` — generated from `poe2.sqlite` (`mod_tiers` + `base_items`) and `trade2_official_stats.json`.
- `pob2-architect/src/tablet_market.py` — CLI & library to inspect mods, compute exact weighted roll EV, and scan live Trade2 listings.

| Mechanic | Base Name | Prefixes | Suffixes | Corruptions |
| :--- | :--- | ---: | ---: | ---: |
| **Abyss** | `Abyss Tablet` | `13` (shared map juice) | `20` (Abyss-specific) | `7` (`Vaal`) |
| **Breach** | `Breach Tablet` | `13` (shared map juice) | `18` (Breach-specific) | `7` (`Vaal`) |
| **Delirium** | `Delirium Tablet` | `13` (shared map juice) | `20` (Delirium-specific) | `7` (`Vaal`) |
| **Expedition** | `Expedition Tablet` | `13` (shared map juice) | `24` (Expedition-specific) | `7` (`Vaal`) |
| **Generic** | `Irradiated Tablet` | `13` (shared map juice) | `11` (Waystone/map) | `7` (`Vaal`) |
| **Map Boss** | `Overseer Tablet` | `13` (shared map juice) | `19` (Boss-specific) | `7` (`Vaal`) |
| **Ritual** | `Ritual Tablet` | `13` (shared map juice) | `20` (Ritual-specific) | `7` (`Vaal`) |
| **Incursion** | `Temple Tablet` | `13` (shared map juice) | `18` (Temple-specific) | `7` (`Vaal`) |

> **Shared note:** `other` (`7` rows per tablet) are **`corruption_upgrade`** implicits (`Resists` / `Attributes` from `Vaal Orb` corruption), **not** normal rollable prefixes/suffixes.

## 2. Standard Craft-vs-Sell Workflow

1. **Inspect exact mod pool (instant, offline):**
   ```powershell
   python pob2-architect/src/tablet_market.py --list
   python pob2-architect/src/tablet_market.py --mechanic Breach
   ```
2. **Compute exact weighted hit probability / EV (`expected_rolls`):**
   ```powershell
   python pob2-architect/src/tablet_market.py --mechanic Breach --ev "Hiveblood"
   ```
3. **Fetch live currency prices** via `poe2_economy_overview` (`Currency`) so crafting orb costs (`Transmutation`, `Augmentation`, `Regal`, `Exalted`, `Chaos`, `Vaal`, `Divine`) are **always live**, never guessed.
4. **Scan live Trade2 top-priced listings (`status: securable`, `price desc`):**
   ```powershell
   python pob2-architect/src/tablet_market.py --mechanic Breach --scan --min-price 1 --currency divine --limit 6
   ```
   - Always compare **base cost + `expected_rolls × orb_cost`** against **both** the `price asc` floor (for liquidity) and `price desc` top listings (for jackpot pairs).
   - **Rate-limit safety:** keep **`>= 4.5–5.0s`** between Trade2 requests; on `HTTP 429`, inspect `retry-after` / `x-rate-limit-ip-state` before retrying.
5. **Pre-click warning:** Remind the user before recommending **`Chaos Orb`** or **`Vaal Orb`** (destructive / irreversible corruption — may brick a valuable uncorrupted base or replace a good mod).

## 3. Output Format (PT-BR)

Present a compact table showing:
- **Tablet & Mod(s) alvo** (ex.: `Breach Tablet`: `Prefix` + `Suffix`)
- **Chance / Tentativas esperadas** (from `--ev` weights)
- **Custo estimado de craft** (live orb prices) vs **Preço de venda no mercado** (`floor` / `median` Trade2 `securable`)
- **Veredito:** `VALE CRAFTAR` / `VALE SÓ COM BASE PRONTA` / `MELHOR VENDER A BASE`
