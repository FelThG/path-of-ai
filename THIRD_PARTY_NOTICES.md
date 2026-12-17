# Third-Party Notices & Attribution

PathOfAI (`poe2-build-architect`) integrates with and builds upon the following open-source projects:

1. **Path of Building Community (PoE2)** — MIT License
   - Repository: https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2
   - Used at runtime from the user's local installation (`%APPDATA%\Path of Building Community (PoE2)`) for headless LuaJIT build calculations and `TreeData/1_0` passive tree coordinates/sprites.

2. **Guia do Exilado (`lua_bridge/`)** — MIT License
   - Copyright (c) 2026 Guia do Exilado contributors (https://github.com/zahduk/guia-do-exilado)
   - Files under `pob2-architect/src/lua_bridge/` (`bridge.lua`, `pob_headless_wrapper.lua`, `pob_simplegraphic.def.lua`, `trader_bridge.lua`, `worker_init.lua`) are distributed under the MIT License:
     Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files to deal in the Software without restriction, subject to the MIT copyright and permission notice.

3. **poe2brain** — GPL-3.0-only (installed via `pip` from upstream Git repository)
   - Copyright (C) 2026 lifan-builds (https://github.com/lifan-builds/poe2brain)
   - Installed as an external Python package via `requirements.txt` for synced PoE2 1.0 mechanics, crafting probability solvers, `poe.ninja` imports, and Trade2 value discovery.

Path of Exile 2 game data and item/passive artwork remain copyright (c) Grinding Gear Games.
