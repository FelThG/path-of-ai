"""In-process adapter integrating poe2brain's audit, Trade2, Ninja, Crafting, and Knowledge modules into pob2-architect with hard PoB2 physical validation gates and 3-block intelligible upgrade plans."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from typing import Any

from lua_host import DEFAULT_REFS_DIR, Pob2LuaHost, PobHostError

LOCAL_VENV_SITE_PACKAGES = Path(__file__).resolve().parents[1] / ".venv" / "Lib" / "site-packages"
POE2BRAIN_SRC = DEFAULT_REFS_DIR / "poe2brain-ref" / "src"
POE2BRAIN_SITE_PACKAGES = DEFAULT_REFS_DIR / "poe2brain-ref" / ".venv" / "Lib" / "site-packages"

_BOOTSTRAPPED = False


def ensure_brain_ready() -> None:
    """Ensure poe2brain and its isolated dependencies are importable in-process and in child workers."""
    global _BOOTSTRAPPED
    if _BOOTSTRAPPED:
        return
    pp_parts = [
        str(p)
        for p in (LOCAL_VENV_SITE_PACKAGES, POE2BRAIN_SRC, POE2BRAIN_SITE_PACKAGES)
        if p.exists()
    ]
    existing_pp = os.environ.get("PYTHONPATH", "")
    if existing_pp:
        pp_parts.append(existing_pp)
    if pp_parts:
        os.environ["PYTHONPATH"] = os.pathsep.join(pp_parts)

    for p in (LOCAL_VENV_SITE_PACKAGES, POE2BRAIN_SRC, POE2BRAIN_SITE_PACKAGES):
        p_str = str(p)
        if p.exists() and p_str not in sys.path:
            sys.path.insert(0, p_str)
    try:
        from poe2brain.config import GameRealm, get_game_realm, save_game_realm

        if get_game_realm() is None:
            save_game_realm(GameRealm.INTERNATIONAL)
    except Exception:
        pass
    _BOOTSTRAPPED = True


def search_mechanics_knowledge(
    queries: list[str] | str,
    source: str | None = None,
    campaign: bool = False,
    act: int | None = None,
) -> dict[str, Any]:
    """Query synced PoE2 1.0 mechanics, gems, bases, uniques, or campaign guides."""
    ensure_brain_ready()
    from poe2brain.mcp.core_tools import poe2_search_knowledge

    q_arg = [queries] if isinstance(queries, str) else list(queries)
    return poe2_search_knowledge(
        queries=q_arg if len(q_arg) > 1 else None,
        query=q_arg[0] if len(q_arg) == 1 else "",
        source=source,  # type: ignore[arg-type]
        campaign=campaign,
        act=act,
    )


def import_from_poe_ninja(
    account_or_url: str,
    character: str | None = None,
    league: str = "Conquerors of Wraeclast",
    save_dir: Path | None = None,
    full: bool = False,
) -> dict[str, Any]:
    """Import a live PoE2 character from poe.ninja and optionally save its PoB2 XML locally."""
    ensure_brain_ready()
    from poe2brain.mcp.ninja_tools import execute_ninja_character

    res = execute_ninja_character(
        account_or_url=account_or_url,
        character=character,
        league=league,
        load_into_pob=True,
        slot="ninja_import",
        audit=False,
        force_refresh=True,
        full=full,
    )
    snap_path = res.get("snapshot_path")
    if save_dir and snap_path and Path(snap_path).exists():
        save_dir.mkdir(parents=True, exist_ok=True)
        char_name = res.get("character") or character or "NinjaImport"
        safe_name = "".join(c for c in str(char_name) if c not in '<>:"/\\|?*').strip() or "NinjaImport"
        dest = save_dir / f"{safe_name} (PoE Ninja).xml"
        shutil.copyfile(snap_path, dest)
        res["saved_xml_path"] = str(dest)
    return res


def search_poe_ninja_meta(
    league: str = "Conquerors of Wraeclast",
    class_name: str | None = None,
    ascendancy: str | None = None,
    skill: str | None = None,
    keystone: str | None = None,
    sort_by: str | None = "dps",
    limit: int = 10,
) -> dict[str, Any]:
    """Search PoE2 ladder builds on poe.ninja."""
    ensure_brain_ready()
    from poe2brain.mcp.ninja_tools import execute_ninja_search

    return execute_ninja_search(
        league=league,
        class_name=class_name,
        ascendancy=ascendancy,
        skill=skill,
        keystone=keystone,
        sort_by=sort_by,
        limit=limit,
    )


def audit_build_and_gaps(
    build_path: str | Path,
    fix_gaps: bool = False,
) -> dict[str, Any]:
    """Run poe2brain Pinnacle dewatered audit, Spirit breakpoint analysis, and optional rune/gap solver."""
    ensure_brain_ready()
    from poe2brain.mcp.core_tools import poe2_pob_audit
    from poe2brain.mcp.pob_tools import poe2_pob_fix_gaps, poe2_pob_load, poe2_pob_spirit

    src = str(build_path)
    loaded = poe2_pob_load(source=src, slot="architect_audit")
    audit = poe2_pob_audit(slot="architect_audit")
    spirit = poe2_pob_spirit(slot="architect_audit")
    gaps = poe2_pob_fix_gaps(slot="architect_audit", apply=False) if fix_gaps else None
    return {
        "loaded_summary": {
            "class_name": loaded.get("class_name"),
            "ascendancy_name": loaded.get("ascendancy_name"),
            "level": loaded.get("level"),
            "main_skill": loaded.get("main_skill"),
            "import_warnings": loaded.get("import_warnings"),
        },
        "pinnacle_audit": audit,
        "spirit_audit": spirit,
        "gap_fixes": gaps,
    }


def _collect_gear_tuneups(bundle: dict[str, Any], host: Pob2LuaHost) -> list[dict[str, Any]]:
    """Block A: Immediate low-cost improvements on the player's CURRENT equipped items (no item swap)."""
    tuneups: list[dict[str, Any]] = []
    armour_slots = {"Helmet", "Body Armour", "Gloves", "Boots"}
    metrics = bundle.get("metrics") or {}

    # Detect elemental resistance imbalance fixable by swapping an equipped Rune
    res_vals = {
        "Fire": (float(metrics.get("FireResist", 0)), float(metrics.get("FireResistOverCap", 0)), "Desert Rune"),
        "Cold": (float(metrics.get("ColdResist", 0)), float(metrics.get("ColdResistOverCap", 0)), "Glacial Rune"),
        "Lightning": (float(metrics.get("LightningResist", 0)), float(metrics.get("LightningResistOverCap", 0)), "Storm Rune"),
    }
    target_rune_map = {"Fire": "Greater Desert Rune", "Cold": "Greater Glacial Rune", "Lightning": "Greater Storm Rune"}
    uncapped_els = [el for el, (rv, _, _) in res_vals.items() if rv < 75]
    overcapped_els = [el for el, (rv, ov, _) in res_vals.items() if rv >= 75 and ov >= 12]
    if uncapped_els and overcapped_els:
        need_el = uncapped_els[0]
        over_el = overcapped_els[0]
        over_kw = {"Fire": "Fire Resistance", "Cold": "Cold Resistance", "Lightning": "Lightning Resistance"}[over_el]
        for it in bundle.get("equipment") or []:
            slot = str(it.get("slot") or "")
            if slot in armour_slots and not it.get("corrupted"):
                if any(over_kw in str(r) for r in (it.get("runes") or [])):
                    tuneups.append({
                        "kind": "rune",
                        "slot": slot,
                        "item_name": str(it.get("name") or it.get("baseName") or slot),
                        "action_pt": f"Trocar 1 runa de {over_el} por 1x {target_rune_map[need_el]} (+18% {need_el} Res)",
                        "cost_label": f"1x {target_rune_map[need_el]} (~1–2 Ex)",
                        "benefit_pt": f"Aproveita a sobra de {over_el} Res (+{res_vals[over_el][1]:.0f}% overcap) para subir {need_el} Res ({res_vals[need_el][0]:.0f}% → {min(75.0, res_vals[need_el][0]+18):.0f}%).",
                    })
                    break

    for it in bundle.get("equipment") or []:
        slot = str(it.get("slot") or "")
        qual = int(it.get("quality") or 0)
        corrupted = bool(it.get("corrupted"))
        name = str(it.get("name") or it.get("baseName") or slot)
        base = str(it.get("baseName") or "")

        if not corrupted and slot in armour_slots and qual < 20:
            scraps = 20 - qual
            tuneups.append({
                "kind": "quality",
                "slot": slot,
                "item_name": name,
                "action_pt": f"Subir qualidade de {qual}% → 20% ({scraps}x Armourer's Scrap)",
                "cost_label": f"{scraps}x Armourer's Scrap (~1–2 Ex)",
                "benefit_pt": "Aumenta diretamente a defesa base (Armour / Energy Shield / Evasion) do item que você já usa.",
            })
        elif not corrupted and slot == "Weapon 1" and qual < 20:
            whets = 20 - qual
            tuneups.append({
                "kind": "quality",
                "slot": slot,
                "item_name": name,
                "action_pt": f"Subir qualidade da arma de {qual}% → 20% ({whets}x Blacksmith's Whetstone / Arcanist's Etcher)",
                "cost_label": f"{whets}x Whetstone/Etcher (~2–4 Ex)",
                "benefit_pt": "Mais dano físico base ou bônus direto na sua arma principal.",
            })

        if slot == "Amulet" and not corrupted and not (it.get("enchants") or []):
            try:
                anoint_res = host.dispatch_ai("scan_anoints", {"sort_by": "CombinedDPS", "limit": 1, "compact": True})
                top_a = (anoint_res.get("results") or [None])[0]
                if top_a:
                    a_name = top_a.get("name")
                    a_dps = float((top_a.get("delta") or {}).get("CombinedDPS", 0))
                    a_ehp = float((top_a.get("delta") or {}).get("TotalEHP", 0))
                    emotions = ", ".join(top_a.get("recipes") or top_a.get("emotions") or []) or "Distilled Emotions"
                    tuneups.append({
                        "kind": "anoint",
                        "slot": "Amulet",
                        "item_name": f"{name} ({base})",
                        "action_pt": f"Instilar (Anoint) a passiva '{a_name}' no seu Amuleto atual",
                        "cost_label": f"Receita: {emotions}",
                        "benefit_pt": f"Ganho imediato medido no PoB2: +{a_dps:,.0f} DPS / {a_ehp:+,.0f} EHP sem trocar de amuleto.",
                    })
            except Exception:
                pass
    return tuneups[:6]


def _rank_rare_slots_for_upgrade(bundle: dict[str, Any], protect_uniques: bool = True) -> tuple[list[str], list[dict[str, str]]]:
    """Choose the best candidate slots for real Trade2 upgrades while protecting build-enabling Uniques."""
    w1_pol = bundle.get("weapon1OffhandPolicy") or {}
    is_2h = bool(w1_pol.get("is_two_handed"))
    gear_by_slot = {str(it.get("slot")): it for it in (bundle.get("equipment") or [])}
    metrics = bundle.get("metrics") or {}
    need_chaos = float(metrics.get("ChaosResist", 0)) < 45

    protected: list[dict[str, str]] = []
    scored_slots: list[tuple[float, str]] = []
    core_slots = ("Ring 1", "Ring 2", "Helmet", "Boots", "Gloves", "Amulet", "Body Armour", "Belt", "Weapon 1", "Weapon 2")

    for s in core_slots:
        if s == "Weapon 2" and is_2h and w1_pol.get("policy") == "all":
            continue
        it = gear_by_slot.get(s)
        if not it:
            scored_slots.append((100.0, s))
            continue
        rarity = str(it.get("rarity") or "NORMAL").upper()
        if protect_uniques and rarity == "UNIQUE":
            protected.append({
                "slot": s,
                "name": str(it.get("name") or it.get("baseName")),
                "reason_pt": "Unique equipado protegido para não descaracterizar a mecânica da build.",
            })
            continue

        # Score weakness of Rare items: fewer mods, missing Chaos Res when needed, armour/jewelry priority
        explicits = it.get("explicits") or []
        has_chaos = any("chaos resistance" in ln.lower() for ln in explicits + (it.get("implicits") or []))
        score = max(0.0, (6 - len(explicits)) * 12.0)
        if need_chaos and not has_chaos and s in ("Ring 1", "Ring 2", "Helmet", "Boots", "Gloves", "Belt", "Amulet"):
            score += 25.0
        if s in ("Helmet", "Ring 1", "Ring 2", "Boots", "Gloves"):
            score += 10.0
        scored_slots.append((score, s))

    scored_slots.sort(key=lambda x: x[0], reverse=True)
    return [s for _, s in scored_slots], protected


def _format_verdict_pt(slot: str, cur_name: str, new_name: str, price_ex: float, price_div: float, comp: dict[str, Any]) -> str:
    parts = []
    dps_pct = float(comp["dps_pct"])
    ehp_pct = float(comp["ehp_pct"])
    ch_d = float(comp["chaos_delta"])
    es_d = float(comp["es_delta"])
    life_d = float(comp["life_delta"])

    if abs(dps_pct) >= 0.4:
        parts.append(f"DPS {dps_pct:+.1f}% ({comp['dps_delta']:+,.0f})")
    if abs(ehp_pct) >= 0.5:
        parts.append(f"EHP {ehp_pct:+.1f}% ({comp['ehp_delta']:+,.0f})")
    if abs(ch_d) >= 1:
        parts.append(f"Chaos Res {ch_d:+.0f}%")
    if abs(life_d) >= 10:
        parts.append(f"Life {life_d:+.0f}")
    if abs(es_d) >= 15:
        parts.append(f"ES {es_d:+.0f}")
    gains = ", ".join(parts) if parts else "status equilibrados com melhores rolls"
    return (
        f"Trocar '{cur_name}' por '{new_name}' ({price_ex:.0f} Ex / {price_div:.2f} Div) entrega {gains}, "
        f"mantendo Fogo/Gelo/Raio em {comp['resists_after']['fire']:.0f}%/{comp['resists_after']['cold']:.0f}%/{comp['resists_after']['lightning']:.0f}%."
    )


def curate_trade2_upgrades(
    build_path: str | Path,
    host: Pob2LuaHost,
    budget_divine: float | str = 2.0,
    priority: str = "balanced",
    league: str = "Conquerors of Wraeclast",
    live_trade: bool = True,
    top_k: int = 3,
    protect_uniques: bool = True,
    target_slots: list[str] | None = None,
) -> dict[str, Any]:
    """Produce a crystal-clear 3-block upgrade plan (Block A: Current Gear Tune-Ups, Block B: Side-by-Side Real Trade2 Swaps, Block C: Buy vs Craft)."""
    ensure_brain_ready()
    import economy_trade
    from poe2brain.mcp.core_tools import poe2_pob_audit
    from poe2brain.mcp.pob_tools import poe2_pob_load
    from poe2brain.mcp.trade_tools import execute_find_upgrades

    b_div = float(budget_divine)
    div_to_ex = 200.0
    try:
        econ = economy_trade.get_economy_overview(league=league, category="Currency", limit=5)
        div_to_ex = float((econ.get("rates_per_divine") or {}).get("exalted") or 200.0)
    except Exception:
        pass
    total_budget_ex = b_div * div_to_ex

    # Ensure build loaded in both our LuaHost and poe2brain slot
    bundle = host.dispatch_ai("get_report_bundle", {"name": "upgrade_scan", "include_tree_graph": False})
    gear_by_slot = {str(it.get("slot")): it for it in (bundle.get("equipment") or [])}

    poe2_pob_load(source=str(build_path), slot="architect_trade")
    pinnacle_audit = poe2_pob_audit(slot="architect_trade")
    sust_stats = pinnacle_audit.get("sustainable_pinnacle_stats") or {}
    raw_stats = pinnacle_audit.get("raw_stats") or {}
    baseline_dps = float(sust_stats.get("effective_dps") or (bundle.get("metrics") or {}).get("CombinedDPS") or 0)
    raw_dps = float(raw_stats.get("effective_dps") or baseline_dps)
    infl_pct = ((raw_dps - baseline_dps) / baseline_dps * 100.0) if baseline_dps > 0 and raw_dps > baseline_dps else 0.0

    # Block A: Current Gear Tune-Ups (Quality, Runes, Anoint)
    gear_tuneups = _collect_gear_tuneups(bundle, host)

    # Candidate slots for Block B (real Trade2 purchases)
    ranked_slots, protected_uniques = _rank_rare_slots_for_upgrade(bundle, protect_uniques=protect_uniques)
    slots_to_probe = target_slots if target_slots else ranked_slots[: max(top_k + 1, 4)]
    per_slot_cap_ex = max(20.0, round(total_budget_ex / max(1, min(top_k, 3)), 1))

    verified_swaps: list[dict[str, Any]] = []
    rejected_candidates: list[dict[str, Any]] = []

    if live_trade:
        obj = "dps" if priority == "dps" else ("ehp" if priority == "ehp" else None)
        for s_name in slots_to_probe:
            if len(verified_swaps) >= top_k:
                break
            try:
                slot_rep = execute_find_upgrades(
                    equip_slot=s_name,
                    max_exalted=per_slot_cap_ex,
                    slot="architect_trade",
                    objective=obj,
                    curate=True,
                    top_k=3,
                    league=league,
                )
            except Exception as exc:
                rejected_candidates.append({"slot": s_name, "reason": str(exc)})
                continue

            cur_it = gear_by_slot.get(s_name) or {}
            cur_name = str(cur_it.get("name") or cur_it.get("baseName") or "Slot Vazio")
            cur_mods = (cur_it.get("implicits") or []) + (cur_it.get("enchants") or []) + (cur_it.get("runes") or []) + (cur_it.get("explicits") or [])
            fallback_url = slot_rep.get("fallback_search_url") or ""

            best_for_slot: dict[str, Any] | None = None
            for pick in slot_rep.get("top_picks") or []:
                item_text = str(pick.get("pob_item_text") or "").strip()
                if not item_text:
                    continue
                try:
                    sim = host.dispatch_ai(
                        "evaluate_item_text",
                        {"slot_name": s_name, "item_text": item_text, "commit": False, "compact": False},
                    )
                except PobHostError as exc:
                    rejected_candidates.append({"slot": s_name, "title": pick.get("item_name"), "code": exc.code, "reason": exc.message})
                    continue

                if not sim.get("equip_valid", True):
                    rejected_candidates.append({
                        "slot": s_name,
                        "title": pick.get("item_name"),
                        "code": "ATTRIBUTES_NOT_MET",
                        "reason": "; ".join(sim.get("equip_warnings") or []),
                    })
                    continue

                # Ensure no elemental resistance drops below 75% if it was already capped
                base_m = sim.get("baseline") or {}
                after_m = sim.get("after") or {}
                delta_m = sim.get("delta") or {}
                uncapped = any(
                    float(base_m.get(r, 0)) >= 75.0 and float(after_m.get(r, 0)) < 75.0
                    for r in ("FireResist", "ColdResist", "LightningResist")
                )
                if uncapped:
                    rejected_candidates.append({
                        "slot": s_name,
                        "title": pick.get("item_name"),
                        "code": "ELE_RES_UNCAPPED",
                        "reason": "; ".join(sim.get("equip_warnings") or ["Elemental resistance dropped below 75%"]),
                    })
                    continue

                dps_b = float(base_m.get("CombinedDPS", 0))
                dps_a = float(after_m.get("CombinedDPS", 0))
                dps_d = dps_a - dps_b
                dps_pct = (dps_d / dps_b * 100.0) if dps_b > 0 else 0.0
                ehp_b = float(base_m.get("TotalEHP", 0))
                ehp_a = float(after_m.get("TotalEHP", 0))
                ehp_d = ehp_a - ehp_b
                ehp_pct = (ehp_d / ehp_b * 100.0) if ehp_b > 0 else 0.0
                chaos_d = float(after_m.get("ChaosResist", 0)) - float(base_m.get("ChaosResist", 0))

                # Require an actual net improvement in DPS, EHP, or Chaos Resistance!
                if dps_pct < -1.5 and ehp_pct <= 1.0 and chaos_d <= 0:
                    continue
                if dps_pct <= 0.1 and ehp_pct <= 0.5 and chaos_d <= 0:
                    continue

                price_ex = float(pick.get("price_ex") or pick.get("effective_total_cost_ex") or 0)
                price_div = round(price_ex / div_to_ex, 2) if div_to_ex > 0 else 0.0
                comp = {
                    "dps_before": round(dps_b, 1),
                    "dps_after": round(dps_a, 1),
                    "dps_delta": round(dps_d, 1),
                    "dps_pct": round(dps_pct, 2),
                    "ehp_before": round(ehp_b, 1),
                    "ehp_after": round(ehp_a, 1),
                    "ehp_delta": round(ehp_d, 1),
                    "ehp_pct": round(ehp_pct, 2),
                    "life_delta": round(float(delta_m.get("Life", 0)), 1),
                    "es_delta": round(float(delta_m.get("EnergyShield", 0)), 1),
                    "chaos_delta": round(chaos_d, 1),
                    "resists_before": {
                        "fire": round(float(base_m.get("FireResist", 0)), 0),
                        "cold": round(float(base_m.get("ColdResist", 0)), 0),
                        "lightning": round(float(base_m.get("LightningResist", 0)), 0),
                        "chaos": round(float(base_m.get("ChaosResist", 0)), 0),
                    },
                    "resists_after": {
                        "fire": round(float(after_m.get("FireResist", 0)), 0),
                        "cold": round(float(after_m.get("ColdResist", 0)), 0),
                        "lightning": round(float(after_m.get("LightningResist", 0)), 0),
                        "chaos": round(float(after_m.get("ChaosResist", 0)), 0),
                    },
                }
                new_title = str(pick.get("label") or f"{pick.get('item_name') or ''} {pick.get('base_type') or ''}").strip()
                comp["verdict_pt"] = _format_verdict_pt(s_name, cur_name, new_title, price_ex, price_div, comp)

                best_for_slot = {
                    "rank": len(verified_swaps) + 1,
                    "slot": s_name,
                    "title_en": new_title,
                    "estimated_cost_exalted": round(price_ex, 1),
                    "estimated_cost_divine": price_div,
                    "dps_pct": comp["dps_pct"],
                    "ehp_pct": comp["ehp_pct"],
                    "trade_url": pick.get("buy_url") or fallback_url,
                    "fallback_search_url": fallback_url,
                    "seller_account": pick.get("seller_account") or pick.get("account_name") or "",
                    "candidate_item_text": item_text,
                    "pob2_verified": True,
                    "pob2_equip_warnings": sim.get("equip_warnings") or [],
                    "pob2_delta": {
                        "CombinedDPS": comp["dps_delta"],
                        "TotalEHP": comp["ehp_delta"],
                        "ChaosResist": comp["chaos_delta"],
                        "EnergyShield": comp["es_delta"],
                        "Life": comp["life_delta"],
                    },
                    "current_item": {
                        "name": cur_name,
                        "baseName": str(cur_it.get("baseName") or ""),
                        "rarity": str(cur_it.get("rarity") or "RARE"),
                        "quality": int(cur_it.get("quality") or 0),
                        "mods": cur_mods,
                    },
                    "suggested_item": {
                        "name": new_title,
                        "baseName": str(pick.get("base_type") or ""),
                        "rarity": str(pick.get("rarity") or "RARE").upper(),
                        "quality": int(pick.get("quality") or 0),
                        "seller": str(pick.get("seller_account") or ""),
                        "price_ex": round(price_ex, 1),
                        "price_div": price_div,
                        "roll_percentile": pick.get("roll_percentile"),
                        "standout_stats": pick.get("standout_stats") or [],
                        "mods": pick.get("mods") or [ln for ln in item_text.splitlines() if ln and not ln.startswith(("Rarity:", "Item Level:", "LevelReq:", "Implicits:"))][2:],
                        "buy_url": pick.get("buy_url") or fallback_url,
                        "fallback_url": fallback_url,
                    },
                    "comparison": comp,
                }
                break

            if best_for_slot:
                verified_swaps.append(best_for_slot)

    total_spend_ex = round(sum(u["estimated_cost_exalted"] for u in verified_swaps), 1)
    return {
        "league": league,
        "budget_divine": b_div,
        "budget_exalted": round(total_budget_ex, 1),
        "divine_exalted_rate": round(div_to_ex, 1),
        "estimated_spend_exalted": total_spend_ex,
        "estimated_spend_divine": round(total_spend_ex / div_to_ex, 2) if div_to_ex > 0 else 0.0,
        "raw_dps": round(raw_dps, 1),
        "baseline_dps": round(baseline_dps, 1),
        "dps_inflation_pct": round(infl_pct, 1),
        "protected_uniques": protected_uniques,
        "gear_tuneups": gear_tuneups,
        "top_upgrades": verified_swaps,
        "rejected_candidates": rejected_candidates,
    }


def calculate_crafting_plan(
    base: str,
    ilvl: int = 82,
    target: list[str] | str | None = None,
    lever: str | None = None,
    omen: list[str] | str | None = None,
    block: list[str] | str | None = None,
    item_text: str | None = None,
    compare_omens: bool = True,
    run_full_plan: bool = True,
    league: str = "Conquerors of Wraeclast",
) -> dict[str, Any]:
    """Compute exact PoE2 1.0 crafting odds, ilvl sweetspot, omen comparison, and Buy-vs-Craft verdict."""
    ensure_brain_ready()
    from poe2brain.mcp.crafting_tools import (
        execute_craft_mods,
        execute_craft_odds,
        execute_craft_plan,
        execute_craft_sweetspot,
    )

    out: dict[str, Any] = {"base": base, "ilvl": ilvl, "target": target}
    if target:
        try:
            sw = execute_craft_sweetspot(base=base, target=target)
            out["sweetspot"] = sw
        except Exception as exc:
            out["sweetspot_error"] = str(exc)
            sw = {}
        try:
            odds_res = execute_craft_odds(
                base=base,
                ilvl=ilvl,
                lever=lever or "exalt",
                target=target,
                omen=omen,
                block=block,
                item_text=item_text,
                compare_omens=compare_omens,
                league=league,
            )
            out["odds"] = odds_res
        except Exception as exc:
            out["odds_error"] = str(exc)
            odds_res = {}
        if run_full_plan:
            try:
                out["plan"] = execute_craft_plan(
                    base=base,
                    ilvl=ilvl,
                    target=target,
                    item_text=item_text,
                    league=league,
                    sims=1500,
                )
            except Exception as exc:
                out["plan_error"] = str(exc)

        # Build human-readable Portuguese summary for Block C
        opt_ilvl = sw.get("optimal_ilvl") or ilvl
        hit_pct = float(sw.get("optimal_hit_probability_pct") or sw.get("ilvl82_hit_probability_pct") or 0)
        exp_att = float(sw.get("optimal_expected_attempts") or 0)
        lever_lbl = str(odds_res.get("lever") or lever or "Exalted Orb")
        tgt_lbl = str(odds_res.get("target") or ", ".join(target if isinstance(target, list) else [str(target)]))
        out["summary_pt"] = {
            "base": base,
            "optimal_ilvl": opt_ilvl,
            "target_label": tgt_lbl,
            "lever_label": lever_lbl,
            "hit_pct": round(hit_pct, 2),
            "expected_attempts": round(exp_att, 1),
            "estimated_raw_ex": round(exp_att, 0) if "exalt" in lever_lbl.lower() else None,
        }
    else:
        out["mod_pool"] = execute_craft_mods(base=base, ilvl=ilvl)
    return out


def compact_upgrades_for_llm(full_data: dict[str, Any]) -> dict[str, Any]:
    """Strip duplicated raw item texts & current/suggested mod copies from LLM context while keeping full data cached for pob2_render_report."""
    lean_swaps = []
    for u in full_data.get("top_upgrades") or []:
        sug = u.get("suggested_item") or {}
        comp = u.get("comparison") or {}
        lean_swaps.append({
            "rank": u.get("rank"),
            "slot": u.get("slot"),
            "title_en": u.get("title_en"),
            "baseName": sug.get("baseName"),
            "estimated_cost_exalted": u.get("estimated_cost_exalted"),
            "estimated_cost_divine": u.get("estimated_cost_divine"),
            "dps_pct": u.get("dps_pct"),
            "ehp_pct": u.get("ehp_pct"),
            "pob2_verified": u.get("pob2_verified"),
            "pob2_delta": u.get("pob2_delta"),
            "verdict_pt": comp.get("verdict_pt"),
            "mods": sug.get("mods"),
            "trade_url": u.get("trade_url"),
        })
    return {
        "cached_for_report": True,
        "league": full_data.get("league"),
        "budget_divine": full_data.get("budget_divine"),
        "budget_exalted": full_data.get("budget_exalted"),
        "divine_exalted_rate": full_data.get("divine_exalted_rate"),
        "estimated_spend_exalted": full_data.get("estimated_spend_exalted"),
        "estimated_spend_divine": full_data.get("estimated_spend_divine"),
        "raw_dps": full_data.get("raw_dps"),
        "baseline_dps": full_data.get("baseline_dps"),
        "dps_inflation_pct": full_data.get("dps_inflation_pct"),
        "protected_uniques": [f"{p.get('slot')}: {p.get('name')}" for p in (full_data.get("protected_uniques") or [])],
        "gear_tuneups": full_data.get("gear_tuneups"),
        "top_upgrades": lean_swaps,
        "rejected_candidates": (full_data.get("rejected_candidates") or [])[:4],
    }


def compact_craft_for_llm(full_data: dict[str, Any]) -> dict[str, Any]:
    """Return a concise crafting odds/sweetspot/plan summary to the LLM while caching full_data for pob2_render_report."""
    if "mod_pool" in full_data:
        mp = full_data.get("mod_pool") or {}
        if isinstance(mp, dict):
            trimmed_mp = {k: (v[:15] if isinstance(v, list) else v) for k, v in mp.items()}
        else:
            trimmed_mp = mp
        return {"base": full_data.get("base"), "ilvl": full_data.get("ilvl"), "mod_pool": trimmed_mp}

    sw = full_data.get("sweetspot") or {}
    odds = full_data.get("odds") or {}
    plan = full_data.get("plan") or {}
    lean_sw = {
        k: sw[k]
        for k in ("optimal_ilvl", "recommended_ilvl", "optimal_hit_probability_pct", "optimal_expected_attempts", "ilvl82_hit_probability_pct")
        if k in sw
    } if isinstance(sw, dict) else sw
    lean_odds: dict[str, Any] = {}
    if isinstance(odds, dict):
        for k in ("target", "lever", "hit_probability_pct", "expected_attempts", "expected_cost_ex", "recommendation"):
            if k in odds:
                lean_odds[k] = odds[k]
        if isinstance(odds.get("omen_comparison"), list):
            lean_odds["omen_comparison"] = odds["omen_comparison"][:4]
    lean_plan: Any = None
    if isinstance(plan, dict) and plan:
        lean_plan = {
            k: (plan[k][:6] if isinstance(plan[k], list) else plan[k])
            for k in ("steps", "total_expected_cost_ex", "total_expected_cost_div", "summary", "verdict")
            if k in plan
        }
    out: dict[str, Any] = {
        "cached_for_report": True,
        "base": full_data.get("base"),
        "ilvl": full_data.get("ilvl"),
        "target": full_data.get("target"),
        "summary_pt": full_data.get("summary_pt"),
    }
    if lean_sw:
        out["sweetspot"] = lean_sw
    if lean_odds or "odds" in full_data:
        out["odds"] = lean_odds or odds
    if lean_plan:
        out["plan"] = lean_plan
    for err_k in ("sweetspot_error", "odds_error", "plan_error"):
        if err_k in full_data:
            out[err_k] = full_data[err_k]
    return out
