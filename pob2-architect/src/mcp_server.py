"""MCP stdio server for Path of Building Community (PoE2) + PoE2 Economy & Trade (Token-Optimized)."""

from __future__ import annotations

import copy
import datetime
import hashlib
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
SERVER_VERSION = "0.2.0-alpha.2"

_HOST: Pob2LuaHost | None = None
_LOADED_BUILD_PATH: str | None = None
_LOADED_BUILD_MTIME: float | None = None
_LOADED_BUILD_SHA1: str | None = None
_LOADED_CONTEXT: str = "MAP"
_SESSION_DIRTY: bool = False

# Session-level caches so pob2_render_report & variants auto-attach rich Trade2 / Craft data
# without forcing the LLM to echo multi-kilobyte JSON blobs or raw item_text blocks.
_CACHED_UPGRADES_BY_BUILD: dict[str, dict[str, Any]] = {}
_CACHED_AUDIT_BY_BUILD: dict[str, dict[str, Any]] = {}
_LAST_CRAFT_RESULT: dict[str, Any] | None = None


def _get_host() -> Pob2LuaHost:
    global _HOST
    if _HOST is None:
        _HOST = Pob2LuaHost()
        _HOST.boot()
    return _HOST


def _pick_latest_user_build() -> Path:
    host = _get_host()
    if host.builds_dir.exists():
        user_xmls = [
            p
            for p in host.builds_dir.rglob("*.xml")
            if "AI_Drafts" not in p.parts
        ]
        if user_xmls:
            user_xmls.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            return user_xmls[0]
        all_xmls = sorted(host.builds_dir.rglob("*.xml"), key=lambda p: p.stat().st_mtime, reverse=True)
        if all_xmls:
            return all_xmls[0]
    raise PobHostError("NO_BUILDS_FOUND", "No .xml build files found in Builds directory.", {"builds_dir": str(host.builds_dir)})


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


def _file_sha1(path: Path) -> str:
    h = hashlib.sha1()
    h.update(path.read_bytes())
    return h.hexdigest()[:12]


def _ensure_loaded(
    build: str | None = None,
    context: str | None = None,
    auto_pick_latest: bool = False,
    force_reload_disk: bool = False,
) -> Pob2LuaHost:
    global _LOADED_BUILD_PATH, _LOADED_BUILD_MTIME, _LOADED_BUILD_SHA1, _LOADED_CONTEXT, _SESSION_DIRTY
    host = _get_host()
    target_ctx = (context or _LOADED_CONTEXT or "MAP").upper()
    resolved: Path | None = None
    if build:
        resolved = _resolve_build_path(build)
    elif _LOADED_BUILD_PATH:
        cand = Path(_LOADED_BUILD_PATH)
        if cand.exists():
            resolved = cand
    elif auto_pick_latest:
        resolved = _pick_latest_user_build()
    else:
        raise PobHostError("NO_BUILD_LOADED", "No build loaded yet. Call pob2_analyze_build / pob2_load_build or pass 'build'.")

    mtime = resolved.stat().st_mtime
    sha1 = _file_sha1(resolved)
    needs_load = (
        str(resolved) != _LOADED_BUILD_PATH
        or mtime != _LOADED_BUILD_MTIME
        or sha1 != _LOADED_BUILD_SHA1
        or target_ctx != _LOADED_CONTEXT
        or (force_reload_disk and _SESSION_DIRTY)
    )
    if needs_load:
        host.dispatch_bridge("load_build", {"path": str(resolved), "context": target_ctx})
        _LOADED_BUILD_PATH = str(resolved)
        _LOADED_BUILD_MTIME = mtime
        _LOADED_BUILD_SHA1 = sha1
        _LOADED_CONTEXT = target_ctx
        _SESSION_DIRTY = False
    return host


def _restore_clean_source_build(host: Pob2LuaHost) -> None:
    """Reload the unmodified source XML after multi-tab workspace generation so session state stays clean."""
    global _LOADED_BUILD_MTIME, _LOADED_BUILD_SHA1, _SESSION_DIRTY
    if _LOADED_BUILD_PATH and Path(_LOADED_BUILD_PATH).exists():
        p = Path(_LOADED_BUILD_PATH)
        host.dispatch_bridge("load_build", {"path": str(p), "context": _LOADED_CONTEXT or "MAP"})
        _LOADED_BUILD_MTIME = p.stat().st_mtime
        _LOADED_BUILD_SHA1 = _file_sha1(p)
        _SESSION_DIRTY = False


def _history_file_for(host: Pob2LuaHost, build_path: str | Path) -> Path:
    stem = "".join(c for c in Path(build_path).stem if c not in '<>:"/\\|?*').strip() or "build"
    hdir = host.builds_dir / "AI_Drafts" / ".history"
    hdir.mkdir(parents=True, exist_ok=True)
    return hdir / f"{stem}.json"


def _diff_snapshots(prev: dict[str, Any] | None, cur: dict[str, Any], node_names: dict[int, str] | None = None) -> dict[str, Any]:
    if not prev:
        return {"is_initial": True, "nodes_added": [], "nodes_removed": [], "gear_changes": [], "metric_deltas": {}}
    prev_nodes = set(int(x) for x in (prev.get("alloc_ids") or []))
    cur_nodes = set(int(x) for x in (cur.get("alloc_ids") or []))
    nm = node_names or {}
    added = [{"id": nid, "name": nm.get(nid, f"#{nid}")} for nid in sorted(cur_nodes - prev_nodes)]
    removed = [{"id": nid, "name": nm.get(nid, f"#{nid}")} for nid in sorted(prev_nodes - cur_nodes)]

    prev_gear = prev.get("gear") or {}
    cur_gear = cur.get("gear") or {}
    gear_changes: list[dict[str, str]] = []
    for slot in sorted(set(prev_gear.keys()) | set(cur_gear.keys())):
        pg = prev_gear.get(slot)
        cg = cur_gear.get(slot)
        if pg != cg:
            p_name = (pg or {}).get("name", "Vazio")
            c_name = (cg or {}).get("name", "Vazio")
            notes = []
            if pg and cg and p_name == c_name:
                if pg.get("q") != cg.get("q"):
                    notes.append(f"Q{pg.get('q', 0)}%→Q{cg.get('q', 0)}%")
                if pg.get("runes") != cg.get("runes"):
                    notes.append("Runas: " + ", ".join(cg.get("runes") or []))
                if pg.get("enchants") != cg.get("enchants"):
                    notes.append("Anoint/Enchant: " + ", ".join(cg.get("enchants") or []))
            gear_changes.append({"slot": slot, "from": p_name, "to": c_name, "note": " • ".join(notes)})

    pm = prev.get("metrics") or {}
    cm = cur.get("metrics") or {}
    m_deltas: dict[str, Any] = {}
    for k in ("CombinedDPS", "TotalDotDPS", "TotalEHP", "Life", "EnergyShield", "FireResist", "ColdResist", "LightningResist", "ChaosResist", "Str", "Dex", "Int", "SpiritUnreserved"):
        d = round(float(cm.get(k, 0)) - float(pm.get(k, 0)), 1)
        if abs(d) >= 0.5:
            m_deltas[k] = int(d) if abs(d - round(d)) < 0.05 else d
    return {
        "is_initial": False,
        "nodes_added": added,
        "nodes_removed": removed,
        "gear_changes": gear_changes,
        "metric_deltas": m_deltas,
    }


def _record_build_version(
    host: Pob2LuaHost,
    build_path: str | Path,
    bundle: dict[str, Any],
    sha1: str,
    node_names: dict[int, str] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Persist disk snapshot history under Builds/AI_Drafts/.history/ so re-validations track real evolution."""
    hfile = _history_file_for(host, build_path)
    history: list[dict[str, Any]] = []
    if hfile.exists():
        try:
            loaded = json.loads(hfile.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                history = loaded
        except Exception:
            history = []

    m = bundle.get("metrics") or {}
    gear_snap = {
        str(it.get("slot")): {
            "name": it.get("name") or it.get("baseName") or "",
            "q": int(it.get("quality") or 0),
            "runes": list(it.get("runes") or []),
            "enchants": list(it.get("enchants") or []),
        }
        for it in (bundle.get("equipment") or [])
        if it.get("slot")
    }
    snap_core = {
        "sha1": sha1,
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "level": int(bundle.get("level") or 0),
        "class": bundle.get("className") or "",
        "ascendancy": bundle.get("ascendClassName") or "",
        "alloc_ids": sorted(int(x) for x in (bundle.get("allocated_node_ids") or [])),
        "gear": gear_snap,
        "metrics": {
            k: round(float(m.get(k, 0)), 1)
            for k in ("CombinedDPS", "TotalDotDPS", "TotalEHP", "Life", "EnergyShield", "FireResist", "ColdResist", "LightningResist", "ChaosResist", "Str", "ReqStr", "Dex", "ReqDex", "Int", "ReqInt", "Spirit", "SpiritUnreserved")
        },
    }

    if history and history[-1].get("sha1") == sha1:
        # Exact same XML on disk — do not create a duplicate version
        prev = history[-2] if len(history) >= 2 else None
        cur_entry = history[-1]
        if node_names and cur_entry.get("diff") and not cur_entry["diff"].get("is_initial"):
            cur_entry["diff"] = _diff_snapshots(prev, cur_entry, node_names)
        return cur_entry, history

    prev = history[-1] if history else None
    next_num = (int(prev.get("version_num", 0)) + 1) if prev else 1
    entry = {
        "version_num": next_num,
        "version": f"v{next_num}",
        **snap_core,
        "diff": _diff_snapshots(prev, snap_core, node_names),
    }
    history.append(entry)
    history = history[-20:]
    try:
        hfile.write_text(json.dumps(history, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except Exception:
        pass
    return entry, history


def _copy_to_clipboard(text: str) -> bool:
    if os.name != "nt":
        return False
    try:
        subprocess.run(["clip.exe"], input=text.encode("utf-16-le"), check=True)
        return True
    except Exception:
        return False


def _compact_json_value(val: Any) -> Any:
    """Round high-precision floats and strip null keys to minimize BPE token overhead."""
    if isinstance(val, bool) or val is None or isinstance(val, int):
        return val
    if isinstance(val, float):
        av = abs(val)
        if av >= 100.0:
            r0 = round(val)
            return int(r0) if abs(val - r0) < 0.05 else round(val, 1)
        r0 = round(val)
        if abs(val - r0) < 1e-6:
            return int(r0)
        return round(val, 4) if av < 0.1 else round(val, 2)
    if isinstance(val, list):
        return [_compact_json_value(x) for x in val]
    if isinstance(val, dict):
        return {k: _compact_json_value(v) for k, v in val.items() if v is not None}
    return val


def _expand_variants_with_cached_upgrades(variants: list[dict[str, Any]] | None, build_path: str | None) -> list[dict[str, Any]] | None:
    """Resolve declarative use_upgrade_rank / use_upgrade_slot references in variant items from cached Trade2 picks."""
    if not variants:
        return variants
    cached_up = _CACHED_UPGRADES_BY_BUILD.get(str(build_path or "")) or {}
    swaps = cached_up.get("top_upgrades") or []
    by_rank = {int(u["rank"]): u for u in swaps if u.get("rank") is not None}
    by_slot = {str(u["slot"]).lower(): u for u in swaps if u.get("slot")}

    out_variants = copy.deepcopy(variants)
    for v in out_variants:
        for it in v.get("items") or []:
            if not isinstance(it, dict) or it.get("item_text"):
                continue
            matched = None
            if it.get("use_upgrade_rank") is not None:
                matched = by_rank.get(int(it["use_upgrade_rank"]))
            elif it.get("use_upgrade_slot"):
                matched = by_slot.get(str(it["use_upgrade_slot"]).lower())
            elif it.get("use_cached_upgrade") and it.get("slot"):
                matched = by_slot.get(str(it["slot"]).lower())
            if matched and matched.get("candidate_item_text"):
                it["item_text"] = matched["candidate_item_text"]
                if not it.get("slot"):
                    it["slot"] = matched.get("slot")
    return out_variants


def _summarize_pinnacle_audit(raw_audit: dict[str, Any]) -> dict[str, Any]:
    """Extract high-signal Pinnacle & Spirit numbers without repeating verbose raw PoB tables."""
    pa = raw_audit.get("pinnacle_audit") or {}
    sa = raw_audit.get("spirit_audit") or {}
    sust = pa.get("sustainable_pinnacle_stats") or {}
    emp = pa.get("empowered_pinnacle_stats") or {}
    raw_s = pa.get("raw_stats") or {}
    b_dps = float(sust.get("effective_dps") or 0)
    r_dps = float(raw_s.get("effective_dps") or b_dps)
    infl = ((r_dps - b_dps) / b_dps * 100.0) if (b_dps > 0 and r_dps > b_dps) else 0.0
    return {
        "pinnacle_dps": b_dps,
        "empowered_pinnacle_dps": emp.get("effective_dps"),
        "configured_raw_dps": r_dps,
        "dps_inflation_pct": round(infl, 1),
        "pinnacle_ehp": sust.get("ehp") or sust.get("total_ehp"),
        "dewatered_changes": pa.get("dewatered_changes") or pa.get("changes_applied"),
        "spirit": {
            "total": sa.get("spirit_total") or sa.get("total_spirit"),
            "reserved": sa.get("spirit_reserved") or sa.get("reserved_spirit"),
            "free": sa.get("spirit_unreserved") if sa.get("spirit_unreserved") is not None else sa.get("free_spirit"),
            "reservations": sa.get("reservations") or sa.get("active_reservations"),
        },
        "gap_fixes": raw_audit.get("gap_fixes"),
    }


# ---------------------------------------------------------------------------
# Tool definitions (22 lean, token-optimized tools)
# ---------------------------------------------------------------------------

_ITEM_PATCH_DESC = "Accepts raw item_text OR zero-XML patch {slot, quality?, runes?, anoint?, catalyst?, add_mods?, use_upgrade_rank?}."

TOOLS: list[dict[str, Any]] = [
    {
        "name": "pob2_analyze_build",
        "description": "1-call full diagnostic (auto-picks latest build): MAP/BOSS/Pinnacle stats, standing resists, Spirit, equipped item mods/runes/quality, tune-ups, bottlenecks, top tree paths/refunds/gap-fixes, and top anoints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string"},
                "include_pinnacle_audit": {"type": "boolean"},
                "top_n": {"type": "integer"},
            },
        },
    },
    {
        "name": "pob2_list_builds",
        "description": "List user PoB2 .xml builds sorted by mtime (excludes AI_Drafts unless include_drafts=true).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_drafts": {"type": "boolean"},
                "limit": {"type": "integer"},
            },
        },
    },
    {
        "name": "pob2_load_build",
        "description": "Load a PoE2 build XML into PoB2 and return compact stats, Spirit, skills, and gear.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string"},
                "context": {"type": "string", "enum": ["MAP", "BOSS"]},
                "compact": {"type": "boolean"},
            },
            "required": ["build"],
        },
    },
    {
        "name": "pob2_search_tree",
        "description": "Search unallocated passive nodes/paths ranked by metric (CombinedDPS, TotalEHP, EnergyShield, NetManaSustain, Str, or custom weights).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string"},
                "query": {"type": "string"},
                "max_depth": {"type": "integer"},
                "node_types": {"type": "array", "items": {"type": "string", "enum": ["Notable", "Keystone", "Socket", "Normal", "Mastery", "Ascendancy"]}},
                "eval_mode": {"type": "string", "enum": ["path", "single"]},
                "sort_by": {"type": "string"},
                "weights": {"type": "object"},
                "per_point": {"type": "boolean"},
                "limit": {"type": "integer"},
                "compact": {"type": "boolean"},
            },
        },
    },
    {
        "name": "pob2_audit_allocated_nodes",
        "description": "Find weakest allocated passive nodes to refund (lowest loss per point).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string"},
                "sort_by": {"type": "string"},
                "weights": {"type": "object"},
                "max_refund_cost": {"type": "integer"},
                "limit": {"type": "integer"},
                "compact": {"type": "boolean"},
            },
        },
    },
    {
        "name": "pob2_simulate_tree",
        "description": "Simulate removing/adding passive node IDs (non-destructive unless commit=true).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "remove_node_ids": {"type": "array", "items": {"type": "integer"}},
                "add_node_ids": {"type": "array", "items": {"type": "integer"}},
                "commit": {"type": "boolean"},
                "include_export": {"type": "boolean"},
                "compact": {"type": "boolean"},
            },
        },
    },
    {
        "name": "pob2_scan_anoints",
        "description": "Rank unallocated Notables as Amulet Anoints with Delirium emotion recipes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "sort_by": {"type": "string"},
                "weights": {"type": "object"},
                "limit": {"type": "integer"},
                "compact": {"type": "boolean"},
            },
        },
    },
    {
        "name": "pob2_evaluate_item",
        "description": "Test equipping an item or declarative patch in a slot. " + _ITEM_PATCH_DESC,
        "inputSchema": {
            "type": "object",
            "properties": {
                "slot": {"type": "string"},
                "slot_name": {"type": "string"},
                "item_text": {"type": "string"},
                "quality": {"type": "integer"},
                "runes": {"type": "array", "items": {"type": "string"}},
                "anoint": {"type": "string"},
                "catalyst": {"type": "string"},
                "catalyst_quality": {"type": "integer"},
                "add_mods": {"type": "array", "items": {"type": "string"}},
                "remove_mods_matching": {"type": "array", "items": {"type": "string"}},
                "use_upgrade_rank": {"type": "integer"},
                "commit": {"type": "boolean"},
                "compact": {"type": "boolean"},
            },
        },
    },
    {
        "name": "pob2_test_custom_mods",
        "description": "Test arbitrary PoB2 modifier lines on the loaded build.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mod_lines": {"type": "array", "items": {"type": "string"}},
                "commit": {"type": "boolean"},
                "compact": {"type": "boolean"},
            },
            "required": ["mod_lines"],
        },
    },
    {
        "name": "pob2_skill_report",
        "description": "Get active skill and support gem breakdown.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "pob2_list_uniques",
        "description": "Search PoB2 unique items by keyword or item_type.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "item_type": {"type": "string"},
                "limit": {"type": "integer"},
                "compact": {"type": "boolean"},
            },
        },
    },
    {
        "name": "pob2_query_craft_data",
        "description": "Query PoB2 datamined bases, affix spawn weights for base_name/ilvl, or Runes/Soul Cores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["mods", "bases", "runes"]},
                "pool": {"type": "string", "enum": ["Item", "Exclusive", "Veiled", "Corrupted"]},
                "base_name": {"type": "string"},
                "affix_type": {"type": "string", "enum": ["Prefix", "Suffix"]},
                "ilvl": {"type": "integer"},
                "tag": {"type": "string"},
                "query": {"type": "string"},
                "limit": {"type": "integer"},
            },
        },
    },
    {
        "name": "poe2_get_leagues",
        "description": "List active PoE2 leagues.",
        "inputSchema": {"type": "object", "properties": {"force": {"type": "boolean"}}},
    },
    {
        "name": "poe2_economy_overview",
        "description": "Fetch live PoE2 exchange rates (Divine/Exalted/Chaos) from poe.ninja.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "league": {"type": "string"},
                "category": {"type": "string", "enum": list(economy_trade.NINJA_CATEGORIES)},
                "search": {"type": "string"},
                "limit": {"type": "integer"},
            },
        },
    },
    {
        "name": "poe2_synergy_pack",
        "description": "Query poe2.db synergy package (enablers, sustainers, mitigators) for a Keystone/Unique/Mechanic.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string"},
                "limit_per_role": {"type": "integer"},
            },
            "required": ["target"],
        },
    },
    {
        "name": "pob2_render_report",
        "description": "Render PoE Ninja HTML dashboard (+ Multi-Tab PoB2 XML if variants supplied) in Builds/AI_Drafts/. Auto-attaches cached Trade2 & Craft data when omitted.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string"},
                "report_name": {"type": "string"},
                "extra_notes": {"type": "string"},
                "audit_data": {"type": "object"},
                "craft_data": {"type": "object"},
                "variants": {
                    "type": "array",
                    "description": "{title, reset_tree?, add_node_ids?, remove_node_ids?, items?:[{slot, item_text?, quality?, runes?, anoint?, catalyst?, use_upgrade_rank?}]}",
                    "items": {"type": "object"},
                },
                "copy_share_code": {"type": "boolean"},
                "include_share_code": {"type": "boolean"},
            },
        },
    },
    {
        "name": "pob2_save_workspace_draft",
        "description": "Save Multi-Tab PoB2 XML in Builds/AI_Drafts/ ('Original' on Tab 1 + AI tabs). " + _ITEM_PATCH_DESC,
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string"},
                "workspace_name": {"type": "string"},
                "variants": {"type": "array", "items": {"type": "object"}},
                "copy_share_code": {"type": "boolean"},
                "include_share_code": {"type": "boolean"},
            },
            "required": ["workspace_name", "variants"],
        },
    },
    {
        "name": "pob2_audit_build",
        "description": "Run Pinnacle dewatered boss audit, Spirit reservation check, and optional gap solver.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string"},
                "fix_gaps": {"type": "boolean"},
                "compact": {"type": "boolean"},
            },
        },
    },
    {
        "name": "poe2_curated_upgrades",
        "description": "Find Top-K Trade2 upgrades under budget_divine, physically verified in PoB2 (caches for pob2_render_report & use_upgrade_rank).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "build": {"type": "string"},
                "budget_divine": {"type": "number"},
                "priority": {"type": "string", "enum": ["balanced", "dps", "ehp"]},
                "league": {"type": "string"},
                "live_trade": {"type": "boolean"},
                "top_k": {"type": "integer"},
                "compact": {"type": "boolean"},
            },
        },
    },
    {
        "name": "poe2_craft_odds_plan",
        "description": "Compute PoE2 1.0 crafting sweetspot ilvl, exact hit odds, omen cost comparison, and Buy-vs-Craft plan. Caches result for pob2_render_report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "string"},
                "ilvl": {"type": "integer"},
                "target": {"type": "array", "items": {"type": "string"}},
                "lever": {"type": "string"},
                "omen": {"type": "array", "items": {"type": "string"}},
                "item_text": {"type": "string"},
                "run_full_plan": {"type": "boolean"},
                "league": {"type": "string"},
                "compact": {"type": "boolean"},
            },
            "required": ["base"],
        },
    },
    {
        "name": "poe2_ninja_import",
        "description": "Import a live character from poe.ninja into Builds/AI_Drafts/ or search the poe.ninja meta ladder.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "account_or_url": {"type": "string"},
                "character": {"type": "string"},
                "league": {"type": "string"},
                "skill": {"type": "string"},
                "ascendancy": {"type": "string"},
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
                "queries": {"type": "array", "items": {"type": "string"}},
                "campaign": {"type": "boolean"},
                "act": {"type": "integer"},
            },
            "required": ["queries"],
        },
    },
    # Legacy / redundant tools kept below and filtered out of tools/list to preserve exact 22-tool budget & backward compat
    {"name": "pob2_get_state", "description": "Legacy alias.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "pob2_save_draft", "description": "Legacy alias.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "poe2_trade_upgrade_query", "description": "Legacy alias.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "poe2_craft_advisor", "description": "Legacy alias.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "poe2_lookup", "description": "Legacy alias.", "inputSchema": {"type": "object", "properties": {}}},
]

_LEGACY_HIDDEN_TOOLS = {
    "pob2_get_state",
    "pob2_save_draft",
    "poe2_trade_upgrade_query",
    "poe2_craft_advisor",
    "poe2_lookup",
}
TOOLS = [t for t in TOOLS if t["name"] not in _LEGACY_HIDDEN_TOOLS]


def _handle_tool_call(name: str, args: dict[str, Any]) -> dict[str, Any]:
    global _LAST_CRAFT_RESULT, _SESSION_DIRTY

    if name == "pob2_list_builds":
        host = _get_host()
        include_drafts = bool(args.get("include_drafts", False))
        limit = int(args.get("limit", 15))
        builds = []
        if host.builds_dir.exists():
            for xml_path in sorted(host.builds_dir.rglob("*.xml"), key=lambda p: p.stat().st_mtime, reverse=True):
                if not include_drafts and "AI_Drafts" in xml_path.parts:
                    continue
                rel = str(xml_path.relative_to(host.builds_dir))
                builds.append({
                    "name": rel,
                    "size_kb": round(xml_path.stat().st_size / 1024.0, 1),
                    "modified": int(xml_path.stat().st_mtime),
                })
                if len(builds) >= limit:
                    break
        return {"builds_dir": str(host.builds_dir), "count": len(builds), "builds": builds}

    if name == "pob2_analyze_build":
        # Always force-reload clean disk XML when prior session mutations were committed (prevents stale items/trees!)
        host = _ensure_loaded(args.get("build"), "MAP", auto_pick_latest=True, force_reload_disk=True)
        assert _LOADED_BUILD_PATH is not None
        top_n = int(args.get("top_n", 5))
        lua_diag = host.dispatch_ai("analyze_build_in_lua", {"top_n": top_n})
        state = lua_diag.get("state") or {}
        m_map = state.get("metrics") or {}
        st_res = state.get("standingResistsNoCharms") or {}

        # Quick BOSS snapshot
        host.dispatch_bridge("set_context", {"context": "BOSS"})
        boss_state = host.dispatch_ai("get_full_state", {"compact": True})
        host.dispatch_bridge("set_context", {"context": "MAP"})
        m_boss = boss_state.get("metrics") or m_map

        # Rich bundle for accurate tune-ups & version history snapshot
        bundle = host.dispatch_ai("get_report_bundle", {"name": "diag", "include_tree_graph": False})
        cur_ver, _ = _record_build_version(host, _LOADED_BUILD_PATH, bundle, _LOADED_BUILD_SHA1 or "")
        tuneups = brain_adapter._collect_gear_tuneups(bundle, host)
        bns = report_builder.detect_bottlenecks(
            bundle.get("metrics") or m_map,
            campaign_spirit=bundle.get("campaignSpiritQuests"),
            level=int(state.get("level") or 80),
        )
        # Flag reactive Charm resistance masking if standing resists < 75 while configured >= 75
        if int(st_res.get("active_charms_toggled") or 0) > 0:
            masked = [
                f"{el.replace('Resist', '')} ({st_res.get(el)}% base vs {m_map.get(el)}% c/ Charm)"
                for el in ("FireResist", "ColdResist", "LightningResist")
                if float(st_res.get(el, 75)) < 75 and float(m_map.get(el, 0)) >= 75
            ]
            if masked:
                bns.append({
                    "severity": "MED",
                    "area": "Standing Resists (No Charms)",
                    "msg": "Resistência parada sem buff temporário de Charm abaixo de 75%: " + ", ".join(masked) + ".",
                })
        bonded_n = lua_diag.get("inactive_shaman_bonded_lines")
        if bonded_n:
            bns.append({
                "severity": "INFO",
                "area": "Bonded Runes",
                "msg": f"{bonded_n} linhas 'Bonded:' nas runas só ativam na ascendência Shaman (Wisdom of the Maji); os bônus normais das runas funcionam normalmente.",
            })

        pinnacle_summary = None
        if args.get("include_pinnacle_audit", True):
            try:
                raw_aud = brain_adapter.audit_build_and_gaps(_LOADED_BUILD_PATH, fix_gaps=False)
                _CACHED_AUDIT_BY_BUILD[_LOADED_BUILD_PATH] = raw_aud
                pinnacle_summary = _summarize_pinnacle_audit(raw_aud)
            except Exception as exc:
                pinnacle_summary = {"error": str(exc)}

        return {
            "version": cur_ver.get("version"),
            "timestamp": cur_ver.get("timestamp"),
            "evolution_from_previous": cur_ver.get("diff"),
            "build": {
                "file": Path(_LOADED_BUILD_PATH).name,
                "class": state.get("className"),
                "ascendancy": state.get("ascendClassName"),
                "level": state.get("level"),
                "allocated_nodes": state.get("allocatedNodesCount"),
                "tree_points": state.get("usedTreeNodesCount"),
                "ascendancy_points": state.get("usedAscendancyNodesCount"),
                "weapon1_2h_policy": state.get("weapon1OffhandPolicy"),
            },
            "metrics_map": m_map,
            "boss_headline": {
                "CombinedDPS": m_boss.get("CombinedDPS"),
                "TotalEHP": m_boss.get("TotalEHP"),
                "PhysicalMaximumHitTaken": m_boss.get("PhysicalMaximumHitTaken"),
                "ChaosMaximumHitTaken": m_boss.get("ChaosMaximumHitTaken"),
            },
            "standing_resists_no_charms": st_res,
            "pinnacle": pinnacle_summary,
            "bottlenecks": bns,
            "gear": lua_diag.get("gear"),
            "gear_tuneups": tuneups,
            "skills": state.get("skills"),
            "tree_opportunities": lua_diag.get("tree_opportunities"),
        }

    if name == "pob2_load_build":
        host = _ensure_loaded(args["build"], args.get("context", "MAP"))
        return host.dispatch_ai("get_full_state", {"compact": args.get("compact", True)})

    if name == "pob2_get_state":
        host = _ensure_loaded(auto_pick_latest=True)
        return host.dispatch_ai("get_full_state", {"compact": args.get("compact", True)})

    if name == "pob2_render_report":
        build_arg = args.get("build")
        # Always sync strictly with disk XML so previously applied user edits are never reverted to stale in-memory state
        host = _ensure_loaded(build_arg, "MAP", auto_pick_latest=True, force_reload_disk=True)
        raw_variants = args.get("variants") if isinstance(args.get("variants"), list) else None
        variants = _expand_variants_with_cached_upgrades(raw_variants, _LOADED_BUILD_PATH)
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

        # Record persistent build version snapshot for the unmodified disk Tab 1 ('Original')
        orig_disk_bundle = tabs_bundles[0] if tabs_bundles else map_bundle
        node_names = {int(n["id"]): str(n.get("dn") or f"#{n['id']}") for n in ((tree_graph or {}).get("nodes") or []) if "id" in n}
        cur_ver, ver_history = _record_build_version(host, _LOADED_BUILD_PATH or safe_name, orig_disk_bundle, _LOADED_BUILD_SHA1 or "", node_names=node_names)

        prev_ctx = _LOADED_CONTEXT
        boss_bundle = None
        try:
            host.dispatch_bridge("set_context", {"context": "BOSS"})
            boss_bundle = host.dispatch_ai("get_full_state", {"compact": False})
        finally:
            host.dispatch_bridge("set_context", {"context": prev_ctx})

        if variants:
            _restore_clean_source_build(host)

        econ = None
        try:
            econ = economy_trade.get_economy_overview(category="Currency", limit=5)
        except Exception:
            econ = None

        # Auto-attach session-cached upgrades & crafting data when omitted (saves thousands of LLM echo tokens)
        eff_audit_data = args.get("audit_data") if isinstance(args.get("audit_data"), dict) else None
        if eff_audit_data is None and _LOADED_BUILD_PATH:
            eff_audit_data = _CACHED_UPGRADES_BY_BUILD.get(_LOADED_BUILD_PATH)
        if eff_audit_data is None:
            # Always provide Block A immediate gear tune-ups at zero network cost
            orig_for_tuneups = tabs_bundles[0] if tabs_bundles else map_bundle
            auto_tuneups = brain_adapter._collect_gear_tuneups(orig_for_tuneups, host)
            if auto_tuneups:
                eff_audit_data = {"gear_tuneups": auto_tuneups}

        eff_craft_data = args.get("craft_data") if isinstance(args.get("craft_data"), dict) else _LAST_CRAFT_RESULT

        html_path = drafts_dir / f"{safe_name}_report.html"
        html_content = report_builder.render_html_report(
            map_bundle=map_bundle,
            boss_bundle=boss_bundle,
            economy=econ,
            extra_notes=str(args.get("extra_notes") or ""),
            audit_data=eff_audit_data,
            craft_data=eff_craft_data,
            tabs=tabs_bundles,
            tree_graph=tree_graph,
            version_history=ver_history,
        )
        html_path.write_text(html_content, encoding="utf-8")

        sc = str(map_bundle.get("share_code") or "")
        copied = _copy_to_clipboard(sc) if (args.get("copy_share_code") and sc) else False

        out_res: dict[str, Any] = {
            "html_path": str(html_path),
            "version": cur_ver.get("version"),
            "version_count": len(ver_history),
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
            "share_code_embedded_in_html": bool(sc),
            "share_code_length": len(sc),
            "copied_to_clipboard": copied or None,
        }
        if args.get("include_share_code"):
            out_res["share_code"] = sc
        if workspace_xml_path:
            out_res["workspace_xml_path"] = str(workspace_xml_path)
            out_res["tabs"] = [
                {
                    "tab_title": t.get("tab_title"),
                    "allocatedNodesCount": t.get("allocatedNodesCount"),
                    "CombinedDPS": (t.get("metrics") or {}).get("CombinedDPS"),
                    "TotalEHP": (t.get("metrics") or {}).get("TotalEHP"),
                    "Resists": f"{(t.get('metrics') or {}).get('FireResist',0)}/{(t.get('metrics') or {}).get('ColdResist',0)}/{(t.get('metrics') or {}).get('LightningResist',0)}/{(t.get('metrics') or {}).get('ChaosResist',0)}",
                    "Attrs": f"Str {(t.get('metrics') or {}).get('Str',0)}/{(t.get('metrics') or {}).get('ReqStr',0)}, Dex {(t.get('metrics') or {}).get('Dex',0)}/{(t.get('metrics') or {}).get('ReqDex',0)}, Int {(t.get('metrics') or {}).get('Int',0)}/{(t.get('metrics') or {}).get('ReqInt',0)}",
                }
                for t in (tabs_bundles or [])
            ]
        return out_res

    if name == "pob2_search_tree":
        host = _ensure_loaded(args.get("build"), auto_pick_latest=True)
        return host.dispatch_ai("search_tree_nodes", args)

    if name == "pob2_audit_allocated_nodes":
        host = _ensure_loaded(args.get("build"), auto_pick_latest=True)
        return host.dispatch_ai("audit_allocated_nodes", args)

    if name == "pob2_simulate_tree":
        host = _ensure_loaded(auto_pick_latest=True)
        res = host.dispatch_ai("simulate_tree_mutation", args)
        if args.get("commit"):
            _SESSION_DIRTY = True
        return res

    if name == "pob2_scan_anoints":
        host = _ensure_loaded(auto_pick_latest=True)
        return host.dispatch_ai("scan_anoints", args)

    if name == "pob2_evaluate_item":
        host = _ensure_loaded(auto_pick_latest=True)
        eval_args = dict(args)
        if not eval_args.get("item_text") and (eval_args.get("use_upgrade_rank") or eval_args.get("use_upgrade_slot")):
            expanded = _expand_variants_with_cached_upgrades([{"items": [eval_args]}], _LOADED_BUILD_PATH)
            if expanded and expanded[0].get("items"):
                eval_args = expanded[0]["items"][0]
        res = host.dispatch_ai("evaluate_item_text", eval_args)
        if eval_args.get("commit"):
            _SESSION_DIRTY = True
        return res

    if name == "pob2_test_custom_mods":
        host = _ensure_loaded(auto_pick_latest=True)
        res = host.dispatch_ai("evaluate_custom_mods", args)
        if args.get("commit"):
            _SESSION_DIRTY = True
        return res

    if name == "pob2_save_draft":
        host = _ensure_loaded(auto_pick_latest=True)
        draft_name = "".join(c for c in str(args["draft_name"]) if c not in '<>:"/\\|?*').strip()
        if not draft_name:
            raise PobHostError("INVALID_PARAMS", "draft_name is empty after sanitization")
        exported = host.dispatch_ai("export_build", {"name": draft_name})
        drafts_dir = host.builds_dir / "AI_Drafts"
        drafts_dir.mkdir(parents=True, exist_ok=True)
        out_path = drafts_dir / f"{draft_name}.xml"
        out_path.write_text(exported["xml"], encoding="utf-8")
        copied = _copy_to_clipboard(exported["share_code"]) if args.get("copy_share_code") else False
        return {
            "saved_path": str(out_path),
            "share_code_length": len(exported["share_code"]),
            "share_code": exported["share_code"],
            "copied_to_clipboard": copied,
        }

    if name == "pob2_skill_report":
        host = _ensure_loaded(auto_pick_latest=True)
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
            limit=int(args.get("limit", 15)),
        )

    if name == "poe2_trade_upgrade_query":
        host = _ensure_loaded(auto_pick_latest=True)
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
            limit_per_role=int(args.get("limit_per_role", 5)),
        )

    if name == "poe2_craft_advisor":
        parsed = knowledge_query.parse_pasted_item(args["item_text"])
        try:
            curr = economy_trade.get_economy_overview(
                league=args.get("league"),
                category="Currency",
                limit=8,
            )
            parsed["currency_rates_sample"] = curr.get("items", [])[:6]
        except Exception as exc:
            parsed["currency_rates_error"] = str(exc)
        return parsed

    if name == "pob2_save_workspace_draft":
        host = _ensure_loaded(args.get("build"), "MAP", auto_pick_latest=True)
        if _LOADED_BUILD_PATH:
            host.dispatch_bridge("load_build", {"path": _LOADED_BUILD_PATH, "context": _LOADED_CONTEXT})
        ws_name = "".join(c for c in str(args["workspace_name"]) if c not in '<>:"/\\|?*').strip() or "AI_Workspace"
        variants = _expand_variants_with_cached_upgrades(args.get("variants") or [], _LOADED_BUILD_PATH) or []
        ws = host.dispatch_ai("save_workspace_draft", {
            "name": ws_name,
            "variants": variants,
            "activate_original": False,
        })
        drafts_dir = host.builds_dir / "AI_Drafts"
        drafts_dir.mkdir(parents=True, exist_ok=True)
        out_xml = drafts_dir / f"{ws_name}.xml"
        out_xml.write_text(ws["xml"], encoding="utf-8")
        _restore_clean_source_build(host)

        sc = str(ws.get("share_code") or "")
        copied = _copy_to_clipboard(sc) if (args.get("copy_share_code") and sc) else False
        out_ws: dict[str, Any] = {
            "saved_path": str(out_xml),
            "share_code_length": len(sc),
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
        if args.get("include_share_code"):
            out_ws["share_code"] = sc
        return out_ws

    if name == "pob2_audit_build":
        host = _ensure_loaded(args.get("build"), "BOSS", auto_pick_latest=True)
        assert _LOADED_BUILD_PATH is not None
        raw_res = brain_adapter.audit_build_and_gaps(
            build_path=_LOADED_BUILD_PATH,
            fix_gaps=bool(args.get("fix_gaps", False)),
        )
        _CACHED_AUDIT_BY_BUILD[_LOADED_BUILD_PATH] = raw_res
        if args.get("compact", True) is False:
            return raw_res
        return {
            "loaded_summary": raw_res.get("loaded_summary"),
            **_summarize_pinnacle_audit(raw_res),
        }

    if name == "poe2_curated_upgrades":
        host = _ensure_loaded(args.get("build"), "MAP", auto_pick_latest=True)
        assert _LOADED_BUILD_PATH is not None
        full_up = brain_adapter.curate_trade2_upgrades(
            build_path=_LOADED_BUILD_PATH,
            host=host,
            budget_divine=args.get("budget_divine", 2.0),
            priority=str(args.get("priority") or "balanced"),
            league=str(args.get("league") or "Conquerors of Wraeclast"),
            live_trade=bool(args.get("live_trade", True)),
            top_k=int(args.get("top_k", 3)),
        )
        _CACHED_UPGRADES_BY_BUILD[_LOADED_BUILD_PATH] = full_up
        if args.get("compact", True) is False:
            return full_up
        return brain_adapter.compact_upgrades_for_llm(full_up)

    if name == "poe2_craft_odds_plan":
        full_craft = brain_adapter.calculate_crafting_plan(
            base=str(args["base"]),
            ilvl=int(args.get("ilvl", 82)),
            target=args.get("target"),
            lever=args.get("lever"),
            omen=args.get("omen"),
            item_text=args.get("item_text"),
            run_full_plan=bool(args.get("run_full_plan", True)),
            league=str(args.get("league") or "Conquerors of Wraeclast"),
        )
        _LAST_CRAFT_RESULT = full_craft
        if args.get("compact", True) is False:
            return full_craft
        return brain_adapter.compact_craft_for_llm(full_craft)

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
    _MCP_OUT.write(json.dumps(msg, ensure_ascii=False, separators=(",", ":")) + "\n")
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
                    result = _compact_json_value(_handle_tool_call(tool_name, tool_args))
                    _write_msg({
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, separators=(",", ":"))}],
                            "isError": False,
                        },
                    })
                except Exception as exc:
                    err_payload = _compact_json_value({
                        "error": str(exc),
                        "code": getattr(exc, "code", "TOOL_ERROR"),
                        "details": getattr(exc, "details", None),
                    })
                    _write_msg({
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps(err_payload, ensure_ascii=False, separators=(",", ":"))}],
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
