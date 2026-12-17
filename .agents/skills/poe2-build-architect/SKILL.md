---
name: poe2-build-architect
description: >-
  Use this skill whenever analyzing, optimizing, or testing Path of Exile 2 builds,
  passive trees, anoints, items, crafting odds, poe.ninja imports, or Trade2 upgrades
  using the unified pob2-architect MCP server connected to Path of Building (PoE2 1.0).
---

# PoE 2 Build Architect (Unified Zero-Hallucination Workflow)

Operate through **1 single unified MCP server (`pob2-architect`)**, which combines live LuaJIT **Path of Building Community (PoE2 1.0)** execution, synced PoE2 1.0 mechanics & crafting solvers, `poe.ninja` imports, physically verified Trade2 curation, Multi-Tab PoB2 workspaces, and self-contained PoE Ninja-style HTML reports.

## Core Rules

1. **Zero Hallucination — Never guess numbers or rules.** Every DPS, EHP, Max Hit, Spirit, Mana/ES sustain, movement speed, passive point cost, crafting probability, or currency exchange rate must come from a `pob2-architect` tool call (`pob2_load_build`, `pob2_audit_build`, `poe2_mechanics_knowledge`, `poe2_economy_overview`).
2. **Campaign Quests & Pinnacle Dewatering (Automatic & Mandatory):**
   - Builds `Level >= 65` automatically enable the 9 permanent non-choice campaign rewards (`+100 Spirit`, `+10% Fire/Cold/Light Res`, `+20` & `+5% Life`, `+5% Mana`) if left unchecked in exported `<Config>`. Always verify `campaignSpiritQuests` and `pob2_audit_build` (sustainable Pinnacle DPS vs padded tooltip) before claiming any deficit or DPS gain.
3. **Physical PoB2 Verification on Every Item & Upgrade:**
   - Never recommend an offhand (`Focus`, `Shield`, `Buckler`, etc.) in `Weapon 2` when `Weapon 1` is a 2-Handed weapon (`Talisman`, `Quarterstaff`, `Staff`, `Crossbow`, `2H Mace/Sword/Axe`, or `Bow` except `Quiver`).
   - Always use `poe2_curated_upgrades` (or `pob2_evaluate_item`), which physically tests each candidate inside PoB2 and enforces `Str/Dex/Int` requirements and resistance caps.
4. **Never Overwrite Original Builds — Use Multi-Tab Workspaces:**
   - Save proposed trees and gear upgrades into `Builds/AI_Drafts/<Build>_AI_Workspace.xml` via `pob2_save_workspace_draft` (or `pob2_render_report(..., variants=[...])`). Tab 1 always preserves `Original` (`Spec` + `ItemSet`), while AI tabs (`IA - Tree`, `IA - Upgrade`) appear directly in PoB2's dropdown for side-by-side comparison.
5. **Context-Driven & Build-Agnostic:**
   - Never anchor on a preset archetype. Identify the build's actual scaling vector (`Hit/DoT/Minion`, `Crit/Non-Crit`, `Life/ES/Hybrid/MoM`, `Armour/Evasion/Block`, `Weapon Set 1/2`), plus real gameplay comfort (`NetManaSustain`, `EnergyShieldRecharge`/`Delay`, `EffectiveMovementSpeedMod`, `ChaosMaximumHitTaken`, `StunThreshold`).
6. **Language & Token Economy:**
   - Explain in **Portuguese (PT-BR)** while keeping official item, gem, passive node, and affix names in **English** (100% compatible with PoB2 and international Trade2).
   - Pass `compact=true` to `pob2_search_tree`, `pob2_audit_allocated_nodes`, `pob2_simulate_tree`, and `pob2_scan_anoints` during exploration, and present final deliverables via `pob2_render_report`.

## Standard Workflows

1. **Import & Audit (`pob2_list_builds` / `poe2_ninja_import` -> `pob2_load_build` -> `pob2_audit_build`):**
   - Load local PoB2 XML or import live from `poe.ninja`. Run `pob2_audit_build(fix_gaps=true)` to inspect sustainable Pinnacle DPS, Spirit reservations/breakpoints, attribute margins, and resistance/rune gaps.
2. **Passive Tree & Anoints (`pob2_audit_allocated_nodes` -> `pob2_search_tree` -> `pob2_scan_anoints` -> `pob2_simulate_tree`):**
   - Audit low-value allocated nodes, search high-efficiency paths across DPS, EHP, ES, Sustain, or Custom Weights, scan Amulet Anoints against Delirium emotion prices, and verify net point budget & attribute requirements non-destructively.
3. **Curated Trade2 & Crafting (`poe2_economy_overview` -> `poe2_curated_upgrades` -> `poe2_craft_odds_plan`):**
   - Check live Divine/Exalted/Chaos exchange rates, fetch PoB2-verified Top-K Trade2 upgrades under the user's budget, and compare **Buy vs Craft** with `poe2_craft_odds_plan` (`sweetspot`, `odds`, `compare_omens`, `plan`).
4. **Multi-Tab PoB2 Sync & Visual PoE Ninja Report (`pob2_render_report`):**
   - Pass `variants`, `audit_data`, and `craft_data` to `pob2_render_report` to generate both the Multi-Tab `.xml` workspace in `AI_Drafts/` and the self-contained PoE Ninja-style `.html` dashboard (with 100% real auto-cached 2D icons & PoB2 `TreeData/1_0` sprites, interactive tab switching, Paperdoll + tooltips, Stats + colored skill damage bars, interactive PoE2 1.0 Passive Tree `<canvas>`, and the 3-block Upgrade & Crafting Plan).

## Unified 22-Tool Reference (`pob2-architect`)

| Category | Exposed MCP Tools |
| :--- | :--- |
| **Builds & Multi-Tab Sync** | `pob2_list_builds`, `pob2_load_build`, `pob2_get_state`, `poe2_ninja_import`, `pob2_save_workspace_draft` |
| **Audit & Skills** | `pob2_audit_build`, `pob2_skill_report` |
| **Passive Tree & Anoints** | `pob2_audit_allocated_nodes`, `pob2_search_tree`, `pob2_simulate_tree`, `pob2_scan_anoints` |
| **Item Testing & Uniques** | `pob2_evaluate_item`, `pob2_list_uniques`, `pob2_test_custom_mods` |
| **Economy & Verified Trade2** | `poe2_get_leagues`, `poe2_economy_overview`, `poe2_curated_upgrades` |
| **Crafting, Mechanics & Report** | `poe2_craft_odds_plan`, `pob2_query_craft_data`, `poe2_mechanics_knowledge`, `poe2_synergy_pack`, `pob2_render_report` |
