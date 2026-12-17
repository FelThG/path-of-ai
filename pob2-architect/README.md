# PoB2 Architect (`pob2-architect`)

Local MCP server + Antigravity skill that connects directly to the user's installed **Path of Building Community (PoE2)** (`lua51.dll` + `zlib1.dll`), **poe.ninja** PoE 2 economy, and **GGG Trade2 API**, without modifying the installed PoB2 directory.

## Architecture
- `src/lua_host.py`: Python `ctypes` host loading `lua51.dll` + LuaJIT `ffi` `zlib1.dll` (`Deflate`/`Inflate`), booting `guia-do-exilado-main`'s `bridge.lua` & `trader_bridge.lua` plus `ai_extensions.lua`.
- `src/ai_extensions.lua`: Rich comfort/sustain metrics, full-path tree node search, allocated node weak-point audit, anoint scanner, item/custom-mod simulation, datamined craft/unique queries, and PoB2 XML/share-code export.
- `src/economy_trade.py`: Live `poe.ninja` PoE 2 economy rates (in Divine/Exalted/Chaos) and GGG Trade2 search/fetch client.
- `src/mcp_server.py`: Pure-stdlib MCP stdio JSON-RPC 2.0 server registered in `~/.gemini/config/mcp_config.json`.
- `tests/test_smoke.py`: End-to-end verification suite (MCP protocol + live Oil Barrage build + economy + craft data + draft export).

## Live Sync With Open PoB2 GUI
- Original `.xml` builds in `Documents\Path of Building (PoE2)\Builds\` are never overwritten.
- `pob2_get_state` checks file `mtime` and auto-reloads if you save changes in PoB2.
- `pob2_save_draft` saves to `Builds\AI_Drafts\<name>.xml` and can copy the PoB2 Share Code to clipboard for instant `Ctrl+V` import in PoB2.
