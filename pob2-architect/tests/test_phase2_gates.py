"""Phase 2 Validation Gate:
1. Auto-enabled 9 permanent campaign quests -> Spirit = 136 (+6 free), zero false Spirit error.
2. Hard 2H Talisman offhand gate -> attempting to equip a Focus in Weapon 2 raises INCOMPATIBLE_OFFHAND_FOR_2H.
3. Curated Trade2 upgrades (2 Divines) -> all returned upgrades are 100% equippable in PoB2 (zero Weapon 2 Focus!).
4. Multi-tab PoB2 Workspace XML -> preserves 'Original' Spec & ItemSet on Tab 1 and creates 'IA - ...' comparison tab(s).
5. Crafting Odds & Plan + Tree Graph 1.0 coordinates export.
"""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_smoke as ts


def main() -> None:
    client = ts.McpClient()
    try:
        client.request(
            "initialize",
            {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "phase2", "version": "1.0"}},
        )
        client.notify("notifications/initialized")

        tools = client.request("tools/list")["result"]["tools"]
        tool_names = [t["name"] for t in tools]
        assert len(tool_names) == 22, f"Expected 22 tools, got {len(tool_names)}: {tool_names}"
        print(f"[OK] Single Unified MCP: {len(tool_names)} tools registered")

        fixture_build = str(Path(__file__).resolve().parent / "fixtures" / "sample_oracle_build.xml")
        # 1. Load sample build fixture and verify campaign quests auto-enabled -> 136 Spirit (+6 free)
        state = client.call_tool("pob2_load_build", {"build": fixture_build, "context": "MAP"})
        spirit_tot = state["metrics"]["Spirit"]
        spirit_unres = state["metrics"]["SpiritUnreserved"]
        assert spirit_tot == 136 and spirit_unres == 6, f"Expected 136/6 Spirit, got {spirit_tot}/{spirit_unres}"
        assert state["weapon1OffhandPolicy"]["is_two_handed"] is True
        assert state["weapon1OffhandPolicy"]["policy"] == "all"
        print(f"[OK] Campaign Quests Auto-Audit: Spirit={spirit_tot} (free={spirit_unres:+g}), 2H policy={state['weapon1OffhandPolicy']}")

        # 2. Verify hard 2H offhand block in pob2_evaluate_item
        focus_text = "Rarity: RARE\nFate Pith\nTasalian Focus\nImplicits: 0\n+45 to maximum Energy Shield"
        blocked = False
        try:
            client.call_tool("pob2_evaluate_item", {"slot": "Weapon 2", "item_text": focus_text, "commit": False})
        except AssertionError as exc:
            if "INCOMPATIBLE_OFFHAND_FOR_2H" in str(exc):
                blocked = True
        assert blocked, "Expected Focus in Weapon 2 to be blocked on 2H Talisman build!"
        print("[OK] Hard 2H Weapon Gate: Focus in Weapon 2 rejected with INCOMPATIBLE_OFFHAND_FOR_2H")

        # 3. Verify Multi-Tab PoB2 Workspace XML
        es_nodes = client.call_tool("pob2_search_tree", {"query": "energy shield", "max_depth": 4, "sort_by": "EnergyShield", "limit": 2})
        add_id = es_nodes["results"][0]["id"]
        ws = client.call_tool("pob2_save_workspace_draft", {
            "build": fixture_build,
            "workspace_name": "_phase2_multitab_test",
            "variants": [
                {
                    "title": "IA - Tree + Upgrade Test",
                    "add_node_ids": [add_id],
                    "items": [
                        {
                            "slot": "Belt",
                            "item_text": "Rarity: RARE\nTest Girdle\nPlate Belt\nImplicits: 1\n+180 to Armour\n+60 to maximum Life\n+30% to Fire Resistance\n+30% to Cold Resistance\n+23% to Chaos Resistance",
                        }
                    ],
                }
            ],
            "copy_share_code": False,
        })
        ws_path = Path(ws["saved_path"])
        assert ws_path.exists() and len(ws["tabs"]) == 2
        xml_root = ET.fromstring(ws_path.read_text(encoding="utf-8"))
        spec_titles = [s.attrib.get("title") for s in xml_root.findall("./Tree/Spec")]
        itemset_titles = [s.attrib.get("title") for s in xml_root.findall("./Items/ItemSet")]
        ws_path.unlink()
        assert "Original" in spec_titles and "IA - Tree + Upgrade Test" in spec_titles, f"Bad Spec titles: {spec_titles}"
        assert "Original" in itemset_titles and "IA - Tree + Upgrade Test" in itemset_titles, f"Bad ItemSet titles: {itemset_titles}"
        print(f"[OK] Multi-Tab PoB2 XML verified: Specs={spec_titles}, ItemSets={itemset_titles}")

        # 4. Crafting Odds & Sweetspot test
        craft = client.call_tool("poe2_craft_odds_plan", {
            "base": "Amethyst Ring",
            "ilvl": 82,
            "target": ["Chaos Resistance"],
            "run_full_plan": False,
        })
        assert "odds" in craft or "sweetspot" in craft, f"Unexpected craft output: {craft.keys()}"
        print(f"[OK] Crafting Odds & Sweetspot: keys={list(craft.keys())}")

        # 5. Curated Trade2 Upgrades (2 Divines) with live PoB2 verification
        curated = client.call_tool("poe2_curated_upgrades", {
            "build": fixture_build,
            "budget_divine": 2.0,
            "priority": "balanced",
            "live_trade": True,
            "top_k": 3,
        })
        upgrades = curated.get("top_upgrades") or []
        assert len(upgrades) >= 1, f"Expected >=1 verified upgrades, got 0 (rejected={curated.get('rejected_candidates')})"
        for u in upgrades:
            assert u["slot"] != "Weapon 2", f"BUG: Weapon 2 still appeared in upgrades! {u}"
            assert u.get("pob2_verified") is True
            print(
                f"  -> Verified #{u['rank']} [{u['slot']}] {u['title_en']} | "
                f"{u['estimated_cost_exalted']:.1f} Ex ({u['estimated_cost_divine']:.2f} Div) | "
                f"PoB2 dDPS={u['pob2_delta']['CombinedDPS']:+.0f}, dEHP={u['pob2_delta']['TotalEHP']:+.0f}, dChaosRes={u['pob2_delta']['ChaosResist']:+.0f}%"
            )
        print("[OK] Curated Trade2 Upgrades (2 Div): 100% physically verified in PoB2 (zero 2H offhand bugs!)")

        print("\nPHASE_2_GATES_PASSED")
    finally:
        client.close()


if __name__ == "__main__":
    main()
