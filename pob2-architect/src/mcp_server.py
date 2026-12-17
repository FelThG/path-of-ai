"""MCP stdio server for Path of Building Community (PoE2) + PoE2 Economy & Trade."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any

# Redirect C/Python fd 1 (stdout) to fd 2 (stderr) so lua51.dll / PoB2 print() never corrupts MCP JSON-RPC.
_MCP_STDOUT_FD = os.dup(1)
os.dup2(2, 1)
_MCP_OUT = os.fdopen(_MCP_STDOUT_FD, "w", encoding="utf-8", buffering=1)

# Ensure local src imports work regardless of CWD
SRC_DIR = Path(__file__).resolve().parent
KNOWLEDGE_DIR = SRC_DIR.parent / "knowledge"
for _p in (SRC_DIR, KNOWLEDGE_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import brain_adapter  # noqa: E402
import economy_trade  # noqa: E402
import knowledge_query  # noqa: E402
import report_builder  # noqa: E402
from lua_host import Pob2LuaHost, PobHostError  # noqa: E402


SERVER_NAME = "pob2-architect"
SERVER_VERSION = "0.1.0"

_HOST: Pob2LuaHost | None = None
_LOADED_BUILD_PATH: str | None = None
_LOADED_BUILD_MTIME: float | None = None
_LOADED_CONTEXT: str = "MAP"


def _get_host() -> Pob2LuaHost:
    global _HOST
    if _HOST is None:
        _HOST = Pob2LuaHost()
        _HOST.boot()
    return _HOST


def _resolve_build_path(build: str) -> Path:
    host = _get_host()
    p = Path(build)
    if p.exists():
        return p
    candidate = host.builds_dir / build
    if candidate.exists():
        return candidate
    if not build.lower().endswith(".xml"):
        candidate_xml = host.builds_dir / f"{build}.xml"
        if candidate_xml.exists():
            return candidate_xml
        draft_xml = host.builds_dir / "AI_Drafts" / f"{build}.xml"
        if draft_xml.exists():
            return draft_xml
    raise PobHostError("BUILD_NOT_FOUND", f"Build file not found: '{build}'", {"builds_dir": str(host.builds_dir)})


def _ensure_loaded(build: str | None = None, context: str | None = None) -> Pob2LuaHost:
    global _LOADED_BUILD_PATH, _LOADED_BUILD_MTIME, _LOADED_CONTEXT
    host = _get_host()
    target_ctx = (context or _LOADED_CONTEXT or "MAP").upper()
    if build:
        resolved = _resolve_build_path(build)
        mtime = resolved.stat().st_mtime
        if str(resolved) != _LOADED_BUILD_PATH or mtime != _LOADED_BUILD_MTIME or target_ctx != _LOADED_CONTEXT:
            host.dispatch_bridge("load_build", {"path": str(resolved), "context": target_ctx})
            _LOADED_BUILD_PATH = str(resolved)
            _LOADED_BUILD_MTIME = mtime
            _LOADED_CONTEXT = target_ctx
    elif _LOADED_BUILD_PATH:
        resolved = Path(_LOADED_BUILD_PATH)
        if resolved.exists():
            mtime = resolved.stat().st_mtime
            if mtime != _LOADED_BUILD_MTIME or target_ctx != _LOADED_CONTEXT:
                host.dispatch_bridge("load_build", {"path": str(resolved), "context": target_ctx})
                _LOADED_BUILD_MTIME = mtime
                _LOADED_CONTEXT = target_ctx
    else:
        raise PobHostError("NO_BUILD_LOADED", "No build loaded yet. Call pob2_load_build first or pass 'build'.")
    return host


def _copy_to_clipboard(text: str) -> bool:
    if os.name != "nt":
        return False
    try:
        subprocess.run(["clip.exe"], input=text.encode("utf-16-le"), check=True)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------

TOOLS: list[dict[str, Any]] = [
    {
        "name": "pob2_list_builds",
        "description": "List all Path of Building (PoE2) .xml build files in the user's Builds directory (including AI_Drafts), sorted by most recently modified.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "pob2_load_build",
        "description": "Load a PoE2 build XML into the live PoB2 calculation engine and return complete offence, defence, sustain, spirit, skills, and gear stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string", "description": "Build filename (e.g. 'MyBuild.xml') or absolute path."},
                "context": {"type": "string", "enum": ["MAP", "BOSS"], "description": "Enemy preset context (default MAP)."},
            },
            "required": ["build"],
        },
    },
    {
        "name": "pob2_get_state",
        "description": "Get the full current state of the loaded PoE2 build (auto-reloads if the user saved changes in PoB2 GUI).",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "pob2_search_tree",
        "description": "Search unallocated passive tree nodes and evaluate whole-path or single-node impact across DPS, EHP, Movement Speed, ES Recharge/Regen, Mana Sustain, Chaos Res, Spirit, or custom multi-objective weights.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string", "description": "Optional build filename/path if not already loaded."},
                "query": {"type": "string", "description": "Optional substring filter on node name or stat lines (e.g. 'energy shield', 'movement', 'mana', 'spirit')."},
                "max_depth": {"type": "integer", "description": "Maximum passive point distance from current tree (default 10)."},
                "node_types": {
                    "type": "array",
                    "items": {"type": "string", "enum": ["Notable", "Keystone", "Socket", "Normal", "Mastery", "Ascendancy"]},
                    "description": "Optional filter by node type.",
                },
                "eval_mode": {"type": "string", "enum": ["path", "single"], "description": "Evaluate full shortest path (default) or single node."},
                "sort_by": {"type": "string", "description": "Metric key to rank by (e.g. 'CombinedDPS', 'TotalEHP', 'EffectiveMovementSpeedMod', 'EnergyShield', 'EnergyShieldRecharge', 'EnergyShieldRegenRecovery', 'NetManaSustain', 'ChaosResist', or 'custom')."},
                "weights": {"type": "object", "description": "Map of metric_key -> numeric weight when sort_by='custom'."},
                "per_point": {"type": "boolean", "description": "Divide score by point cost (default true)."},
                "limit": {"type": "integer", "description": "Max results to return (default 20)."},
                "compact": {"type": "boolean", "description": "Omit repeated full baseline object to save tokens (recommended true)."},
            },
        },
    },
    {
        "name": "pob2_audit_allocated_nodes",
        "description": "Audit currently allocated passive nodes/branches to find the weakest points to refund (lowest loss per point).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string"},
                "sort_by": {"type": "string", "description": "Metric to measure loss against (default 'CombinedDPS')."},
                "weights": {"type": "object", "description": "Optional weights when sort_by='custom'."},
                "max_refund_cost": {"type": "integer", "description": "Max dependent points per node to consider (default 6)."},
                "limit": {"type": "integer", "description": "Max nodes to return (default 25)."},
                "compact": {"type": "boolean", "description": "Omit repeated full baseline object to save tokens (recommended true)."},
            },
        },
    },
    {
        "name": "pob2_simulate_tree",
        "description": "Simulate removing and/or adding passive node IDs on the loaded build, returning full before/after deltas. Set commit=true to keep changes in session.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "remove_node_ids": {"type": "array", "items": {"type": "integer"}},
                "add_node_ids": {"type": "array", "items": {"type": "integer"}},
                "commit": {"type": "boolean", "description": "Keep mutation in active session (default false)."},
                "include_export": {"type": "boolean", "description": "Include PoB2 share code in result."},
                "compact": {"type": "boolean", "description": "Return only deltas, allocatedNodesCount, and after_dps/after_ehp to save tokens (recommended true)."},
            },
        },
    },
    {
        "name": "pob2_scan_anoints",
        "description": "Scan unallocated Notable passives as Amulet Instill/Anoint candidates, ranked by impact on DPS, EHP, or comfort metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Optional filter on notable name/stats."},
                "sort_by": {"type": "string", "description": "Metric to rank by (default 'CombinedDPS')."},
                "weights": {"type": "object"},
                "limit": {"type": "integer", "description": "Max results (default 20)."},
                "compact": {"type": "boolean", "description": "Omit repeated full baseline object to save tokens (recommended true)."},
            },
        },
    },
    {
        "name": "pob2_evaluate_item",
        "description": "Equip raw PoE2 item text into a slot (non-destructively unless commit=true) and measure exact deltas across all metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slot_name": {"type": "string", "description": "PoB2 slot name (e.g. 'Weapon 1', 'Helmet', 'Body Armour', 'Gloves', 'Boots', 'Amulet', 'Ring 1', 'Ring 2', 'Belt')."},
                "item_text": {"type": "string", "description": "Raw PoE2 item text."},
                "commit": {"type": "boolean", "description": "Keep item equipped in active session (default false)."},
            },
            "required": ["slot_name", "item_text"],
        },
    },
    {
        "name": "pob2_test_custom_mods",
        "description": "Test arbitrary PoB modifier lines (e.g. '+30 to Spirit', '30% increased Movement Speed') on the build to rapidly evaluate ideas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mod_lines": {"type": "array", "items": {"type": "string"}},
                "commit": {"type": "boolean", "description": "Keep custom mods in active session (default false)."},
            },
            "required": ["mod_lines"],
        },
    },
    {
        "name": "pob2_save_draft",
        "description": "Save the current session build to Builds/AI_Drafts/<draft_name>.xml and generate a PoB2 Share Code (never overwrites original builds). Optionally copies share code to clipboard for instant Ctrl+V in PoB2.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "draft_name": {"type": "string", "description": "Draft filename without .xml."},
                "copy_share_code": {"type": "boolean", "description": "Copy PoB2 share code to Windows clipboard (default false)."},
            },
            "required": ["draft_name"],
        },
    },
    {
        "name": "pob2_skill_report",
        "description": "Get detailed active skill and support gem breakdown from the loaded PoB2 build.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "pob2_list_uniques",
        "description": "Search PoB2's datamined unique item database by keyword and/or item type.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "item_type": {"type": "string"},
                "limit": {"type": "integer"},
            },
        },
    },
    {
        "name": "pob2_query_craft_data",
        "description": "Query PoB2's datamined crafting data: item bases, affix pools (Item/Exclusive/Veiled/Corrupted) with exact spawn weights for a base_name and ilvl, or Runes/Soul Cores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["mods", "bases", "runes"], "description": "Data kind (default 'mods')."},
                "pool": {"type": "string", "enum": ["Item", "Exclusive", "Veiled", "Corrupted"], "description": "Mod pool when kind='mods' (default 'Item')."},
                "base_name": {"type": "string", "description": "Exact PoB2 base name (e.g. 'Spiny Talisman', 'Apostle Leggings') to filter by real spawn weights."},
                "affix_type": {"type": "string", "enum": ["Prefix", "Suffix"]},
                "ilvl": {"type": "integer", "description": "Max item level."},
                "tag": {"type": "string", "description": "Tag filter if base_name is omitted."},
                "query": {"type": "string", "description": "Substring filter on mod id, group, or text."},
                "limit": {"type": "integer", "description": "Max results (default 40)."},
            },
        },
    },
    {
        "name": "poe2_get_leagues",
        "description": "List active PoE 2 leagues from poe.ninja and GGG Trade2 API.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "force": {"type": "boolean"},
            },
        },
    },
    {
        "name": "poe2_economy_overview",
        "description": "Fetch live PoE 2 currency/item exchange rates in Divine, Exalted, and Chaos from poe.ninja.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "league": {"type": "string", "description": "League name (auto-detects current softcore league if omitted)."},
                "category": {
                    "type": "string",
                    "enum": list(economy_trade.NINJA_CATEGORIES),
                    "description": "Market category (default 'Currency').",
                },
                "search": {"type": "string", "description": "Optional substring filter."},
                "limit": {"type": "integer", "description": "Max rows (default 40)."},
            },
        },
    },
    {
        "name": "poe2_trade_upgrade_query",
        "description": "Generate a PoB2-weighted GGG Trade2 upgrade query for a gear slot via trader_bridge.lua, and optionally execute the live search against Trade2.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slot": {"type": "string", "description": "PoB2 slot name (e.g. 'Weapon 1', 'Amulet', 'Ring 1', 'Body Armour', 'Boots')."},
                "league": {"type": "string", "description": "League name (auto-detected if omitted)."},
                "execute_search": {"type": "boolean", "description": "Execute live Trade2 search+fetch (default false, generates query & weights)."},
                "max_fetch": {"type": "integer", "description": "Max listings to fetch if execute_search=true (default 5)."},
                "poesessid": {"type": "string", "description": "Optional POESESSID cookie if required for weighted sum / auth."},
            },
            "required": ["slot"],
        },
    },
    {
        "name": "poe2_lookup",
        "description": "Query PoE2 local knowledge DB (poe2.db: 9,300+ passives, uniques, gems, bases, runes, currencies, mechanics) with synergy roles (enables/requires/downsides/mitigates/sustains).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Name, keyword, or stat phrase (e.g. 'Pain Attunement', 'Exalted Orb', 'Low Life')."},
                "kind": {"type": "string", "enum": ["passive", "unique", "gem", "base", "rune", "currency", "mechanic"]},
                "role": {"type": "string", "enum": ["enables", "requires", "downsides", "mitigates", "sustains"]},
                "role_value": {"type": "string", "description": "Role tag to match (e.g. 'low_life', 'enemy_crit_damage_taken', 'chill')."},
                "limit": {"type": "integer", "description": "Max results (default 10)."},
            },
        },
    },
    {
        "name": "poe2_synergy_pack",
        "description": "Given a Keystone, Unique, or Mechanic name, automatically return its full synergy package from poe2.db: enablers, sustainers, and mitigators for its requirements and downsides.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Entity name (e.g. 'Pain Attunement', 'Mind Over Matter', 'Freezing Mark')."},
                "limit_per_role": {"type": "integer", "description": "Max items per synergy role (default 6)."},
            },
            "required": ["target"],
        },
    },
    {
        "name": "poe2_craft_advisor",
        "description": "Parse a pasted PoE 2 Ctrl+C item, diagnose open affix slots, and return currency/Omen crafting steps + live currency prices.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "item_text": {"type": "string", "description": "Raw Ctrl+C item text from PoE 2."},
                "league": {"type": "string", "description": "Optional league for live currency prices."},
            },
            "required": ["item_text"],
        },
    },
    {
        "name": "pob2_render_report",
        "description": "Generate a complete visual HTML dashboard (6 pillars: MAP/BOSS diagnostics, defences & comfort, passive tree, skills, full gear, economy/upgrades + 1-click Share Code) in Builds/AI_Drafts/ and return a compact token-saving summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string", "description": "Optional build filename/path (uses currently loaded build if omitted)."},
                "report_name": {"type": "string", "description": "Optional HTML filename without .html."},
                "extra_notes": {"type": "string", "description": "Optional upgrade/craft plan notes to embed in Pillar 6."},
                "audit_data": {"type": "object", "description": "Optional poe2_curated_upgrades JSON with ranked PoB2-verified Trade2 upgrades."},
                "craft_data": {"type": "object", "description": "Optional poe2_craft_odds_plan JSON to display crafting comparison."},
                "variants": {
                    "type": "array",
                    "description": "Optional list of AI comparison tabs ({title, reset_tree, add_node_ids, remove_node_ids, items:[{slot,item_text}]}) to also save a multi-tab PoB2 XML workspace and embed tab switching in the HTML report.",
                    "items": {"type": "object"},
                },
            },
        },
    },
    {
        "name": "pob2_save_workspace_draft",
        "description": "Save a single Multi-Tab PoB2 XML in Builds/AI_Drafts/ keeping 'Original' in Tab 1 and adding one or more AI Tree/ItemSet comparison tabs directly selectable in PoB2's dropdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string", "description": "Optional source build filename/path (uses currently loaded build if omitted)."},
                "workspace_name": {"type": "string", "description": "Draft filename without .xml (saved under Builds/AI_Drafts/)."},
                "variants": {
                    "type": "array",
                    "description": "List of variants: {title: str, reset_tree?: bool, add_node_ids?: int[], remove_node_ids?: int[], items?: [{slot: str, item_text: str}]}",
                    "items": {"type": "object"},
                },
                "copy_share_code": {"type": "boolean", "description": "Copy the multi-tab PoB2 Share Code to Windows clipboard."},
            },
            "required": ["workspace_name", "variants"],
        },
    },
    {
        "name": "pob2_audit_build",
        "description": "Run unified Pinnacle dewatered audit (separating PoB config inflation from sustainable boss DPS), 9 permanent campaign quest check, Spirit reservation/breakpoint audit, and optional rune/attribute gap solver.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string", "description": "Optional build filename/path (uses currently loaded build if omitted)."},
                "fix_gaps": {"type": "boolean", "description": "Also compute rune/equipment gap fixes for resists and attributes."},
            },
        },
    },
    {
        "name": "poe2_curated_upgrades",
        "description": "Discover Top-K cost-effective Trade2 upgrades within a Divine budget AND physically verify each candidate inside live PoB2 (blocking incompatible 2H offhands like Focus with Talisman, and verifying Str/Dex/Int & resistance caps).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string", "description": "Optional build filename/path (uses currently loaded build if omitted)."},
                "budget_divine": {"type": "number", "description": "Total budget in Divine Orbs (default 2.0)."},
                "priority": {"type": "string", "enum": ["balanced", "dps", "ehp"], "description": "Optimization priority (default 'balanced')."},
                "league": {"type": "string", "description": "PoE2 league name (default 'Conquerors of Wraeclast')."},
                "live_trade": {"type": "boolean", "description": "Query live Trade2 listings (default true)."},
                "top_k": {"type": "integer", "description": "Number of verified upgrades to return (default 3)."},
            },
        },
    },
    {
        "name": "poe2_craft_odds_plan",
        "description": "Compute PoE2 1.0 crafting mod pool, ilvl sweetspot, exact/simulated hit odds, omen cost comparison, and step-by-step crafting plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "string", "description": "Exact item base name (e.g. 'Spiny Talisman', 'Amethyst Ring', 'Corvus Mantle')."},
                "ilvl": {"type": "integer", "description": "Item level (default 82)."},
                "target": {"type": "array", "items": {"type": "string"}, "description": "Target mod descriptions/tiers (e.g. ['Chaos Resistance', 'maximum Energy Shield'])."},
                "lever": {"type": "string", "description": "Optional crafting currency/essence lever."},
                "omen": {"type": "array", "items": {"type": "string"}, "description": "Optional omens to apply."},
                "item_text": {"type": "string", "description": "Optional existing PoB2/in-game item text."},
                "run_full_plan": {"type": "boolean", "description": "Run Monte Carlo step-by-step craft plan (default true)."},
                "league": {"type": "string"},
            },
            "required": ["base"],
        },
    },
    {
        "name": "poe2_ninja_import",
        "description": "Import a live character from poe.ninja (saving its PoB2 XML into Builds/AI_Drafts/) or search the poe.ninja PoE2 meta ladder.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "account_or_url": {"type": "string", "description": "poe.ninja profile/character URL or account#tag (omit to search meta ladder instead)."},
                "character": {"type": "string", "description": "Optional character name when passing account#tag."},
                "league": {"type": "string", "description": "League name (default 'Conquerors of Wraeclast')."},
                "skill": {"type": "string", "description": "Ladder search filter: main skill."},
                "ascendancy": {"type": "string", "description": "Ladder search filter: ascendancy."},
                "sort_by": {"type": "string", "enum": ["dps", "ehp", "level", "es", "life", "sleeper", "mobility"]},
                "limit": {"type": "integer"},
            },
        },
    },
    {
        "name": "poe2_mechanics_knowledge",
        "description": "Search synced PoE2 1.0 mechanics, keystones, gems, bases, uniques, and campaign act rewards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "queries": {"type": "array", "items": {"type": "string"}, "description": "1 to 10 search queries."},
                "campaign": {"type": "boolean", "description": "Query campaign act progression/rewards."},
                "act": {"type": "integer", "description": "Optional campaign act number."},
            },
            "required": ["queries"],
        },
    },
]

# Superseded legacy tools: hidden from tools/list (saves context tokens) but handlers kept for backward compatibility.
_LEGACY_HIDDEN_TOOLS = {"pob2_save_draft", "poe2_trade_upgrade_query", "poe2_craft_advisor", "poe2_lookup"}
TOOLS = [t for t in TOOLS if t["name"] not in _LEGACY_HIDDEN_TOOLS]


def _handle_tool_call(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "pob2_list_builds":
        host = _get_host()
        builds = []
        if host.builds_dir.exists():
            for xml_path in sorted(host.builds_dir.rglob("*.xml"), key=lambda p: p.stat().st_mtime, reverse=True):
                rel = str(xml_path.relative_to(host.builds_dir))
                builds.append({
                    "name": rel,
                    "path": str(xml_path),
                    "size_bytes": xml_path.stat().st_size,
                    "modified": xml_path.stat().st_mtime,
                })
        return {"builds_dir": str(host.builds_dir), "count": len(builds), "builds": builds}

    if name == "pob2_load_build":
        host = _ensure_loaded(args["build"], args.get("context", "MAP"))
        return host.dispatch_ai("get_full_state")

    if name == "pob2_get_state":
        host = _ensure_loaded()
        return host.dispatch_ai("get_full_state")

    if name == "pob2_render_report":
        build_arg = args.get("build")
        host = _ensure_loaded(build_arg, "MAP")
        variants = args.get("variants") if isinstance(args.get("variants"), list) else None
        raw_name = args.get("report_name") or Path(str(_LOADED_BUILD_PATH or "build")).stem
        safe_name = "".join(c for c in str(raw_name) if c not in '<>:"/\\|?*').strip() or "build"
        drafts_dir = host.builds_dir / "AI_Drafts"
        drafts_dir.mkdir(parents=True, exist_ok=True)

        workspace_xml_path = None
        tabs_bundles = None
        tree_graph = None
        if variants:
            if _LOADED_BUILD_PATH:
                host.dispatch_bridge("load_build", {"path": _LOADED_BUILD_PATH, "context": "MAP"})
            ws = host.dispatch_ai("save_workspace_draft", {"name": safe_name, "variants": variants})
            workspace_xml_path = drafts_dir / f"{safe_name}_AI_Workspace.xml"
            workspace_xml_path.write_text(ws["xml"], encoding="utf-8")
            tabs_bundles = ws.get("tabs") or []
            tree_graph = ws.get("tree_graph")
            map_bundle = tabs_bundles[-1] if tabs_bundles else host.dispatch_ai("get_report_bundle", {"name": safe_name, "include_tree_graph": True})
            map_bundle["share_code"] = ws.get("share_code") or map_bundle.get("share_code")
        else:
            map_bundle = host.dispatch_ai("get_report_bundle", {"name": safe_name, "include_tree_graph": True})
            tree_graph = map_bundle.get("tree_graph")

        prev_ctx = _LOADED_CONTEXT
        boss_bundle = None
        try:
            host.dispatch_bridge("set_context", {"context": "BOSS"})
            boss_bundle = host.dispatch_ai("get_full_state")
        finally:
            host.dispatch_bridge("set_context", {"context": prev_ctx})
        econ = None
        try:
            econ = economy_trade.get_economy_overview(category="Currency", limit=5)
        except Exception:
            econ = None

        html_path = drafts_dir / f"{safe_name}_report.html"
        html_content = report_builder.render_html_report(
            map_bundle=map_bundle,
            boss_bundle=boss_bundle,
            economy=econ,
            extra_notes=str(args.get("extra_notes") or ""),
            audit_data=args.get("audit_data") if isinstance(args.get("audit_data"), dict) else None,
            craft_data=args.get("craft_data") if isinstance(args.get("craft_data"), dict) else None,
            tabs=tabs_bundles,
            tree_graph=tree_graph,
        )
        html_path.write_text(html_content, encoding="utf-8")
        out_res: dict[str, Any] = {
            "html_path": str(html_path),
            "compact_summary": report_builder.render_compact_markdown(
                map_bundle=map_bundle,
                boss_bundle=boss_bundle,
                economy=econ,
                html_path=str(html_path),
            ),
            "bottlenecks": report_builder.detect_bottlenecks(
                map_bundle.get("metrics") or {},
                campaign_spirit=map_bundle.get("campaignSpiritQuests"),
                level=int(map_bundle.get("level") or 80),
            ),
            "share_code": map_bundle.get("share_code", ""),
        }
        if workspace_xml_path:
            out_res["workspace_xml_path"] = str(workspace_xml_path)
        return out_res

    if name == "pob2_search_tree":
        host = _ensure_loaded(args.get("build"))
        return host.dispatch_ai("search_tree_nodes", args)

    if name == "pob2_audit_allocated_nodes":
        host = _ensure_loaded(args.get("build"))
        return host.dispatch_ai("audit_allocated_nodes", args)

    if name == "pob2_simulate_tree":
        host = _ensure_loaded()
        return host.dispatch_ai("simulate_tree_mutation", args)

    if name == "pob2_scan_anoints":
        host = _ensure_loaded()
        return host.dispatch_ai("scan_anoints", args)

    if name == "pob2_evaluate_item":
        host = _ensure_loaded()
        return host.dispatch_ai("evaluate_item_text", args)

    if name == "pob2_test_custom_mods":
        host = _ensure_loaded()
        return host.dispatch_ai("evaluate_custom_mods", args)

    if name == "pob2_save_draft":
        host = _ensure_loaded()
        draft_name = "".join(c for c in str(args["draft_name"]) if c not in '<>:"/\\|?*').strip()
        if not draft_name:
            raise PobHostError("INVALID_PARAMS", "draft_name is empty after sanitization")
        exported = host.dispatch_ai("export_build", {"name": draft_name})
        drafts_dir = host.builds_dir / "AI_Drafts"
        drafts_dir.mkdir(parents=True, exist_ok=True)
        out_path = drafts_dir / f"{draft_name}.xml"
        out_path.write_text(exported["xml"], encoding="utf-8")
        copied = False
        if args.get("copy_share_code"):
            copied = _copy_to_clipboard(exported["share_code"])
        return {
            "saved_path": str(out_path),
            "share_code_length": len(exported["share_code"]),
            "share_code": exported["share_code"],
            "copied_to_clipboard": copied,
        }

    if name == "pob2_skill_report":
        host = _ensure_loaded()
        return host.dispatch_bridge("get_skill_report", {})

    if name == "pob2_list_uniques":
        host = _get_host()
        return host.dispatch_ai("list_uniques", args)

    if name == "pob2_query_craft_data":
        host = _get_host()
        return host.dispatch_ai("query_craft_data", args)

    if name == "poe2_get_leagues":
        return economy_trade.get_leagues(force=bool(args.get("force")))

    if name == "poe2_economy_overview":
        return economy_trade.get_economy_overview(
            league=args.get("league"),
            category=args.get("category", "Currency"),
            search=args.get("search"),
            limit=int(args.get("limit", 40)),
        )

    if name == "poe2_trade_upgrade_query":
        host = _ensure_loaded()
        qres = host.dispatch_trader("generate_query", {"slot": args["slot"]})
        if not args.get("execute_search"):
            return qres
        league = args.get("league") or economy_trade.get_leagues().get("suggested_league") or "Standard"
        poesessid = args.get("poesessid") or os.environ.get("POE2_POESESSID")
        if poesessid and qres.get("post_body"):
            body = qres["post_body"]
        else:
            economy_trade._normalize_anonymous_query(qres)
            body = qres.get("anonymous_post_body") or qres.get("post_body")
        search_res = economy_trade.search_trade2(
            league=league,
            post_body=body,
            max_fetch=int(args.get("max_fetch", 5)),
            poesessid=poesessid,
        )
        return {
            "query_meta": {
                "slot": args["slot"],
                "league": league,
                "category_query": qres.get("category_query"),
                "mod_weights_count": len(qres.get("mod_weights") or []),
            },
            "search_result": search_res,
        }

    if name == "poe2_lookup":
        return knowledge_query.lookup(
            query=args.get("query", ""),
            kind=args.get("kind"),
            role=args.get("role"),
            role_value=args.get("role_value"),
            limit=int(args.get("limit", 10)),
        )

    if name == "poe2_synergy_pack":
        return knowledge_query.synergy_pack(
            target_name=args["target"],
            limit_per_role=int(args.get("limit_per_role", 6)),
        )

    if name == "poe2_craft_advisor":
        parsed = knowledge_query.parse_pasted_item(args["item_text"])
        try:
            curr = economy_trade.get_economy_overview(
                league=args.get("league"),
                category="Currency",
                limit=10,
            )
            parsed["currency_rates_sample"] = curr.get("lines", [])[:8]
        except Exception as exc:
            parsed["currency_rates_error"] = str(exc)
        return parsed

    if name == "pob2_save_workspace_draft":
        host = _ensure_loaded(args.get("build"), "MAP")
        if _LOADED_BUILD_PATH:
            host.dispatch_bridge("load_build", {"path": _LOADED_BUILD_PATH, "context": _LOADED_CONTEXT})
        ws_name = "".join(c for c in str(args["workspace_name"]) if c not in '<>:"/\\|?*').strip() or "AI_Workspace"
        ws = host.dispatch_ai("save_workspace_draft", {
            "name": ws_name,
            "variants": args.get("variants") or [],
            "activate_original": False,
        })
        drafts_dir = host.builds_dir / "AI_Drafts"
        drafts_dir.mkdir(parents=True, exist_ok=True)
        out_xml = drafts_dir / f"{ws_name}.xml"
        out_xml.write_text(ws["xml"], encoding="utf-8")
        copied = False
        if args.get("copy_share_code"):
            try:
                subprocess.run(["clip.exe"], input=ws["share_code"].encode("utf-8"), check=True)
                copied = True
            except Exception:
                copied = False
        return {
            "saved_path": str(out_xml),
            "share_code": ws["share_code"],
            "share_code_length": len(ws["share_code"]),
            "copied_to_clipboard": copied,
            "tabs": [
                {
                    "tab_id": t.get("tab_id"),
                    "tab_title": t.get("tab_title"),
                    "allocatedNodesCount": t.get("allocatedNodesCount"),
                    "CombinedDPS": (t.get("metrics") or {}).get("CombinedDPS"),
                    "TotalEHP": (t.get("metrics") or {}).get("TotalEHP"),
                    "SpiritUnreserved": (t.get("metrics") or {}).get("SpiritUnreserved"),
                }
                for t in (ws.get("tabs") or [])
            ],
        }

    if name == "pob2_audit_build":
        host = _ensure_loaded(args.get("build"), "BOSS")
        assert _LOADED_BUILD_PATH is not None
        res = brain_adapter.audit_build_and_gaps(
            build_path=_LOADED_BUILD_PATH,
            fix_gaps=bool(args.get("fix_gaps", False)),
        )
        res["pob2_live_state"] = host.dispatch_ai("get_full_state")
        return res

    if name == "poe2_curated_upgrades":
        host = _ensure_loaded(args.get("build"), "MAP")
        assert _LOADED_BUILD_PATH is not None
        return brain_adapter.curate_trade2_upgrades(
            build_path=_LOADED_BUILD_PATH,
            host=host,
            budget_divine=args.get("budget_divine", 2.0),
            priority=str(args.get("priority") or "balanced"),
            league=str(args.get("league") or "Conquerors of Wraeclast"),
            live_trade=bool(args.get("live_trade", True)),
            top_k=int(args.get("top_k", 3)),
        )

    if name == "poe2_craft_odds_plan":
        return brain_adapter.calculate_crafting_plan(
            base=str(args["base"]),
            ilvl=int(args.get("ilvl", 82)),
            target=args.get("target"),
            lever=args.get("lever"),
            omen=args.get("omen"),
            item_text=args.get("item_text"),
            run_full_plan=bool(args.get("run_full_plan", True)),
            league=str(args.get("league") or "Conquerors of Wraeclast"),
        )

    if name == "poe2_ninja_import":
        host = _get_host()
        acc = args.get("account_or_url")
        if acc:
            return brain_adapter.import_from_poe_ninja(
                account_or_url=str(acc),
                character=args.get("character"),
                league=str(args.get("league") or "Conquerors of Wraeclast"),
                save_dir=host.builds_dir / "AI_Drafts",
            )
        return brain_adapter.search_poe_ninja_meta(
            league=str(args.get("league") or "Conquerors of Wraeclast"),
            ascendancy=args.get("ascendancy"),
            skill=args.get("skill"),
            sort_by=args.get("sort_by", "dps"),
            limit=int(args.get("limit", 10)),
        )

    if name == "poe2_mechanics_knowledge":
        return brain_adapter.search_mechanics_knowledge(
            queries=args["queries"],
            campaign=bool(args.get("campaign", False)),
            act=args.get("act"),
        )

    raise PobHostError("UNKNOWN_TOOL", f"Unknown tool: {name}")


def _write_msg(msg: dict[str, Any]) -> None:
    _MCP_OUT.write(json.dumps(msg, ensure_ascii=False) + "\n")
    _MCP_OUT.flush()


def main() -> None:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req_id = None
        try:
            req = json.loads(line)
            req_id = req.get("id")
            method = req.get("method")
            params = req.get("params") or {}

            if method == "initialize":
                client_proto = params.get("protocolVersion") or "2024-11-05"
                _write_msg({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": client_proto,
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                    },
                })
            elif method == "notifications/initialized":
                continue
            elif method == "ping":
                _write_msg({"jsonrpc": "2.0", "id": req_id, "result": {}})
            elif method == "tools/list":
                _write_msg({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
            elif method == "tools/call":
                tool_name = params.get("name", "")
                tool_args = params.get("arguments") or {}
                try:
                    result = _handle_tool_call(tool_name, tool_args)
                    _write_msg({
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}],
                            "isError": False,
                        },
                    })
                except Exception as exc:
                    err_payload = {
                        "error": str(exc),
                        "code": getattr(exc, "code", "TOOL_ERROR"),
                        "details": getattr(exc, "details", None),
                    }
                    _write_msg({
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps(err_payload, ensure_ascii=False, indent=2)}],
                            "isError": True,
                        },
                    })
            elif req_id is not None:
                _write_msg({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                })
        except Exception as exc:
            sys.stderr.write(f"[mcp_server] fatal parse/loop error: {exc}\n{traceback.format_exc()}\n")
            if req_id is not None:
                _write_msg({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32603, "message": str(exc)},
                })


if __name__ == "__main__":
    main()
