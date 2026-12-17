"""End-to-end smoke test for the pob2-architect MCP server over stdio JSON-RPC."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


SERVER_PATH = Path(__file__).resolve().parents[1] / "src" / "mcp_server.py"


class McpClient:
    def __init__(self) -> None:
        self.proc = subprocess.Popen(
            [sys.executable, "-u", str(SERVER_PATH)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        self._id = 0

    def request(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        req = {"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}}
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.proc.stdin.write(json.dumps(req) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            stderr = self.proc.stderr.read() if self.proc.stderr else ""
            raise RuntimeError(f"MCP server closed stdout early. stderr={stderr}")
        return json.loads(line)

    def notify(self, method: str, params: dict | None = None) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method, "params": params or {}}) + "\n")
        self.proc.stdin.flush()

    def call_tool(self, name: str, arguments: dict | None = None) -> dict:
        resp = self.request("tools/call", {"name": name, "arguments": arguments or {}})
        result = resp["result"]
        payload = json.loads(result["content"][0]["text"])
        if result.get("isError"):
            raise AssertionError(f"Tool '{name}' failed: {payload}")
        return payload

    def close(self) -> None:
        if self.proc.stdin:
            self.proc.stdin.close()
        self.proc.wait(timeout=10)


def main() -> None:
    client = McpClient()
    try:
        init = client.request("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "smoke", "version": "1.0"}})
        assert init["result"]["serverInfo"]["name"] == "pob2-architect"
        client.notify("notifications/initialized")

        tools = client.request("tools/list")["result"]["tools"]
        tool_names = [t["name"] for t in tools]
        assert len(tool_names) == 22, f"Expected 22 tools, got {len(tool_names)}"
        assert "pob2_render_report" in tool_names and "poe2_curated_upgrades" in tool_names
        print(f"[OK] MCP tools/list: {len(tool_names)} tools")

        builds = client.call_tool("pob2_list_builds")
        assert builds["count"] >= 0
        print(f"[OK] pob2_list_builds: {builds['count']} user builds found")

        fixture_build = str(Path(__file__).resolve().parent / "fixtures" / "sample_oracle_build.xml")
        state = client.call_tool("pob2_load_build", {"build": fixture_build, "context": "BOSS"})
        assert state["className"] and state["ascendClassName"]
        assert state["metrics"]["CombinedDPS"] > 0
        print(f"[OK] pob2_load_build ({state['className']}/{state['ascendClassName']} lvl {state['level']}): DPS={state['metrics']['CombinedDPS']:.0f}, EHP={state['metrics']['TotalEHP']:.0f}, NetMana={state['metrics']['NetManaSustain']:.1f}")

        es_tree = client.call_tool("pob2_search_tree", {"query": "energy shield", "max_depth": 8, "sort_by": "EnergyShield", "limit": 3})
        assert len(es_tree["results"]) >= 1 and es_tree["results"][0]["delta"]["EnergyShield"] > 0
        top_es = es_tree["results"][0]
        print(f"[OK] pob2_search_tree (ES): {top_es['name']} (+{top_es['delta']['EnergyShield']} ES, {top_es['point_cost']} pts)")

        weak = client.call_tool("pob2_audit_allocated_nodes", {"sort_by": "CombinedDPS", "max_refund_cost": 4, "limit": 5})
        assert len(weak["weakest_nodes"]) >= 1
        print(f"[OK] pob2_audit_allocated_nodes: weakest={weak['weakest_nodes'][0]['name']} ({weak['weakest_nodes'][0]['refund_points']} pts)")

        sim = client.call_tool("pob2_simulate_tree", {"add_node_ids": [top_es["id"]], "commit": False})
        assert sim["delta"]["EnergyShield"] == top_es["delta"]["EnergyShield"]
        print(f"[OK] pob2_simulate_tree (non-destructive): +{sim['delta']['EnergyShield']} ES")

        anoints = client.call_tool("pob2_scan_anoints", {"query": "speed", "sort_by": "CombinedDPS", "limit": 3})
        assert len(anoints["results"]) >= 1
        print(f"[OK] pob2_scan_anoints: top={anoints['results'][0]['name']} (+{anoints['results'][0]['delta']['CombinedDPS']:.0f} DPS)")

        cmod = client.call_tool("pob2_test_custom_mods", {"mod_lines": ["+100 to Spirit"], "commit": False})
        assert cmod["delta"]["Spirit"] == 100
        print("[OK] pob2_test_custom_mods: +100 Spirit verified & restored")

        uniques = client.call_tool("pob2_list_uniques", {"query": "Spirit", "limit": 5})
        assert uniques["total"] >= 1
        print(f"[OK] pob2_list_uniques('Spirit'): {uniques['total']} matches (e.g. {uniques['results'][0]['name']})")

        craft = client.call_tool("pob2_query_craft_data", {"kind": "mods", "base_name": "Spiny Talisman", "query": "attack speed", "limit": 5})
        assert craft["total"] == 8
        print(f"[OK] pob2_query_craft_data(Spiny Talisman): {craft['total']} Attack Speed tiers")

        leagues = client.call_tool("poe2_get_leagues")
        assert leagues["suggested_league"]
        print(f"[OK] poe2_get_leagues: suggested='{leagues['suggested_league']}'")

        econ = client.call_tool("poe2_economy_overview", {"league": leagues["suggested_league"], "category": "Currency", "limit": 5})
        assert econ["ok"] and econ["rates_per_divine"]
        print(f"[OK] poe2_economy_overview: 1 Div = {econ['rates_per_divine'].get('exalted')} Ex / {econ['rates_per_divine'].get('chaos')} Chaos")

        trade_q = client.call_tool("poe2_trade_upgrade_query", {"slot": "Ring 1", "execute_search": False})
        assert "post_body" in trade_q or "anonymous_post_body" in trade_q
        print(f"[OK] poe2_trade_upgrade_query(Ring 1): {len(trade_q.get('mod_weights', []))} weighted mods generated")

        draft = client.call_tool("pob2_save_draft", {"draft_name": "_smoke_test_draft", "copy_share_code": False})
        draft_file = Path(draft["saved_path"])
        assert draft_file.exists() and draft["share_code"]
        draft_file.unlink()
        print(f"[OK] pob2_save_draft: share_code len={draft['share_code_length']} (cleaned up test file)")

        assert "campaignSpiritQuests" in state and state["campaignSpiritQuests"]["expectedTotal"] == 100
        rep = client.call_tool("pob2_render_report", {
            "build": fixture_build,
            "report_name": "_smoke_test_report",
            "extra_notes": "Portable smoke test report verification.",
        })
        rep_file = Path(rep["html_path"])
        assert rep_file.exists()
        assert "[HIGH] Spirit:" not in rep["compact_summary"]
        rep_file.unlink()
        print(f"[OK] pob2_render_report: verified & cleaned up ({rep_file.name})")

        print("\nALL_SMOKE_TESTS_PASSED")
    finally:
        client.close()


if __name__ == "__main__":
    main()
