"""Self-contained PoE-Ninja-faithful HTML dashboard + compact Markdown summary for PathOfAI (PoB2 1.0)."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

import icon_resolver


RARITY_COLORS = {
    "UNIQUE": "#af6025",
    "RARE": "#e5d25c",
    "MAGIC": "#7f8cff",
    "NORMAL": "#9aa4b2",
}

ASSETS_PUBLIC_DIR = Path(__file__).resolve().parents[2] / "_refs" / "guia-do-exilado-main" / "renderer" / "public"


def _esc(val: Any) -> str:
    return html.escape(str(val or ""))


def _fmt_num(val: float | int | None, decimals: int = 0) -> str:
    if val is None:
        return "0"
    if decimals == 0:
        return f"{round(float(val)):,}"
    return f"{float(val):,.{decimals}f}"


def _fmt_short(val: float | int | None) -> str:
    v = float(val or 0)
    if abs(v) >= 1_000_000:
        return f"{v / 1_000_000:.2f}M"
    if abs(v) >= 10_000:
        return f"{v / 1_000:.0f}k"
    if abs(v) >= 1_000:
        return f"{v / 1_000:.1f}k"
    return f"{v:.0f}"


def _resolve_item_icon(item: dict[str, Any]) -> str:
    return icon_resolver.resolve_item_icon(item)


def _resolve_gem_icon(gem_name: str) -> str:
    return icon_resolver.resolve_gem_icon(gem_name)


def _resolve_ascendancy_portrait(asc_name: str) -> str:
    return icon_resolver.resolve_ascendancy_portrait(asc_name)


def _resolve_node_icon(icon_path: str) -> str:
    return icon_resolver.resolve_passive_node_icon(icon_path)


def detect_bottlenecks(
    metrics: dict[str, Any],
    campaign_spirit: dict[str, Any] | None = None,
    level: int = 80,
) -> list[dict[str, str]]:
    """Automatically flag gameplay, defence, sustain, and attribute bottlenecks."""
    issues: list[dict[str, str]] = []
    for res in ("FireResist", "ColdResist", "LightningResist"):
        val = float(metrics.get(res, 0))
        if val < 75:
            issues.append({"severity": "HIGH", "area": res, "msg": f"{res} em {val:.0f}% (abaixo do cap de 75%)."})
    chaos_res = float(metrics.get("ChaosResist", 0))
    if chaos_res < 50:
        issues.append({
            "severity": "HIGH" if chaos_res <= 10 else "MED",
            "area": "ChaosResist",
            "msg": f"Chaos Resistance em {chaos_res:.0f}% (Chaos Max Hit: {_fmt_num(metrics.get('ChaosMaximumHitTaken'))}).",
        })
    net_mana = float(metrics.get("NetManaSustain", 0))
    if net_mana < 0:
        issues.append({
            "severity": "HIGH",
            "area": "Mana Sustain",
            "msg": (
                f"Déficit de Mana de {net_mana:.1f}/s (Gasto {metrics.get('ManaPerSecondCost', 0):.1f}/s vs "
                f"Regen+Leech {float(metrics.get('ManaRegenRecovery', 0)) + float(metrics.get('ManaLeechGainRate', 0)):.1f}/s)."
            ),
        })

    spirit_unres = float(metrics.get("SpiritUnreserved", 0))
    spirit_tot = float(metrics.get("Spirit", 0))
    cs = campaign_spirit or {}
    missing_spirit = float(cs.get("missingTotal", 0))
    auto_cnt = int(cs.get("autoEnabledCount", 0))
    eff_unres = float(cs.get("effectiveSpiritUnreserved", spirit_unres + missing_spirit))
    eff_tot = float(cs.get("effectiveSpirit", spirit_tot + missing_spirit))

    if auto_cnt > 0:
        issues.append({
            "severity": "INFO",
            "area": "Quests de Campanha",
            "msg": f"{auto_cnt} recompensas fixas da campanha estavam desmarcadas no XML original e foram ativadas automaticamente (Spirit real: {eff_tot:.0f}, livre: {eff_unres:+.0f}).",
        })
    elif spirit_unres < 0 and level >= 65 and missing_spirit > 0 and eff_unres >= 0:
        issues.append({
            "severity": "INFO",
            "area": "Spirit (PoB2 Config)",
            "msg": f"Spirit real no jogo é {eff_unres:+.0f}/{eff_tot:.0f} (+{missing_spirit:.0f} das quests permanentes).",
        })
    if eff_unres < 0:
        issues.append({
            "severity": "HIGH",
            "area": "Spirit",
            "msg": f"Spirit negativo ({eff_unres:.0f}/{eff_tot:.0f}) — revise reservas ativas.",
        })

    es = float(metrics.get("EnergyShield", 0))
    es_regen = float(metrics.get("EnergyShieldRegenRecovery", 0))
    if es >= 300 and es_regen == 0:
        issues.append({
            "severity": "INFO",
            "area": "ES Recovery",
            "msg": f"ES Regen = 0/s (depende de Recharge {metrics.get('EnergyShieldRecharge', 0):.1f}/s com delay {metrics.get('EnergyShieldRechargeDelay', 0):.2f}s).",
        })
    for stat, req in (("Str", "ReqStr"), ("Dex", "ReqDex"), ("Int", "ReqInt")):
        margin = float(metrics.get(stat, 0)) - float(metrics.get(req, 0))
        if margin < 0:
            issues.append({"severity": "HIGH", "area": stat, "msg": f"{stat} insuficiente ({metrics.get(stat, 0):.0f} < req {metrics.get(req, 0):.0f})."})
        elif margin <= 5:
            issues.append({"severity": "MED", "area": stat, "msg": f"Margem mínima em {stat} ({metrics.get(stat, 0):.0f} vs req {metrics.get(req, 0):.0f})."})
    return issues


def _build_item_tooltip(item: dict[str, Any]) -> str:
    rarity = str(item.get("rarity") or "NORMAL").upper()
    color = RARITY_COLORS.get(rarity, "#c8c8c8")
    parts = [
        f'<div class="tt-head" style="border-bottom:1px solid {color};">',
        f'<div class="tt-name" style="color:{color};">{_esc(item.get("name") or item.get("baseName"))}</div>',
        f'<div class="tt-base">{_esc(item.get("baseName"))} • Q{item.get("quality", 0)}%</div>',
        '</div>',
    ]
    for css_cls, key in (
        ("mod-rune", "runes"),
        ("mod-enchant", "enchants"),
        ("mod-implicit", "implicits"),
        ("mod-explicit", "explicits"),
    ):
        lines = item.get(key) or []
        if lines:
            parts.append(f'<div class="{css_cls}">' + "".join(f"<div>{_esc(ln)}</div>" for ln in lines) + "</div>")
    if item.get("corrupted"):
        parts.append('<div class="mod-corrupt">Corrupted</div>')
    return "".join(parts)


def _render_pd_slot(slot_key: str, item: dict[str, Any] | None, grid_area: str, align_tt: str = "center") -> str:
    if not item:
        return f'<div class="pd-slot pd-empty" style="grid-area:{grid_area};" title="{_esc(slot_key)} (Vazio)"></div>'
    rarity = str(item.get("rarity") or "NORMAL").upper()
    color = RARITY_COLORS.get(rarity, "#4a5568")
    icon_url = _resolve_item_icon(item)
    icon_html = f'<img src="{_esc(icon_url)}" alt="{_esc(item.get("baseName"))}" class="pd-img">' if icon_url else '<span class="pd-txt-fallback">?</span>'
    sockets = int(item.get("sockets") or 0)
    runes_count = len(item.get("runes") or [])
    dots = "".join(
        f'<span class="sock-dot {"sock-filled" if i < runes_count else ""}"></span>'
        for i in range(max(sockets, runes_count))
    )
    dots_html = f'<div class="pd-socks">{dots}</div>' if dots else ""
    tooltip_html = _build_item_tooltip(item)
    return (
        f'<div class="pd-slot" style="grid-area:{grid_area}; border-color:{color}88;" tabindex="0">'
        f'{icon_html}{dots_html}'
        f'<div class="pd-tooltip tt-{align_tt}">{tooltip_html}</div>'
        f'</div>'
    )


def _render_tab_pane(
    bundle: dict[str, Any],
    tab_idx: int,
    orig_bundle: dict[str, Any] | None,
    boss_metrics: dict[str, Any] | None,
) -> str:
    m = bundle.get("metrics") or {}
    om = (orig_bundle.get("metrics") if orig_bundle and tab_idx > 0 else None) or None
    cs = bundle.get("campaignSpiritQuests") or {}
    lvl = int(bundle.get("level") or 80)

    def _delta_pill(key: str, pct: bool = False, suffix: str = "") -> str:
        if not om:
            return ""
        cur_v = float(m.get(key, 0))
        old_v = float(om.get(key, 0))
        diff = cur_v - old_v
        if abs(diff) < 0.5:
            return ""
        cls = "d-pos" if diff > 0 else "d-neg"
        if pct and old_v > 0:
            return f' <span class="{cls}">({(diff / old_v) * 100:+.1f}%)</span>'
        return f' <span class="{cls}">({diff:+.0f}{suffix})</span>'

    gear_list = bundle.get("equipment") or []
    gear_by_slot: dict[str, dict[str, Any]] = {str(it.get("slot")): it for it in gear_list}
    w1_pol = bundle.get("weapon1OffhandPolicy") or {}
    w2_shadow = ""
    if not gear_by_slot.get("Weapon 2") and w1_pol.get("is_two_handed") and gear_by_slot.get("Weapon 1"):
        w1_icon = _resolve_item_icon(gear_by_slot["Weapon 1"])
        if w1_icon:
            w2_shadow = (
                f'<div class="pd-slot pd-2h-shadow" style="grid-area:w2;" title="Ocupado por Arma 2H ({_esc(w1_pol.get("weapon1_base"))})">'
                f'<img src="{_esc(w1_icon)}" class="pd-img" style="opacity:.22;filter:grayscale(1);"></div>'
            )
    w2_html = w2_shadow or _render_pd_slot("Weapon 2", gear_by_slot.get("Weapon 2"), "w2", "right")

    paperdoll_html = (
        '<div class="ws-row">'
        '<div class="ws-group"><span class="ws-pill ws-active">I</span><span class="ws-pill">II</span></div>'
        '<div class="ws-group"><span class="ws-pill ws-active">I</span><span class="ws-pill">II</span></div>'
        '</div>'
        '<div class="pd-board">'
        + _render_pd_slot("Weapon 1", gear_by_slot.get("Weapon 1"), "w1", "left")
        + _render_pd_slot("Helmet", gear_by_slot.get("Helmet"), "helm", "center")
        + w2_html
        + '<div class="pd-slot pd-empty" style="grid-area:padL;opacity:.28;"></div>'
        + _render_pd_slot("Ring 1", gear_by_slot.get("Ring 1"), "ring1", "left")
        + _render_pd_slot("Body Armour", gear_by_slot.get("Body Armour"), "body", "center")
        + _render_pd_slot("Amulet", gear_by_slot.get("Amulet"), "amulet", "right")
        + _render_pd_slot("Ring 2", gear_by_slot.get("Ring 2"), "ring2", "right")
        + _render_pd_slot("Gloves", gear_by_slot.get("Gloves"), "gloves", "left")
        + _render_pd_slot("Belt", gear_by_slot.get("Belt"), "belt", "center")
        + _render_pd_slot("Boots", gear_by_slot.get("Boots"), "boots", "right")
        + _render_pd_slot("Flask 1", gear_by_slot.get("Flask 1"), "flask1", "left")
        + _render_pd_slot("Charm 1", gear_by_slot.get("Charm 1"), "charm1", "center")
        + _render_pd_slot("Charm 2", gear_by_slot.get("Charm 2"), "charm2", "center")
        + _render_pd_slot("Charm 3", gear_by_slot.get("Charm 3"), "charm3", "center")
        + _render_pd_slot("Flask 2", gear_by_slot.get("Flask 2"), "flask2", "right")
        + '</div>'
    )

    jewel_slots = [s for s in sorted(gear_by_slot) if "Jewel" in s or "Socket" in s]
    jewels_html = ""
    if jewel_slots:
        j_items = []
        for js in jewel_slots:
            it = gear_by_slot[js]
            color = RARITY_COLORS.get(str(it.get("rarity") or "NORMAL").upper(), "#9aa4b2")
            j_icon = _resolve_item_icon(it)
            img = f'<img src="{_esc(j_icon)}" class="jewel-img" alt="">' if j_icon else ""
            short_n = str(it.get("name") or it.get("baseName") or "").split(",")[0]
            j_items.append(
                f'<div class="jewel-tile" tabindex="0" style="border-color:{color}77;">'
                f'<div class="jewel-box">{img}</div>'
                f'<div class="jewel-lbl">{_esc(short_n)}</div>'
                f'<div class="pd-tooltip tt-left">{_build_item_tooltip(it)}</div>'
                f'</div>'
            )
        jewels_html = f'<div class="subsec-title">BASE JEWELS</div><div class="jewels-row">{"".join(j_items)}</div>'

    # Main Skills with PoE Ninja damage-type bar
    ms_list = bundle.get("main_skills_calc") or []
    main_skill_cards = []
    dmg_colors = {
        "Physical": "#9ca3af",
        "Fire": "#ef4444",
        "Cold": "#3b82f6",
        "Lightning": "#eab308",
        "Chaos": "#d946ef",
    }
    for ms in ms_list[:4]:
        gname = str(ms.get("name") or "Skill")
        gicon = _resolve_gem_icon(gname)
        img_tag = f'<img src="{_esc(gicon)}" class="ms-ico" alt="">' if gicon else '<div class="ms-ico-fb"></div>'
        shares = ms.get("damage_shares") or {}
        segs = "".join(
            f'<span style="width:{float(shares.get(dt, 0)):.1f}%;background:{col};"></span>'
            for dt, col in dmg_colors.items()
            if float(shares.get(dt, 0)) > 0
        )
        if not segs:
            segs = '<span style="width:100%;background:#64748b;"></span>'
        spd = float(ms.get("speed") or 0)
        crit_c = float(ms.get("crit_chance") or 0)
        crit_m = float(ms.get("crit_multi") or 1) * 100 if float(ms.get("crit_multi") or 0) <= 15 else float(ms.get("crit_multi") or 0)
        hit_c = float(ms.get("hit_chance") or 100)
        aoe = float(ms.get("aoe_radius") or 0)
        aoe_txt = f" • {aoe:.1f}m radius" if aoe > 0 else ""
        main_skill_cards.append(
            f'<div class="ms-card {"ms-main" if ms.get("is_main") else ""}">'
            f'{img_tag}'
            f'<div class="ms-info">'
            f'<div class="ms-name">{_esc(gname)}</div>'
            f'<div class="ms-metrics"><span class="c-teal">{spd:.1f}</span>/s • '
            f'<span class="c-teal">{crit_c:.0f}%</span> / <span class="c-teal">{crit_m:.0f}%</span> crit • '
            f'<span class="c-teal">{hit_c:.0f}%</span> hit{_esc(aoe_txt)}</div>'
            f'</div>'
            f'<div class="ms-right">'
            f'<div class="ms-dps">{_esc(_fmt_short(ms.get("dps")))}</div>'
            f'<div class="ms-dmgbar">{segs}</div>'
            f'</div></div>'
        )

    eff_spirit = float(cs.get("effectiveSpirit", m.get("Spirit", 0)))
    eff_unres = float(cs.get("effectiveSpiritUnreserved", m.get("SpiritUnreserved", 0)))
    spirit_txt = f"{eff_spirit:.0f} ({eff_unres:+.0f} livre)"
    life_rec = float(m.get("LifeRegenRecovery", 0)) + float(m.get("LifeLeechGainRate", 0))

    # Ascendancy & Keystones 3-col cards with official PoB2 cropped medallion icons
    asc_ks = bundle.get("ascendancy_and_keystones") or []
    asc_ks_cards = []
    for ak in asc_ks:
        is_ks = ak.get("kind") == "Keystone"
        b_cls = "ak-badge-ks" if is_ks else "ak-badge-asc"
        b_txt = "Keystone" if is_ks else f"Ascendancy • {ak.get('ascendancyName') or ''}"
        n_ico = _resolve_node_icon(str(ak.get("icon") or ""))
        ico_tag = f'<img src="{_esc(n_ico)}" class="ak-ico" alt="">' if n_ico else ""
        lines_html = "".join(f'<div class="ak-line">{_esc(ln)}</div>' for ln in (ak.get("stats") or []))
        asc_ks_cards.append(
            f'<div class="ak-card">'
            f'<div class="ak-header">{ico_tag}<div>'
            f'<div class="ak-top"><span class="{b_cls}">{_esc(b_txt)}</span></div>'
            f'<div class="ak-name">{_esc(ak.get("name"))}</div>'
            f'</div></div>'
            f'<div class="ak-stats">{lines_html}</div>'
            f'</div>'
        )
    if not asc_ks_cards:
        asc_ks_cards.append('<div class="muted">Nenhuma Ascendancy ou Keystone alocada.</div>')

    boss_dps_note = ""
    if tab_idx == 0 and boss_metrics:
        boss_dps_note = f"BOSS: {_fmt_short(boss_metrics.get('CombinedDPS'))}"
    else:
        boss_dps_note = f"DPS: {_fmt_short(m.get('CombinedDPS'))}"

    disp = "" if tab_idx == 0 else "display:none;"
    return f"""
  <div class="tab-pane" data-tab-idx="{tab_idx}" style="{disp}">
    <div class="main-grid">
      <div class="panel">
        <div class="panel-head"><span>Equipment</span><span class="muted" style="font-weight:400;font-size:11px;">{_esc(bundle.get('itemSetTitle') or 'Original')} • Hover para ver mods</span></div>
        <div class="panel-body">
          {paperdoll_html}
          {jewels_html}
        </div>
      </div>

      <div class="panel">
        <div class="panel-head"><span>Stats</span><span class="muted" style="font-weight:400;font-size:11px;">{_esc(boss_dps_note)}{_delta_pill('CombinedDPS', pct=True)}</span></div>
        <div class="panel-body">
          <div class="subsec-title" style="margin-top:0;">CHARACTER</div>
          <div class="stat-row"><span class="stat-lbl">Attributes</span><span class="stat-val"><span class="c-str">{m.get('Str',0):.0f}</span> / <span class="c-dex">{m.get('Dex',0):.0f}</span> / <span class="c-int">{m.get('Int',0):.0f}</span></span></div>
          <div class="stat-row"><span class="stat-lbl">Movement Speed</span><span class="stat-val">{float(m.get('EffectiveMovementSpeedMod',1))*100:.0f}%</span></div>
          <div class="stat-row"><span class="stat-lbl">Spirit</span><span class="stat-val c-good">{_esc(spirit_txt)}</span></div>

          <div class="subsec-title">DEFENSIVE</div>
          <div class="stat-row"><span class="stat-lbl">Life</span><span class="stat-val">{_fmt_num(m.get('Life'))}{_delta_pill('Life')}</span></div>
          <div class="stat-row"><span class="stat-lbl">Energy shield</span><span class="stat-val">{_fmt_num(m.get('EnergyShield'))}{_delta_pill('EnergyShield')}</span></div>
          <div class="stat-row"><span class="stat-lbl">Mana</span><span class="stat-val">{_fmt_num(m.get('Mana'))}{_delta_pill('Mana')}</span></div>
          <div class="stat-row"><span class="stat-lbl">Armour</span><span class="stat-val">{_fmt_num(m.get('Armour'))}{_delta_pill('Armour')}</span></div>
          <div class="stat-row"><span class="stat-lbl">Damage Reduction</span><span class="stat-val">{m.get('PhysicalDamageReduction',0):.0f}% / {m.get('EffectiveBlockChance',0):.0f}% blk</span></div>
          <div class="stat-row"><span class="stat-lbl">Evasion rating</span><span class="stat-val">{_fmt_num(m.get('Evasion'))} ({m.get('EvadeChance',0):.0f}%)</span></div>
          <div class="stat-row"><span class="stat-lbl">Resistances</span><span class="stat-val"><span class="c-str">{m.get('FireResist',0):.0f}%</span> / <span class="c-int">{m.get('ColdResist',0):.0f}%</span> / <span class="c-gold">{m.get('LightningResist',0):.0f}%</span> / <span class="c-chaos">{m.get('ChaosResist',0):.0f}%</span>{_delta_pill('ChaosResist', suffix='% Ch')}</span></div>
          <div class="stat-row"><span class="stat-lbl">Effective Health Pool</span><span class="stat-val">{_fmt_short(m.get('TotalEHP'))}{_delta_pill('TotalEHP', pct=True)}</span></div>
          <div class="stat-row"><span class="stat-lbl">Max Hit</span><span class="stat-val">{_fmt_short(m.get('PhysicalMaximumHitTaken'))} / <span class="c-str">{_fmt_short(m.get('FireMaximumHitTaken'))}</span> / <span class="c-int">{_fmt_short(m.get('ColdMaximumHitTaken'))}</span> / <span class="c-gold">{_fmt_short(m.get('LightningMaximumHitTaken'))}</span> / <span class="c-chaos">{_fmt_short(m.get('ChaosMaximumHitTaken'))}</span></span></div>

          <div class="subsec-title">RECOVERY</div>
          <div class="stat-row"><span class="stat-lbl">Mana regen (Net)</span><span class="stat-val">{m.get('ManaRegenRecovery',0):.0f}/s ({m.get('NetManaSustain',0):+.1f}/s)</span></div>
          <div class="stat-row"><span class="stat-lbl">Life regen + leech</span><span class="stat-val">{life_rec:.0f}/s</span></div>
          <div class="stat-row"><span class="stat-lbl">Energy shield recharge</span><span class="stat-val">{m.get('EnergyShieldRecharge',0):.0f}/s ({m.get('EnergyShieldRechargeDelay',0):.2f}s)</span></div>

          <div class="subsec-title">MAIN SKILLS</div>
          {"".join(main_skill_cards)}
        </div>
      </div>
    </div>

    <div class="panel" style="margin-top:14px;">
      <div class="panel-head"><span>Ascendancy &amp; Keystones</span><span class="muted">{len(asc_ks)} alocados</span></div>
      <div class="panel-body"><div class="grid-3">{"".join(asc_ks_cards)}</div></div>
    </div>
  </div>"""


def render_html_report(
    map_bundle: dict[str, Any],
    boss_bundle: dict[str, Any] | None = None,
    economy: dict[str, Any] | None = None,
    extra_notes: str = "",
    audit_data: dict[str, Any] | None = None,
    craft_data: dict[str, Any] | None = None,
    tabs: list[dict[str, Any]] | None = None,
    tree_graph: dict[str, Any] | None = None,
    version_history: list[dict[str, Any]] | None = None,
) -> str:
    all_tabs = tabs if (tabs and len(tabs) > 0) else [map_bundle]
    orig_tab = all_tabs[0]
    active_default_idx = len(all_tabs) - 1 if len(all_tabs) > 1 else 0
    primary = all_tabs[active_default_idx]
    t_graph = tree_graph or primary.get("tree_graph") or orig_tab.get("tree_graph") or {"nodes": [], "edges": [], "bounds": {}}

    bm = (boss_bundle or {}).get("metrics") or (primary.get("metrics") or {})
    cs = primary.get("campaignSpiritQuests") or {}
    lvl = int(primary.get("level") or 80)
    bottlenecks = detect_bottlenecks(primary.get("metrics") or {}, campaign_spirit=cs, level=lvl)

    build_title = Path(str(orig_tab.get("buildName") or primary.get("buildName") or "Build")).stem
    cls = primary.get("className", "?")
    asc = primary.get("ascendClassName", "?")
    portrait_url = _resolve_ascendancy_portrait(str(asc))
    portrait_html = (
        f'<img src="{_esc(portrait_url)}" alt="{_esc(asc)}" class="asc-portrait">'
        if portrait_url
        else f'<div class="asc-portrait-fallback">{_esc(str(asc)[:2].upper())}</div>'
    )

    econ_rates = (economy or {}).get("rates_per_divine") or {}
    league = (economy or {}).get("league") or (audit_data or {}).get("league") or "Conquerors of Wraeclast"
    ex_rate = econ_rates.get("exalted") or (audit_data or {}).get("divine_exalted_rate")
    ch_rate = econ_rates.get("chaos")
    if ex_rate and ch_rate:
        rate_str = f"1 Div = {float(ex_rate):.1f} Ex / {float(ch_rate):.1f} Chaos"
    elif ex_rate:
        rate_str = f"1 Div = {float(ex_rate):.1f} Ex"
    else:
        rate_str = "Live Economy"

    # Top bar + Tree-local variant switcher buttons (synced via switchVariant)
    tab_buttons_html = ""
    tree_tab_buttons_html = ""
    if len(all_tabs) > 1:
        btns = []
        t_btns = []
        for idx, tb in enumerate(all_tabs):
            t_lbl = tb.get("tab_title") or tb.get("specTitle") or f"Aba {idx + 1}"
            act_cls = "tab-btn-active" if idx == active_default_idx else ""
            btns.append(f'<button class="tab-btn {act_cls}" data-tab-btn="{idx}" onclick="switchVariant({idx})">{_esc(t_lbl)}</button>')
            t_btns.append(f'<button class="tab-btn tab-btn-sm {act_cls}" data-tab-btn="{idx}" onclick="switchVariant({idx})">{_esc(t_lbl)}</button>')
        tab_buttons_html = f'<div class="tabs-bar"><span class="tabs-lbl">Comparar Aba PoB2:</span>{"".join(btns)}</div>'
        tree_tab_buttons_html = f'<div class="tree-tabs-bar">{"".join(t_btns)}</div>'

    panes_html = "".join(
        _render_tab_pane(tb, idx, orig_tab if len(all_tabs) > 1 else None, bm)
        for idx, tb in enumerate(all_tabs)
    )
    # Adjust initial display so active_default_idx is shown on load
    if active_default_idx != 0:
        panes_html = panes_html.replace('data-tab-idx="0" style=""', 'data-tab-idx="0" style="display:none;"')
        panes_html = panes_html.replace(f'data-tab-idx="{active_default_idx}" style="display:none;"', f'data-tab-idx="{active_default_idx}" style=""')

    # Quest Rewards (all 9 permanent fixed quests)
    fixed_quests = cs.get("allFixedQuests") or cs.get("quests") or []
    quest_cards = []
    for q in fixed_quests:
        ok = bool(q.get("enabled"))
        was_auto = bool(q.get("autoEnabled"))
        rew = q.get("reward") or f"+{q.get('spirit', 0)} Spirit"
        if was_auto:
            badge = f'<span class="q-badge q-auto">{_esc(rew)} • Auto-ativada</span>'
        elif ok:
            badge = f'<span class="q-badge q-on">{_esc(rew)} • Ativa</span>'
        else:
            badge = f'<span class="q-badge q-unk">{_esc(rew)} • Desmarcada</span>'
        quest_cards.append(f'<div class="quest-card"><div class="q-title">{_esc(q.get("label"))}</div>{badge}</div>')

    bn_html = "".join(
        f'<li class="sev-{_esc(b["severity"].lower())}"><strong>[{_esc(b["severity"])}] {_esc(b["area"])}:</strong> {_esc(b["msg"])}</li>'
        for b in bottlenecks
    ) or '<li class="sev-ok">Nenhum gargalo crítico detectado.</li>'

    # Skills Grid (PoE Ninja style cards)
    skills = primary.get("skills") or []
    skills_cards = []
    for sg in skills:
        gems = [g for g in (sg.get("gems") or []) if str(g.get("name") or "").strip()]
        if not gems:
            continue
        active_g = next((g for g in gems if not g.get("is_support")), gems[0])
        supps = [g for g in gems if g is not active_g]
        ag_icon = _resolve_gem_icon(str(active_g.get("name") or ""))
        ag_img = f'<img src="{_esc(ag_icon)}" class="sk-ico" alt="">' if ag_icon else ""
        ag_q = f" / {active_g.get('quality', 0)}" if active_g.get("quality") else ""
        supp_rows = []
        for sp in supps:
            sp_icon = _resolve_gem_icon(str(sp.get("name") or ""))
            sp_img = f'<img src="{_esc(sp_icon)}" class="sk-ico-sm" alt="">' if sp_icon else ""
            sp_q = f" / {sp.get('quality', 0)}" if sp.get("quality") else ""
            supp_rows.append(
                f'<div class="sk-supp">{sp_img}<span class="sk-supp-name">{_esc(sp.get("name"))}</span>'
                f'<span class="sk-lvl">{sp.get("level", 1)}{sp_q}</span></div>'
            )
        skills_cards.append(
            f'<div class="sk-card {"sk-card-main" if sg.get("is_main") else ""}">'
            f'<div class="sk-head">{ag_img}<span class="sk-act-name">{_esc(active_g.get("name"))}</span>'
            f'<span class="sk-lvl">{active_g.get("level", 1)}{ag_q}</span></div>'
            f'<div class="sk-supps">{"".join(supp_rows)}</div></div>'
        )

    # 3-Block Intelligible Upgrades & Crafting Section
    audit_section = ""
    if audit_data or craft_data or extra_notes:
        blocks = []
        ad = audit_data or {}

        # BLOCO A — Melhorias Imediatas nos Seus Itens Atuais (Sem trocar de item)
        tuneups = ad.get("gear_tuneups") or []
        if tuneups:
            t_cards = []
            for tu in tuneups:
                is_anoint = tu.get("kind") == "anoint"
                tag_lbl = "ANOINT DE AMULETO" if is_anoint else "QUALIDADE / RUNAS"
                tag_cls = "tu-badge-anoint" if is_anoint else "tu-badge-qual"
                t_cards.append(
                    f'<div class="tu-card">'
                    f'<div class="tu-top"><span class="{tag_cls}">{tag_lbl}</span><span class="tu-slot">{_esc(tu.get("slot"))}</span></div>'
                    f'<div class="tu-item">{_esc(tu.get("item_name"))}</div>'
                    f'<div class="tu-act">{_esc(tu.get("action_pt"))}</div>'
                    f'<div class="tu-cost">Custo: <strong>{_esc(tu.get("cost_label"))}</strong></div>'
                    f'<div class="tu-ben">{_esc(tu.get("benefit_pt"))}</div>'
                    f'</div>'
                )
            blocks.append(
                f'<div class="up-sec-head">'
                f'<span class="up-step-num">1</span>'
                f'<div><div class="up-sec-title">Ajustes Imediatos no Seu Equipamento Atual (Sem Trocar de Item)</div>'
                f'<div class="up-sec-sub">Ganhos baratos e garantidos nos itens que você já está usando agora</div></div>'
                f'</div>'
                f'<div class="grid-3" style="margin-bottom:18px;">{"".join(t_cards)}</div>'
            )

        # BLOCO B — Compras Reais na Trade2 (Comparativo Lado a Lado: Você Usa Hoje -> Entra da Trade2)
        swaps = ad.get("top_upgrades") or []
        prot = ad.get("protected_uniques") or []
        prot_note = ""
        if prot:
            p_names = ", ".join(
                (p if isinstance(p, str) else f"{p.get('slot')} ({str(p.get('name', '')).split(',')[0]})")
                for p in prot
            )
            prot_note = f'<div class="prot-banner">🛡️ <strong>Uniques habilitadores protegidos e mantidos na build:</strong> {_esc(p_names)}</div>'

        if swaps:
            swap_cards = []
            for u in swaps:
                cur_it = u.get("current_item") or {"name": "Item Atual", "baseName": "", "rarity": "RARE", "mods": []}
                sug_it = u.get("suggested_item") or {
                    "name": u.get("title_en") or "Upgrade",
                    "baseName": "",
                    "rarity": "RARE",
                    "price_ex": u.get("estimated_cost_exalted", 0),
                    "price_div": u.get("estimated_cost_divine", 0),
                    "mods": u.get("key_affixes_en") or [],
                    "buy_url": u.get("trade_url") or "#",
                }
                comp = u.get("comparison") or {}
                cur_ico = _resolve_item_icon(cur_it)
                sug_ico = _resolve_item_icon(sug_it) or cur_ico
                cur_img = f'<img src="{_esc(cur_ico)}" class="cmp-ico" alt="">' if cur_ico else ""
                sug_img = f'<img src="{_esc(sug_ico)}" class="cmp-ico" alt="">' if sug_ico else ""

                cur_mods_html = "".join(f'<div class="cmp-mod">{_esc(m)}</div>' for m in (cur_it.get("mods") or [])[:7]) or '<div class="muted">Sem mods listados</div>'
                sug_mods_html = "".join(f'<div class="cmp-mod cmp-mod-new">{_esc(m)}</div>' for m in (sug_it.get("mods") or [])[:8]) or '<div class="muted">Ver rolls na Trade2</div>'

                dps_d = float((u.get("pob2_delta") or {}).get("CombinedDPS", comp.get("dps_delta", 0)))
                ehp_d = float((u.get("pob2_delta") or {}).get("TotalEHP", comp.get("ehp_delta", 0)))
                ch_d = float((u.get("pob2_delta") or {}).get("ChaosResist", comp.get("chaos_delta", 0)))
                life_d = float((u.get("pob2_delta") or {}).get("Life", comp.get("life_delta", 0)))
                es_d = float((u.get("pob2_delta") or {}).get("EnergyShield", comp.get("es_delta", 0)))
                res_a = comp.get("resists_after") or {}
                res_line = (
                    f"{res_a.get('fire', 75):.0f}% / {res_a.get('cold', 75):.0f}% / {res_a.get('lightning', 75):.0f}% / {res_a.get('chaos', 0):.0f}%"
                    if res_a else f"Chaos {ch_d:+.0f}%"
                )
                verdict_txt = comp.get("verdict_pt") or f"Ganho verificado no PoB2: EHP {ehp_d:+,.0f}, DPS {dps_d:+,.0f}, Chaos Res {ch_d:+.0f}%."
                buy_url = _esc(sug_it.get("buy_url") or u.get("trade_url") or "#")
                fb_url = _esc(sug_it.get("fallback_url") or u.get("fallback_search_url") or "")
                fb_btn = f'<a href="{fb_url}" target="_blank" class="btn-trade-sec">Busca similar (caso já vendido) ↗</a>' if fb_url and fb_url != buy_url else ""
                seller_txt = f"Vendedor: @{_esc(sug_it.get('seller'))}" if sug_it.get("seller") else "Compra direta (Instant Buyout)"

                swap_cards.append(
                    f'<div class="swap-card">'
                    f'<div class="swap-header">'
                    f'<span class="swap-slot">OPÇÃO #{u.get("rank")} • TROCA DE {_esc(str(u.get("slot")).upper())}</span>'
                    f'<span class="swap-price">{float(sug_it.get("price_ex", 0)):.0f} Exalted ({float(sug_it.get("price_div", 0)):.2f} Div)</span>'
                    f'</div>'
                    f'<div class="swap-cols">'
                    # Col 1: Current
                    f'<div class="swap-box swap-old">'
                    f'<div class="swap-lbl">SAI (SEU ITEM ATUAL)</div>'
                    f'<div class="swap-item-head">{cur_img}<div><div class="swap-it-name">{_esc(cur_it.get("name"))}</div><div class="swap-it-base">{_esc(cur_it.get("baseName"))}</div></div></div>'
                    f'<div class="swap-mods">{cur_mods_html}</div>'
                    f'</div>'
                    # Col 2: New from Trade2
                    f'<div class="swap-box swap-new">'
                    f'<div class="swap-lbl swap-lbl-new">ENTRA (ITEM REAL NA TRADE2)</div>'
                    f'<div class="swap-item-head">{sug_img}<div><div class="swap-it-name" style="color:#fde047;">{_esc(sug_it.get("name"))}</div><div class="swap-it-base">{seller_txt}</div></div></div>'
                    f'<div class="swap-mods">{sug_mods_html}</div>'
                    f'</div>'
                    # Col 3: PoB2 Impact & Verdict
                    f'<div class="swap-box swap-impact">'
                    f'<div class="swap-lbl swap-lbl-imp">RESULTADO MEDIDO NO POB2</div>'
                    f'<div class="imp-row"><span>DPS Total:</span><strong class="{"c-good" if dps_d >= 0 else "c-str"}">{dps_d:+,.0f} ({float(u.get("dps_pct", 0)):+.1f}%)</strong></div>'
                    f'<div class="imp-row"><span>Effective HP (EHP):</span><strong class="{"c-good" if ehp_d >= 0 else "c-str"}">{ehp_d:+,.0f} ({float(u.get("ehp_pct", 0)):+.1f}%)</strong></div>'
                    f'<div class="imp-row"><span>Life / Energy Shield:</span><strong>{life_d:+.0f} Life / {es_d:+.0f} ES</strong></div>'
                    f'<div class="imp-row"><span>Res. Finais (F/C/L/Ch):</span><strong>{_esc(res_line)} ({ch_d:+.0f}% Ch)</strong></div>'
                    f'<div class="swap-verdict">{_esc(verdict_txt)}</div>'
                    f'<div class="swap-actions"><a href="{buy_url}" target="_blank" class="btn-trade-pri">Ver este item na Trade2 ↗</a>{fb_btn}</div>'
                    f'</div>'
                    f'</div></div>'
                )

            b_div = ad.get("budget_divine", 2.0)
            b_ex = ad.get("budget_exalted") or round(float(b_div) * float(ad.get("divine_exalted_rate") or 200), 0)
            sp_ex = ad.get("estimated_spend_exalted", 0)
            sp_div = ad.get("estimated_spend_divine", 0)
            blocks.append(
                f'<div class="up-sec-head">'
                f'<span class="up-step-num">2</span>'
                f'<div><div class="up-sec-title">Compras Reais Sugeridas na Trade2 (Orçamento: {b_div} Div ≈ {b_ex:.0f} Ex • Gasto Somado: {sp_ex:.0f} Ex / {sp_div:.2f} Div)</div>'
                f'<div class="up-sec-sub">Cada item abaixo foi equipado e simulado dentro do seu PoB2 sem quebrar atributos nem destampar resistências elementais</div></div>'
                f'</div>'
                f'{prot_note}'
                f'<div class="swaps-list" style="margin-bottom:18px;">{"".join(swap_cards)}</div>'
            )

        # BLOCO C — Vale Mais Comprar Pronto ou Craftar?
        if craft_data:
            c_base = _esc(craft_data.get("base"))
            c_ilvl = craft_data.get("ilvl", 82)
            odds_obj = craft_data.get("odds") or {}
            sw = craft_data.get("sweetspot") or {}
            c_tgt = _esc(odds_obj.get("target") or ", ".join(craft_data.get("target") or []))
            c_lever = _esc(odds_obj.get("lever") or "Exalted Orb")
            rec_ilvl = sw.get("optimal_ilvl") or sw.get("recommended_ilvl") or c_ilvl
            hit_pct = float(sw.get("optimal_hit_probability_pct") or sw.get("ilvl82_hit_probability_pct") or 0)
            exp_att = float(sw.get("optimal_expected_attempts") or 0)
            cheapest_trade_ex = min((float(u.get("estimated_cost_exalted", 9999)) for u in swaps), default=45.0)
            craft_cheaper = (exp_att > 0 and exp_att < cheapest_trade_ex * 0.8)
            verdict_badge = (
                '<span class="verdict-pill vp-craft">VEREDITO: VALE CRAFTAR NA BASE</span>'
                if craft_cheaper
                else '<span class="verdict-pill vp-buy">VEREDITO: COMPRAR PRONTO NA TRADE2 SAI MUITO MAIS BARATO</span>'
            )
            explain_craft = (
                f"Para acertar '{c_tgt}' na mão em um {c_base} (usando {c_lever} no ilvl ideal {rec_ilvl}), "
                f"a chance exata é de {hit_pct:.2f}% por tentativa (média de ~{exp_att:.0f} tentativas ≈ {exp_att:.0f} Ex só para isolar esse tier), "
                f"enquanto na Trade2 você já compra uma peça pronta e testada no PoB2 a partir de ~{cheapest_trade_ex:.0f} Ex."
            )
            blocks.append(
                f'<div class="up-sec-head">'
                f'<span class="up-step-num">3</span>'
                f'<div><div class="up-sec-title">Vale Mais Comprar Pronto ou Craftar? ({c_base})</div>'
                f'<div class="up-sec-sub">Comparação matemática entre o custo esperado de craft e o preço atual do mercado</div></div>'
                f'</div>'
                f'<div class="craft-verdict-box">{verdict_badge}<div style="margin-top:8px;color:#cbd5e1;font-size:12.5px;">{explain_craft}</div></div>'
            )

        if extra_notes:
            blocks.append(
                f'<div class="subsec-title" style="margin-top:14px;">NOTAS DA SESSÃO</div>'
                f'<div class="muted">{_esc(extra_notes).replace(chr(10), "<br>")}</div>'
            )
        audit_section = (
            f'<div class="panel" style="margin-top:14px;">'
            f'<div class="panel-head"><span>Plano de Evolução da Build (Gear Atual • Trade2 • Buy vs Craft)</span>'
            f'<span class="muted">Pinnacle Sustentável: {_fmt_short(ad.get("baseline_dps"))} DPS • 100% Testado no PoB2</span></div>'
            f'<div class="panel-body">{"".join(blocks)}</div></div>'
        )

    # Version badge + evolution history timeline
    ver_hist = version_history or []
    cur_ver_entry = ver_hist[-1] if ver_hist else None
    ver_badge_html = (
        f' <span class="brand-pill" style="margin-left:8px;vertical-align:middle;">{_esc(cur_ver_entry.get("version"))} • {_esc(cur_ver_entry.get("timestamp"))}</span>'
        if cur_ver_entry
        else ""
    )
    history_section = ""
    if ver_hist:
        h_rows = []
        for entry in reversed(ver_hist[-8:]):
            em = entry.get("metrics") or {}
            ed = entry.get("diff") or {}
            is_cur = entry is cur_ver_entry
            deltas_bits = []
            for dk, dlbl in (("CombinedDPS", "DPS"), ("TotalDotDPS", "DoT"), ("TotalEHP", "EHP"), ("ChaosResist", "Chaos%"), ("Int", "Int"), ("Str", "Str"), ("Dex", "Dex")):
                dv = (ed.get("metric_deltas") or {}).get(dk)
                if dv:
                    cls_d = "d-pos" if dv > 0 else "d-neg"
                    deltas_bits.append(f'<span class="{cls_d}">{dlbl} {dv:+g}</span>')
            changes_parts = []
            n_add = ed.get("nodes_added") or []
            n_rem = ed.get("nodes_removed") or []
            if n_add:
                changes_parts.append(f'<span style="color:#6ee7b7;">+{len(n_add)} nós:</span> ' + _esc(", ".join(x.get("name", "") for x in n_add[:6])))
            if n_rem:
                changes_parts.append(f'<span style="color:#fca5a5;">-{len(n_rem)} nós:</span> ' + _esc(", ".join(x.get("name", "") for x in n_rem[:6])))
            for gc in (ed.get("gear_changes") or []):
                note_s = f" ({gc.get('note')})" if gc.get("note") else ""
                changes_parts.append(f'<span style="color:#fde047;">{_esc(gc.get("slot"))}:</span> {_esc(gc.get("from"))} → {_esc(gc.get("to"))}{_esc(note_s)}')
            if ed.get("is_initial"):
                changes_html = '<span class="muted">Snapshot inicial da build no disco.</span>'
            elif changes_parts:
                changes_html = " • ".join(changes_parts)
            else:
                changes_html = '<span class="muted">Alteração de config/metadados no XML.</span>'

            h_rows.append(
                f'<div class="hist-row {"hist-cur" if is_cur else ""}">'
                f'<div class="hist-head">'
                f'<span class="hist-ver">{_esc(entry.get("version"))}</span>'
                f'<span class="muted">{_esc(entry.get("timestamp"))}</span>'
                f'<span class="hist-stats">Lv{entry.get("level",0)} • DPS {_fmt_short(em.get("CombinedDPS"))} • DoT {_fmt_short(em.get("TotalDotDPS"))} • EHP {_fmt_short(em.get("TotalEHP"))} • Res {em.get("FireResist",0):.0f}/{em.get("ColdResist",0):.0f}/{em.get("LightningResist",0):.0f}/{em.get("ChaosResist",0):.0f}% • Int {em.get("Int",0):.0f}/{em.get("ReqInt",0):.0f}</span>'
                f'<span class="hist-deltas">{" ".join(deltas_bits)}</span>'
                f'</div>'
                f'<div class="hist-changes">{changes_html}</div>'
                f'</div>'
            )
        history_section = (
            f'<div class="panel" style="margin-top:14px;">'
            f'<div class="panel-head"><span>Histórico de Evolução da Build</span><span class="muted">{len(ver_hist)} versão(ões) salva(s)</span></div>'
            f'<div class="panel-body">{"".join(h_rows)}</div></div>'
        )

    # Embedded JS payload for tabs + Passive Tree 1.0 Canvas + Item/Metric Diff List
    orig_m = orig_tab.get("metrics") or {}
    orig_gear_map = {str(it.get("slot")): it for it in (orig_tab.get("equipment") or [])}

    def _build_tab_diff_meta(tb: dict[str, Any], idx: int) -> dict[str, Any]:
        if idx == 0:
            return {"metric_deltas": [], "item_changes": []}
        tm = tb.get("metrics") or {}
        metric_specs = [
            ("TotalDotDPS", "DoT / Poison DPS", 0, ""),
            ("CombinedDPS", "Hit DPS", 0, ""),
            ("TotalEHP", "EHP", 0, ""),
            ("ChaosResist", "Chaos Res", 0, "%"),
            ("ChaosMaximumHitTaken", "Chaos Max Hit", 0, ""),
            ("PhysicalMaximumHitTaken", "Phys Max Hit", 0, ""),
            ("FireResist", "Fire Res", 0, "%"),
            ("ColdResist", "Cold Res", 0, "%"),
            ("LightningResist", "Light Res", 0, "%"),
            ("Life", "Life", 0, ""),
            ("EnergyShield", "ES", 0, ""),
            ("Str", "Str", 0, ""),
            ("Dex", "Dex", 0, ""),
            ("Int", "Int", 0, ""),
        ]
        m_deltas = []
        for key, lbl, dec, suf in metric_specs:
            d = float(tm.get(key, 0)) - float(orig_m.get(key, 0))
            if abs(d) >= (0.5 if dec == 0 else 0.05):
                m_deltas.append({"lbl": lbl, "delta": round(d, dec), "val": round(float(tm.get(key, 0)), dec), "suf": suf})
        i_changes = []
        cur_gear_map = {str(it.get("slot")): it for it in (tb.get("equipment") or [])}
        for sl in sorted(set(orig_gear_map.keys()) | set(cur_gear_map.keys())):
            o_it = orig_gear_map.get(sl)
            c_it = cur_gear_map.get(sl)
            o_sig = (o_it.get("name"), o_it.get("quality"), o_it.get("runes"), o_it.get("enchants"), o_it.get("explicits")) if o_it else None
            c_sig = (c_it.get("name"), c_it.get("quality"), c_it.get("runes"), c_it.get("enchants"), c_it.get("explicits")) if c_it else None
            if o_sig != c_sig:
                notes = []
                if o_it and c_it and o_it.get("name") == c_it.get("name"):
                    if o_it.get("quality") != c_it.get("quality"):
                        notes.append(f"Q{o_it.get('quality',0)}% → Q{c_it.get('quality',0)}%")
                    if o_it.get("runes") != c_it.get("runes"):
                        notes.append("Runas: " + ", ".join(c_it.get("runes") or []))
                    if o_it.get("enchants") != c_it.get("enchants"):
                        notes.append("Anoint/Enchant: " + ", ".join(c_it.get("enchants") or []))
                i_changes.append({
                    "slot": sl,
                    "from": (o_it.get("name") if o_it else "Vazio"),
                    "to": (c_it.get("name") if c_it else "Vazio"),
                    "note": " • ".join(notes),
                })
        return {"metric_deltas": m_deltas, "item_changes": i_changes}

    js_tabs_payload = [
        {
            "title": tb.get("tab_title") or tb.get("specTitle") or f"Tab {i+1}",
            "share_code": tb.get("share_code") or primary.get("share_code") or "",
            "alloc": tb.get("allocated_node_ids") or [],
            "counts": f"{tb.get('usedTreeNodesCount', tb.get('allocatedNodesCount', 0))} / {tb.get('weaponSet1Count', 0)} / {tb.get('usedAscendancyNodesCount', 0)}",
            **_build_tab_diff_meta(tb, i),
        }
        for i, tb in enumerate(all_tabs)
    ]
    tree_json_str = json.dumps({"graph": t_graph, "tabs": js_tabs_payload, "defaultTab": active_default_idx}, separators=(",", ":"))
    default_share = js_tabs_payload[active_default_idx]["share_code"]
    default_counts = js_tabs_payload[active_default_idx]["counts"]

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(build_title)} — PathOfAI • PoE Ninja Style</title>
<style>
  :root {{ --bg:#06080a; --bg2:#090d10; --panel:#11161c; --panel2:#171d25; --border:#232c37; --text:#e5e9f0; --muted:#8893a2; --emerald:#10b981; --teal:#2dd4bf; --coral:#e05a52; --str:#ef4444; --dex:#4ade80; --int:#60a5fa; --chaos:#d946ef; --gold:#f59e0b; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:radial-gradient(ellipse at top, #101822 0%, var(--bg) 520px); color:var(--text); font-family:Inter, Segoe UI, system-ui, sans-serif; font-size:13px; line-height:1.42; }}
  /* Top Nav */
  .topnav {{ height:50px; background:#0b0f14ee; border-bottom:1px solid var(--border); display:flex; align-items:center; justify-content:space-between; padding:0 20px; position:sticky; top:0; z-index:80; backdrop-filter:blur(8px); }}
  .brand {{ display:flex; align-items:center; gap:10px; font-weight:800; font-size:15px; color:#fff; letter-spacing:-.01em; }}
  .brand-pill {{ font-size:11px; font-weight:700; padding:2px 8px; border-radius:4px; border:1px solid var(--emerald); color:var(--emerald); background:#081c15; }}
  .live-pill {{ display:inline-flex; align-items:center; gap:6px; background:#131a22; border:1px solid var(--border); padding:4px 10px; border-radius:4px; font-size:11.5px; color:#cbd5e1; }}
  .live-dot {{ width:7px; height:7px; border-radius:50%; background:var(--emerald); box-shadow:0 0 8px var(--emerald); }}
  .container {{ max-width:960px; margin:0 auto; padding:16px 14px 48px 14px; }}
  /* Variant Tabs Switcher */
  .tabs-bar {{ display:flex; flex-wrap:wrap; align-items:center; gap:8px; background:var(--panel); border:1px solid var(--border); border-radius:6px; padding:8px 12px; margin-bottom:12px; }}
  .tabs-lbl {{ font-size:11px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); font-weight:700; margin-right:4px; }}
  .tab-btn {{ background:var(--panel2); color:#cbd5e1; border:1px solid var(--border); border-radius:4px; padding:5px 12px; font-size:12px; font-weight:600; cursor:pointer; transition:all .15s; }}
  .tab-btn:hover {{ border-color:#3b495c; color:#fff; }}
  .tab-btn-active {{ background:#0b261d; color:var(--emerald); border-color:var(--emerald); }}
  /* Character Banner */
  .banner {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:16px; background:linear-gradient(180deg,#151c24 0%,#10151b 100%); border:1px solid var(--border); border-radius:6px; padding:16px 20px; margin-bottom:14px; }}
  .banner-left {{ display:flex; align-items:center; gap:16px; }}
  .asc-portrait {{ width:68px; height:68px; border-radius:4px; object-fit:cover; border:1px solid #3b4758; background:#0b0f14; }}
  .asc-portrait-fallback {{ width:68px; height:68px; border-radius:4px; display:flex; align-items:center; justify-content:center; background:#1a222b; font-weight:700; color:var(--emerald); }}
  .league-tag {{ font-size:11px; font-weight:700; letter-spacing:.07em; color:var(--coral); text-transform:uppercase; }}
  .char-name {{ margin:2px 0; font-size:26px; font-weight:800; color:#fff; letter-spacing:-.02em; }}
  .char-sub {{ color:#cbd5e1; font-size:14px; font-weight:600; }}
  .banner-right {{ display:flex; flex-direction:column; align-items:flex-end; gap:6px; }}
  .meta-line {{ font-size:11.5px; color:var(--muted); font-family:Consolas, monospace; }}
  .pob-box {{ display:flex; align-items:center; gap:6px; }}
  .pob-preview {{ background:#090d11; border:1px solid var(--border); border-radius:4px; padding:6px 10px; font-family:Consolas, monospace; font-size:12px; color:#cbd5e1; width:165px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
  .btn-emerald {{ background:#0b241b; color:var(--emerald); border:1px solid var(--emerald); border-radius:4px; padding:6px 12px; font-weight:600; font-size:12px; cursor:pointer; }}
  .btn-emerald:hover {{ background:var(--emerald); color:#05140e; }}
  /* Main 2-Col Split */
  .main-grid {{ display:grid; grid-template-columns:1.42fr 1fr; gap:14px; align-items:stretch; }}
  @media (max-width: 840px) {{ .main-grid {{ grid-template-columns:1fr; }} }}
  .panel {{ background:var(--panel); border:1px solid var(--border); border-radius:6px; overflow:visible; display:flex; flex-direction:column; }}
  .panel-head {{ display:flex; justify-content:space-between; align-items:center; padding:10px 14px; border-bottom:1px solid var(--border); font-weight:600; font-size:13.5px; color:#f1f5f9; background:#151b23; border-radius:6px 6px 0 0; }}
  .panel-body {{ padding:14px; flex:1; }}
  /* Weapon Set I | II Pills */
  .ws-row {{ display:flex; justify-content:space-between; max-width:410px; margin:0 auto 8px auto; padding:0 34px; }}
  .ws-group {{ display:flex; gap:3px; }}
  .ws-pill {{ width:20px; height:24px; display:inline-flex; align-items:center; justify-content:center; font-size:11px; font-weight:700; background:#161c24; border:1px solid #2b3543; border-radius:3px; color:var(--muted); }}
  .ws-active {{ background:#222c38; color:#fff; border-color:#52637a; }}
  /* Exact PoE Ninja Paperdoll */
  .pd-board {{ display:grid; grid-template-columns:88px 44px 88px 44px 88px; grid-template-rows:44px 44px 44px 44px 44px 44px 84px; gap:6px; justify-content:center;
    grid-template-areas:
      "w1 . helm . w2"
      "w1 . helm . w2"
      "w1 padL body amulet w2"
      "w1 ring1 body ring2 w2"
      "gloves . body . boots"
      "gloves . belt . boots"
      "flask1 charm1 charm2 charm3 flask2"; margin-bottom:16px; }}
  .pd-slot {{ position:relative; background:#181f28; border:1px solid #2d3745; border-radius:3px; display:flex; align-items:center; justify-content:center; cursor:pointer; transition:border-color .15s, background .15s; }}
  .pd-slot:hover {{ background:#1f2834; z-index:45; }}
  .pd-empty {{ background:#131820; border-color:#1e2631; cursor:default; }}
  .pd-2h-shadow {{ background:#141a22; border-color:#232c37; cursor:default; }}
  .pd-img {{ max-width:90%; max-height:90%; object-fit:contain; filter:drop-shadow(0 3px 6px rgba(0,0,0,.75)); }}
  .pd-socks {{ position:absolute; bottom:4px; right:4px; display:flex; gap:3px; }}
  .sock-dot {{ width:7px; height:7px; border-radius:50%; background:#090d10; border:1px solid #64748b; }}
  .sock-filled {{ background:#38bdf8; border-color:#bae6fd; }}
  /* Smart Clamped Hover Tooltips */
  .pd-tooltip {{ display:none; position:absolute; top:100%; margin-top:6px; width:295px; background:#0a0d12f5; border:1px solid #3f4d60; border-radius:6px; padding:10px 12px; z-index:120; box-shadow:0 14px 34px rgba(0,0,0,.9); text-align:left; pointer-events:none; font-size:12px; }}
  .tt-center {{ left:50%; transform:translateX(-50%); }}
  .tt-left {{ left:0; }}
  .tt-right {{ right:0; }}
  .pd-slot:hover .pd-tooltip, .pd-slot:focus .pd-tooltip, .jewel-tile:hover .pd-tooltip {{ display:block; }}
  .tt-head {{ padding-bottom:6px; margin-bottom:6px; text-align:center; }}
  .tt-name {{ font-weight:700; font-size:13px; }}
  .tt-base {{ font-size:11px; color:var(--muted); }}
  .mod-rune {{ color:#7dd3fc; margin-top:4px; }} .mod-enchant {{ color:#c4b5fd; margin-top:4px; }}
  .mod-implicit {{ color:#facc15; margin-top:4px; border-bottom:1px solid #1e293b; padding-bottom:4px; }}
  .mod-explicit {{ color:#93c5fd; margin-top:4px; }} .mod-corrupt {{ color:#f87171; font-weight:700; margin-top:4px; }}
  /* Base Jewels (PoE Ninja Square Tile Style) */
  .subsec-title {{ font-size:10.5px; font-weight:700; letter-spacing:.08em; color:var(--muted); text-transform:uppercase; margin:12px 0 6px 0; }}
  .jewels-row {{ display:flex; flex-wrap:wrap; gap:10px; }}
  .jewel-tile {{ position:relative; width:64px; cursor:pointer; }}
  .jewel-box {{ width:54px; height:54px; background:#181f28; border:1px solid #3b4758; border-radius:3px; display:flex; align-items:center; justify-content:center; }}
  .jewel-img {{ width:40px; height:40px; object-fit:contain; }}
  .jewel-lbl {{ font-size:10.5px; color:#cbd5e1; margin-top:3px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
  /* Stats Table */
  .stat-row {{ display:flex; justify-content:space-between; align-items:center; padding:2.8px 0; font-size:12.5px; }}
  .stat-lbl {{ color:#cbd5e1; }}
  .stat-val {{ font-family:Consolas, monospace; font-weight:600; color:#f8fafc; }}
  .c-str {{ color:var(--str); }} .c-dex {{ color:var(--dex); }} .c-int {{ color:var(--int); }} .c-chaos {{ color:var(--chaos); }} .c-gold {{ color:var(--gold); }} .c-good {{ color:var(--emerald); }} .c-teal {{ color:var(--teal); font-weight:600; }}
  .d-pos {{ color:var(--emerald); font-size:11px; }} .d-neg {{ color:var(--coral); font-size:11px; }}
  /* Main Skills Cards + Colored Damage Bar */
  .ms-card {{ display:flex; align-items:center; gap:10px; background:var(--panel2); border:1px solid var(--border); border-radius:5px; padding:8px 10px; margin-top:7px; }}
  .ms-main {{ border-color:#2b4c40; }}
  .ms-ico {{ width:34px; height:34px; border-radius:50%; object-fit:contain; background:#0b0f14; border:1px solid #334155; }}
  .ms-info {{ flex:1; min-width:0; }}
  .ms-name {{ font-weight:700; font-size:13px; color:#fff; }}
  .ms-metrics {{ font-size:11px; color:var(--muted); line-height:1.35; }}
  .ms-right {{ display:flex; flex-direction:column; align-items:flex-end; gap:3px; }}
  .ms-dps {{ font-family:Consolas, monospace; font-weight:700; background:#0a0e13; border:1px solid #2b3543; border-radius:4px; padding:3px 9px; font-size:12.5px; color:#fff; min-width:58px; text-align:center; }}
  .ms-dmgbar {{ width:58px; height:4px; border-radius:2px; overflow:hidden; display:flex; background:#1e293b; }}
  .ms-dmgbar span {{ display:block; height:100%; }}
  /* Interactive Passive Tree Canvas */
  .tree-wrap {{ position:relative; background:radial-gradient(circle at center, #0e141d 0%, #06080b 75%); border-radius:0 0 6px 6px; overflow:hidden; height:640px; }}
  #tree-canvas {{ width:100%; height:100%; display:block; cursor:grab; }}
  #tree-canvas:active {{ cursor:grabbing; }}
  .tree-controls {{ position:absolute; bottom:12px; right:12px; display:flex; gap:6px; }}
  .tree-btn {{ background:#111720dd; color:#e2e8f0; border:1px solid #334155; border-radius:4px; padding:5px 10px; font-size:11.5px; font-weight:600; cursor:pointer; }}
  .tree-btn:hover {{ border-color:var(--emerald); color:var(--emerald); }}
  .tree-legend {{ position:absolute; top:10px; left:12px; display:flex; flex-wrap:wrap; gap:10px; background:#0b0f14cc; border:1px solid var(--border); border-radius:4px; padding:5px 10px; font-size:11px; color:#cbd5e1; pointer-events:none; }}
  .lg-dot {{ display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:4px; }}
  #tree-tt {{ display:none; position:absolute; pointer-events:none; background:#090c10f5; border:1px solid #475569; border-radius:6px; padding:8px 11px; max-width:280px; font-size:12px; z-index:60; box-shadow:0 8px 24px rgba(0,0,0,.85); }}
  /* Ascendancy & Keystones / Quests / Skills / Upgrades */
  .grid-3 {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(265px, 1fr)); gap:10px; }}
  .ak-card, .quest-card {{ background:var(--panel2); border:1px solid var(--border); border-radius:5px; padding:11px 13px; }}
  .ak-header {{ display:flex; align-items:center; gap:10px; margin-bottom:6px; }}
  .ak-ico {{ width:38px; height:38px; border-radius:50%; object-fit:contain; background:#0b0f14; border:1px solid #3b4758; padding:2px; flex-shrink:0; }}
  .ak-badge-asc {{ font-size:10px; text-transform:uppercase; letter-spacing:.05em; color:var(--emerald); font-weight:700; }}
  .ak-badge-ks {{ font-size:10px; text-transform:uppercase; letter-spacing:.05em; color:var(--gold); font-weight:700; }}
  .ak-name {{ font-weight:700; font-size:14px; color:#fff; margin:2px 0 0 0; }}
  .ak-line {{ font-size:12px; color:#93c5fd; margin-bottom:2px; }}
  .q-title {{ font-weight:600; font-size:12px; margin-bottom:5px; color:#e2e8f0; }}
  .q-badge {{ display:inline-block; font-size:11px; padding:2px 8px; border-radius:4px; font-weight:600; }}
  .q-on {{ background:#0b2a1e; color:var(--emerald); }} .q-auto {{ background:#0d2538; color:#60a5fa; }} .q-unk {{ background:#2b220b; color:var(--gold); }}
  .skills-grid {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(275px, 1fr)); gap:10px; }}
  .sk-card {{ background:var(--panel2); border:1px solid var(--border); border-radius:5px; padding:10px 12px; }}
  .sk-card-main {{ border-color:#10b98166; }}
  .sk-head {{ display:flex; align-items:center; gap:8px; padding-bottom:6px; border-bottom:1px solid var(--border); margin-bottom:6px; font-weight:700; color:#fff; }}
  .sk-ico {{ width:24px; height:24px; object-fit:contain; }}
  .sk-ico-sm {{ width:18px; height:18px; object-fit:contain; }}
  .sk-act-name {{ flex:1; }}
  .sk-supp {{ display:flex; align-items:center; gap:7px; padding:2.5px 0; font-size:12px; color:#cbd5e1; }}
  .sk-supp-name {{ flex:1; }}
  .sk-lvl {{ font-family:Consolas, monospace; color:var(--muted); font-size:11.5px; }}
  ul.bn {{ margin:0; padding-left:18px; font-size:12.5px; }}
  ul.bn li {{ margin-bottom:4px; }}
  .sev-high {{ color:var(--coral); }} .sev-med {{ color:var(--gold); }} .sev-info {{ color:var(--int); }} .sev-ok {{ color:var(--emerald); }}
  /* 3-Block Intelligible Upgrade Plan */
  .up-sec-head {{ display:flex; align-items:center; gap:10px; margin-bottom:10px; padding-bottom:6px; border-bottom:1px solid var(--border); }}
  .up-step-num {{ width:24px; height:24px; border-radius:50%; background:#0b261d; border:1px solid var(--emerald); color:var(--emerald); font-weight:800; font-size:12px; display:inline-flex; align-items:center; justify-content:center; flex-shrink:0; }}
  .up-sec-title {{ font-weight:700; font-size:13.5px; color:#fff; }}
  .up-sec-sub {{ font-size:11.5px; color:var(--muted); }}
  .tu-card {{ background:var(--panel2); border:1px solid var(--border); border-radius:5px; padding:11px 13px; display:flex; flex-direction:column; gap:5px; }}
  .tu-top {{ display:flex; justify-content:space-between; align-items:center; font-size:10.5px; }}
  .tu-badge-qual {{ background:#112236; color:#7dd3fc; padding:2px 7px; border-radius:3px; font-weight:700; }}
  .tu-badge-anoint {{ background:#271738; color:#d8b4fe; padding:2px 7px; border-radius:3px; font-weight:700; }}
  .tu-slot {{ color:var(--muted); font-weight:600; text-transform:uppercase; }}
  .tu-item {{ font-weight:700; color:#fff; font-size:13px; }}
  .tu-act {{ color:var(--emerald); font-weight:600; font-size:12.5px; }}
  .tu-cost {{ font-size:11.5px; color:#fde047; }}
  .tu-ben {{ font-size:11.5px; color:var(--muted); }}
  .prot-banner {{ background:#181610; border:1px solid #4d3d18; color:#fde68a; border-radius:5px; padding:8px 12px; font-size:12px; margin-bottom:12px; }}
  .swaps-list {{ display:flex; flex-direction:column; gap:12px; }}
  .swap-card {{ background:var(--panel2); border:1px solid #2b3646; border-radius:6px; overflow:hidden; }}
  .swap-header {{ display:flex; justify-content:space-between; align-items:center; background:#131922; padding:8px 14px; border-bottom:1px solid var(--border); }}
  .swap-slot {{ font-weight:800; font-size:12px; color:var(--emerald); letter-spacing:.04em; }}
  .swap-price {{ font-family:Consolas, monospace; font-weight:800; font-size:13px; color:#fde047; background:#241e0e; border:1px solid #574517; padding:2px 9px; border-radius:4px; }}
  .swap-cols {{ display:grid; grid-template-columns:1fr 1fr 1.12fr; gap:0; }}
  @media (max-width: 860px) {{ .swap-cols {{ grid-template-columns:1fr; }} }}
  .swap-box {{ padding:12px 14px; border-right:1px solid var(--border); display:flex; flex-direction:column; gap:7px; }}
  .swap-box:last-child {{ border-right:none; }}
  .swap-old {{ background:#151a21; }}
  .swap-new {{ background:#131d22; }}
  .swap-impact {{ background:#11171f; }}
  .swap-lbl {{ font-size:10px; font-weight:800; letter-spacing:.07em; color:var(--muted); text-transform:uppercase; }}
  .swap-lbl-new {{ color:var(--teal); }} .swap-lbl-imp {{ color:#7dd3fc; }}
  .swap-item-head {{ display:flex; align-items:center; gap:10px; padding-bottom:6px; border-bottom:1px solid #232c37; }}
  .cmp-ico {{ width:38px; height:38px; object-fit:contain; background:#0b0f14; border:1px solid #334155; border-radius:4px; padding:2px; flex-shrink:0; }}
  .swap-it-name {{ font-weight:700; font-size:13px; color:#e2e8f0; }}
  .swap-it-base {{ font-size:11px; color:var(--muted); }}
  .swap-mods {{ font-size:11.5px; color:#94a3b8; line-height:1.4; }}
  .cmp-mod-new {{ color:#bfdbfe; }}
  .imp-row {{ display:flex; justify-content:space-between; font-size:12px; padding:2px 0; border-bottom:1px dashed #1e2631; }}
  .swap-verdict {{ font-size:12px; color:#e2e8f0; background:#0d141c; border-left:3px solid var(--emerald); padding:7px 9px; border-radius:3px; margin-top:2px; }}
  .swap-actions {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:auto; padding-top:4px; }}
  .btn-trade-pri {{ background:#0b291e; color:var(--emerald); border:1px solid var(--emerald); border-radius:4px; padding:6px 11px; font-weight:700; font-size:12px; text-decoration:none; }}
  .btn-trade-pri:hover {{ background:var(--emerald); color:#04120c; }}
  .btn-trade-sec {{ background:#161e29; color:#cbd5e1; border:1px solid #334155; border-radius:4px; padding:6px 10px; font-size:11.5px; text-decoration:none; }}
  .btn-trade-sec:hover {{ border-color:#64748b; color:#fff; }}
  .craft-verdict-box {{ background:var(--panel2); border:1px solid var(--border); border-radius:6px; padding:12px 14px; }}
  .verdict-pill {{ display:inline-block; font-size:11.5px; font-weight:800; padding:4px 10px; border-radius:4px; letter-spacing:.03em; }}
  .vp-buy {{ background:#0b2a1e; color:var(--emerald); border:1px solid var(--emerald); }}
  .vp-craft {{ background:#2b220b; color:#fde047; border:1px solid #eab308; }}
  .tree-tabs-bar {{ display:flex; flex-wrap:wrap; align-items:center; gap:6px; padding:8px 14px; background:#10161e; border-bottom:1px solid var(--border); }}
  .tab-btn-sm {{ padding:4px 10px; font-size:11.5px; }}
  .diff-panel {{ background:#0e131a; border-top:1px solid var(--border); padding:12px 14px; border-radius:0 0 6px 6px; }}
  .diff-metrics {{ display:flex; flex-wrap:wrap; gap:6px; margin-bottom:10px; }}
  .dm-pill {{ font-size:11.5px; font-family:Consolas, monospace; padding:3px 8px; border-radius:4px; background:#151c25; border:1px solid var(--border); color:#e2e8f0; }}
  .dm-pos {{ border-color:#10b98166; color:#6ee7b7; background:#091f17; }}
  .dm-neg {{ border-color:#ef444466; color:#fca5a5; background:#231113; }}
  .diff-cols {{ display:grid; grid-template-columns:1fr 1fr; gap:10px; }}
  @media (max-width: 720px) {{ .diff-cols {{ grid-template-columns:1fr; }} }}
  .diff-box {{ background:var(--panel2); border:1px solid var(--border); border-radius:5px; padding:9px 11px; }}
  .diff-box-add {{ border-color:#10b98155; }}
  .diff-box-rem {{ border-color:#ef444455; }}
  .diff-title {{ font-size:11px; font-weight:800; letter-spacing:.05em; text-transform:uppercase; margin-bottom:6px; }}
  .diff-node-btn {{ display:block; width:100%; text-align:left; background:#0d131b; border:1px solid #263140; border-radius:4px; padding:6px 9px; margin-bottom:5px; cursor:pointer; color:#e2e8f0; transition:border-color .15s; }}
  .diff-node-btn:hover {{ border-color:#64748b; background:#141d28; }}
  .diff-node-name {{ font-weight:700; font-size:12px; display:flex; justify-content:space-between; }}
  .diff-node-sd {{ font-size:11px; color:#93c5fd; margin-top:2px; }}
  .diff-item-row {{ font-size:12px; padding:4px 0; border-bottom:1px dashed #232c37; color:#cbd5e1; }}
  .hist-row {{ background:var(--panel2); border:1px solid var(--border); border-radius:5px; padding:8px 11px; margin-bottom:7px; }}
  .hist-cur {{ border-color:var(--emerald); background:#0c1c17; }}
  .hist-head {{ display:flex; flex-wrap:wrap; align-items:center; gap:8px; font-size:12px; margin-bottom:4px; }}
  .hist-ver {{ font-weight:800; color:var(--emerald); background:#082018; border:1px solid #10b98166; padding:1px 7px; border-radius:4px; font-family:Consolas,monospace; }}
  .hist-stats {{ font-family:Consolas,monospace; color:#e2e8f0; font-size:11.5px; }}
  .hist-deltas {{ display:flex; flex-wrap:wrap; gap:6px; margin-left:auto; }}
  .hist-changes {{ font-size:11.5px; color:#cbd5e1; line-height:1.4; }}
  .muted {{ color:var(--muted); }}
</style>
</head>
<body>
<div class="topnav">
  <div class="brand"><span>poe.ninja</span><span style="color:#475569;font-weight:400;">×</span><span>PathOfAI</span><span class="brand-pill">POE 2 • 1.0</span></div>
  <div class="live-pill"><span class="live-dot"></span><span>Headless PoB2 Live</span></div>
</div>

<div class="container">
  {tab_buttons_html}

  <div class="banner">
    <div class="banner-left">
      {portrait_html}
      <div>
        <div class="league-tag">{_esc(league)} LEAGUE</div>
        <h1 class="char-name">{_esc(build_title)}{ver_badge_html}</h1>
        <div class="char-sub">Level {lvl} {_esc(asc)}</div>
      </div>
    </div>
    <div class="banner-right">
      <div class="meta-line">{_esc(rate_str)}</div>
      <div class="subsec-title" style="margin:0;">IMPORT CODE FOR PATH OF BUILDING</div>
      <div class="pob-box">
        <div class="pob-preview" id="pob-preview">{_esc(default_share[:22])}...</div>
        <button class="btn-emerald" onclick="navigator.clipboard.writeText(document.getElementById('pob-code').value);this.textContent='Copiado!';setTimeout(()=>this.textContent='Copiar Share Code',1800)">Copiar Share Code</button>
        <textarea id="pob-code" style="display:none">{_esc(default_share)}</textarea>
      </div>
    </div>
  </div>

  {panes_html}

  <div class="panel" style="margin-top:14px;" id="passive-tree-panel">
    <div class="panel-head"><span>Passive tree</span><span class="muted" id="tree-counts" style="font-family:Consolas,monospace;">{_esc(default_counts)}</span></div>
    {tree_tab_buttons_html}
    <div class="tree-wrap" style="border-radius:0;">
      <canvas id="tree-canvas"></canvas>
      <div class="tree-legend">
        <span><i class="lg-dot" style="background:#f59e0b;"></i>Alocado</span>
        <span><i class="lg-dot" style="background:#10b981;"></i>+ Adicionado (IA)</span>
        <span><i class="lg-dot" style="background:#ef4444;"></i>- Removido (IA)</span>
        <span class="muted">Scroll: Zoom • Arrastar: Mover</span>
      </div>
      <div class="tree-controls">
        <button class="tree-btn" id="btn-focus-diff" onclick="fitDiff()" style="border-color:#10b98188;color:#6ee7b7;display:none;">Focar Alterações</button>
        <button class="tree-btn" onclick="fitTree(true)">Focar Caminho</button>
        <button class="tree-btn" onclick="fitTree(false)">Árvore Completa</button>
      </div>
      <div id="tree-tt"></div>
    </div>
    <div class="diff-panel" id="tree-diff-panel"></div>
  </div>

  <div class="panel" style="margin-top:14px;">
    <div class="panel-head"><span>Quest Rewards (9 Permanentes da Campanha) &amp; Diagnóstico</span></div>
    <div class="panel-body">
      <div class="grid-3" style="margin-bottom:12px;">{"".join(quest_cards)}</div>
      <ul class="bn">{bn_html}</ul>
    </div>
  </div>

  <div class="panel" style="margin-top:14px;">
    <div class="panel-head"><span>Skills</span><span class="muted">{len(skills_cards)} grupos</span></div>
    <div class="panel-body"><div class="skills-grid">{"".join(skills_cards)}</div></div>
  </div>

  {history_section}

  {audit_section}
</div>

<script>
const TREE_PAYLOAD = {tree_json_str};
let curTabIdx = TREE_PAYLOAD.defaultTab || 0;
const graph = TREE_PAYLOAD.graph || {{nodes:[], edges:[], bounds:{{}}}};
const nodeById = new Map();
for (const n of (graph.nodes || [])) nodeById.set(n.id, n);

const canvas = document.getElementById('tree-canvas');
const ctx = canvas.getContext('2d');
const tt = document.getElementById('tree-tt');
let cam = {{ x: 0, y: 0, scale: 0.035 }};
let dragging = false, lastX = 0, lastY = 0, hoveredNode = null;

function resizeCanvas() {{
  const rect = canvas.parentElement.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvas.width = rect.width * dpr;
  canvas.height = rect.height * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  drawTree();
}}

function getAllocSets(tabIdx) {{
  const baseAlloc = new Set((TREE_PAYLOAD.tabs[0] && TREE_PAYLOAD.tabs[0].alloc) || []);
  const curAlloc = new Set((TREE_PAYLOAD.tabs[tabIdx] && TREE_PAYLOAD.tabs[tabIdx].alloc) || []);
  const added = new Set(), removed = new Set();
  if (tabIdx > 0) {{
    for (const id of curAlloc) if (!baseAlloc.has(id)) added.add(id);
    for (const id of baseAlloc) if (!curAlloc.has(id)) removed.add(id);
  }}
  return {{ curAlloc, added, removed }};
}}

function fitTree(focusAllocated) {{
  const rect = canvas.parentElement.getBoundingClientRect();
  const {{ curAlloc, removed }} = getAllocSets(curTabIdx);
  let minX = 1e9, maxX = -1e9, minY = 1e9, maxY = -1e9, cnt = 0;
  for (const n of (graph.nodes || [])) {{
    if (!focusAllocated || curAlloc.has(n.id) || removed.has(n.id)) {{
      if (n.x < minX) minX = n.x;
      if (n.x > maxX) maxX = n.x;
      if (n.y < minY) minY = n.y;
      if (n.y > maxY) maxY = n.y;
      cnt++;
    }}
  }}
  if (cnt < 2) {{
    const b = graph.bounds || {{minX:-12000,maxX:12000,minY:-12000,maxY:12000}};
    minX = b.minX; maxX = b.maxX; minY = b.minY; maxY = b.maxY;
  }}
  const pad = focusAllocated ? 2200 : 1200;
  const w = Math.max(2000, (maxX - minX) + pad * 2);
  const h = Math.max(2000, (maxY - minY) + pad * 2);
  cam.scale = Math.min(rect.width / w, rect.height / h);
  cam.x = (minX + maxX) / 2;
  cam.y = (minY + maxY) / 2;
  drawTree();
}}

function worldToScreen(wx, wy, w, h) {{
  return [(wx - cam.x) * cam.scale + w / 2, (wy - cam.y) * cam.scale + h / 2];
}}

function screenToWorld(sx, sy, w, h) {{
  return [(sx - w / 2) / cam.scale + cam.x, (sy - h / 2) / cam.scale + cam.y];
}}

function drawTree() {{
  const rect = canvas.parentElement.getBoundingClientRect();
  const w = rect.width, h = rect.height;
  ctx.clearRect(0, 0, w, h);
  if (!graph.nodes || graph.nodes.length === 0) return;

  const {{ curAlloc, added, removed }} = getAllocSets(curTabIdx);

  // Subtle concentric radial guide rings (PoE2 tree background ambiance)
  ctx.save();
  const [cx, cy] = worldToScreen(0, 0, w, h);
  ctx.strokeStyle = '#141c26';
  ctx.lineWidth = 1;
  for (const r of [2500, 5500, 8800, 12000]) {{
    ctx.beginPath();
    ctx.arc(cx, cy, r * cam.scale, 0, Math.PI * 2);
    ctx.stroke();
  }}
  ctx.restore();

  // 1) Unallocated edges
  ctx.beginPath();
  ctx.strokeStyle = '#1d2530';
  ctx.lineWidth = Math.max(0.8, 22 * cam.scale);
  for (const [a, b] of (graph.edges || [])) {{
    const aOn = curAlloc.has(a) || removed.has(a);
    const bOn = curAlloc.has(b) || removed.has(b);
    if (aOn && bOn) continue;
    const na = nodeById.get(a), nb = nodeById.get(b);
    if (!na || !nb) continue;
    const [x1, y1] = worldToScreen(na.x, na.y, w, h);
    const [x2, y2] = worldToScreen(nb.x, nb.y, w, h);
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
  }}
  ctx.stroke();

  // 2) Allocated / Diff edges
  for (const [a, b] of (graph.edges || [])) {{
    const aCur = curAlloc.has(a), bCur = curAlloc.has(b);
    const aRem = removed.has(a), bRem = removed.has(b);
    if (!((aCur && bCur) || (aRem && bRem) || (aCur && bRem) || (aRem && bCur))) continue;
    const na = nodeById.get(a), nb = nodeById.get(b);
    if (!na || !nb) continue;
    const [x1, y1] = worldToScreen(na.x, na.y, w, h);
    const [x2, y2] = worldToScreen(nb.x, nb.y, w, h);
    ctx.beginPath();
    if (aRem || bRem) {{
      ctx.strokeStyle = '#ef4444aa';
    }} else if (added.has(a) || added.has(b)) {{
      ctx.strokeStyle = '#10b981';
    }} else {{
      ctx.strokeStyle = '#f59e0b';
    }}
    ctx.lineWidth = Math.max(1.8, 46 * cam.scale);
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
  }}

  // 3) Nodes
  for (const n of graph.nodes) {{
    const [sx, sy] = worldToScreen(n.x, n.y, w, h);
    if (sx < -20 || sx > w + 20 || sy < -20 || sy > h + 20) continue;
    const isCur = curAlloc.has(n.id);
    const isAdd = added.has(n.id);
    const isRem = removed.has(n.id);
    const active = isCur || isRem;

    let baseR = 38;
    if (n.k === 'KS') baseR = 96;
    else if (n.k === 'NT' || n.k === 'AN') baseR = 66;
    else if (n.k === 'S') baseR = 64;
    else if (n.k === 'ST' || n.k === 'AS') baseR = 80;
    const r = Math.max(active ? 2.6 : 1.5, baseR * cam.scale);

    let fill = '#2b3646', stroke = '#3f4e63';
    if (isRem) {{ fill = '#ef4444'; stroke = '#fecaca'; }}
    else if (isAdd) {{ fill = '#10b981'; stroke = '#a7f3d0'; }}
    else if (isCur) {{ fill = (n.k === 'KS' || n.k === 'NT' || n.k === 'AN') ? '#fde047' : '#f59e0b'; stroke = '#fef08a'; }}
    else if (n.k === 'KS') {{ fill = '#1e293b'; stroke = '#64748b'; }}
    else if (n.k === 'NT' || n.k === 'AN') {{ fill = '#222d3d'; stroke = '#52637a'; }}

    ctx.beginPath();
    if (n.k === 'KS') {{
      ctx.moveTo(sx, sy - r * 1.2);
      ctx.lineTo(sx + r * 1.2, sy);
      ctx.lineTo(sx, sy + r * 1.2);
      ctx.lineTo(sx - r * 1.2, sy);
      ctx.closePath();
    }} else {{
      ctx.arc(sx, sy, r, 0, Math.PI * 2);
    }}
    ctx.fillStyle = fill;
    ctx.fill();
    if (isRem || isAdd) {{
      ctx.beginPath();
      ctx.arc(sx, sy, r + 5.5, 0, Math.PI * 2);
      ctx.strokeStyle = isAdd ? 'rgba(16,185,129,0.75)' : 'rgba(239,68,68,0.75)';
      ctx.lineWidth = 2;
      ctx.stroke();
    }}
    if (active || n.k === 'KS' || n.k === 'NT' || hoveredNode === n) {{
      ctx.lineWidth = (hoveredNode === n) ? 2.2 : (active ? 1.4 : 0.9);
      ctx.strokeStyle = (hoveredNode === n) ? '#ffffff' : stroke;
      ctx.stroke();
    }}
  }}
}}

function focusNode(id) {{
  const n = nodeById.get(id);
  if (!n) return;
  cam.x = n.x;
  cam.y = n.y;
  cam.scale = Math.max(cam.scale, 0.14);
  hoveredNode = n;
  drawTree();
  const rect = canvas.parentElement.getBoundingClientRect();
  const [sx, sy] = worldToScreen(n.x, n.y, rect.width, rect.height);
  const {{ curAlloc, added, removed }} = getAllocSets(curTabIdx);
  let st = '<span style="color:#8893a2">Não alocado</span>';
  if (removed.has(n.id)) st = '<span style="color:#ef4444;font-weight:700">- Removido pela IA</span>';
  else if (added.has(n.id)) st = '<span style="color:#10b981;font-weight:700">+ Adicionado pela IA</span>';
  else if (curAlloc.has(n.id)) st = '<span style="color:#f59e0b;font-weight:700">● Alocado</span>';
  const sdHtml = (n.sd || []).map(s => `<div style="color:#93c5fd;margin-top:2px;">${{s}}</div>`).join('');
  tt.innerHTML = `<div style="font-weight:700;color:#fff;font-size:13px;">${{n.dn || ('#' + n.id)}}</div><div style="font-size:11px;margin-bottom:4px;">${{st}}</div>${{sdHtml}}`;
  tt.style.display = 'block';
  tt.style.left = Math.min(rect.width - 290, Math.max(10, sx + 16)) + 'px';
  tt.style.top = Math.min(rect.height - 110, Math.max(10, sy - 16)) + 'px';
}}

function fitDiff() {{
  const rect = canvas.parentElement.getBoundingClientRect();
  const {{ added, removed }} = getAllocSets(curTabIdx);
  let minX = 1e9, maxX = -1e9, minY = 1e9, maxY = -1e9, cnt = 0;
  for (const id of [...added, ...removed]) {{
    const n = nodeById.get(id);
    if (!n) continue;
    if (n.x < minX) minX = n.x;
    if (n.x > maxX) maxX = n.x;
    if (n.y < minY) minY = n.y;
    if (n.y > maxY) maxY = n.y;
    cnt++;
  }}
  if (cnt === 0) {{ fitTree(true); return; }}
  const pad = 1100;
  const w = Math.max(1600, (maxX - minX) + pad * 2);
  const h = Math.max(1400, (maxY - minY) + pad * 2);
  cam.scale = Math.min(0.18, Math.min(rect.width / w, rect.height / h));
  cam.x = (minX + maxX) / 2;
  cam.y = (minY + maxY) / 2;
  drawTree();
}}

function fmtNum(v) {{
  const sign = v > 0 ? '+' : '';
  return sign + Number(v).toLocaleString('pt-BR');
}}

function renderTreeDiffPanel() {{
  const panel = document.getElementById('tree-diff-panel');
  const btnFocusDiff = document.getElementById('btn-focus-diff');
  if (!panel) return;
  if (curTabIdx === 0) {{
    if (btnFocusDiff) btnFocusDiff.style.display = 'none';
    panel.innerHTML = `<div class="muted" style="font-size:12px;">Aba <strong>Original</strong> selecionada. Clique em outra aba acima para ver a lista exata de nós adicionados/removidos e clicar para dar zoom no nó.</div>`;
    return;
  }}
  const tab = TREE_PAYLOAD.tabs[curTabIdx] || {{}};
  const {{ added, removed }} = getAllocSets(curTabIdx);
  if (btnFocusDiff) btnFocusDiff.style.display = (added.size + removed.size > 0) ? '' : 'none';

  const metricsHtml = (tab.metric_deltas || []).map(md => {{
    const cls = md.delta > 0 ? 'dm-pos' : 'dm-neg';
    return `<span class="dm-pill ${{cls}}">${{md.lbl}}: <strong>${{fmtNum(md.delta)}}${{md.suf}}</strong> (${{Number(md.val).toLocaleString('pt-BR')}}${{md.suf}})</span>`;
  }}).join('');

  const itemsHtml = (tab.item_changes && tab.item_changes.length)
    ? `<div class="diff-box" style="margin-bottom:10px;"><div class="diff-title" style="color:#fde047;">Itens Alterados (${{tab.item_changes.length}})</div>` +
      tab.item_changes.map(ic => `<div class="diff-item-row"><strong>${{ic.slot}}:</strong> ${{ic.from}} → <span style="color:#fde047;">${{ic.to}}</span>${{ic.note ? ` <span class="muted">(${{ic.note}})</span>` : ''}}</div>`).join('') +
      `</div>`
    : '';

  const buildNodeCards = (ids, color, prefix) => {{
    const arr = [...ids].map(id => nodeById.get(id)).filter(Boolean);
    arr.sort((a, b) => (a.k === 'NT' || a.k === 'KS' ? 0 : 1) - (b.k === 'NT' || b.k === 'KS' ? 0 : 1) || (a.dn || '').localeCompare(b.dn || ''));
    if (!arr.length) return `<div class="muted" style="font-size:11.5px;">Nenhum nó.</div>`;
    return arr.map(n => {{
      const sds = (n.sd || []).join(' • ');
      return `<button class="diff-node-btn" onclick="focusNode(${{n.id}})">
        <div class="diff-node-name"><span style="color:${{color}};">${{prefix}} ${{n.dn || ('Nó #' + n.id)}}</span><span class="muted" style="font-size:10.5px;">clique p/ focar ↗</span></div>
        ${{sds ? `<div class="diff-node-sd">${{sds}}</div>` : ''}}
      </button>`;
    }}).join('');
  }};

  panel.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <strong style="font-size:12.5px;color:#fff;">Lista de Alterações — ${{tab.title || ''}} <span class="muted">(vs. Original)</span></strong>
      <span class="muted" style="font-size:11.5px;">+${{added.size}} adicionados • -${{removed.size}} removidos</span>
    </div>
    ${{metricsHtml ? `<div class="diff-metrics">${{metricsHtml}}</div>` : ''}}
    ${{itemsHtml}}
    <div class="diff-cols">
      <div class="diff-box diff-box-add">
        <div class="diff-title" style="color:#10b981;">+ Nós Adicionados (${{added.size}} pts)</div>
        ${{buildNodeCards(added, '#6ee7b7', '+')}}
      </div>
      <div class="diff-box diff-box-rem">
        <div class="diff-title" style="color:#ef4444;">- Nós Removidos (${{removed.size}} pts)</div>
        ${{buildNodeCards(removed, '#fca5a5', '-')}}
      </div>
    </div>
  `;
}}

canvas.addEventListener('mousedown', e => {{ dragging = true; lastX = e.clientX; lastY = e.clientY; }});
window.addEventListener('mouseup', () => {{ dragging = false; }});
canvas.addEventListener('mousemove', e => {{
  const rect = canvas.getBoundingClientRect();
  const mx = e.clientX - rect.left, my = e.clientY - rect.top;
  if (dragging) {{
    cam.x -= (e.clientX - lastX) / cam.scale;
    cam.y -= (e.clientY - lastY) / cam.scale;
    lastX = e.clientX; lastY = e.clientY;
    drawTree();
    return;
  }}
  const [wx, wy] = screenToWorld(mx, my, rect.width, rect.height);
  const hitRadius = Math.max(130, 11 / cam.scale);
  let best = null, bestD2 = hitRadius * hitRadius;
  for (const n of (graph.nodes || [])) {{
    if (!n.dn) continue;
    const dx = n.x - wx, dy = n.y - wy;
    const d2 = dx * dx + dy * dy;
    if (d2 < bestD2) {{ bestD2 = d2; best = n; }}
  }}
  if (best !== hoveredNode) {{
    hoveredNode = best;
    drawTree();
  }}
  if (best) {{
    const {{ curAlloc, added, removed }} = getAllocSets(curTabIdx);
    let st = '<span style="color:#8893a2">Não alocado</span>';
    if (removed.has(best.id)) st = '<span style="color:#ef4444;font-weight:700">- Removido pela IA</span>';
    else if (added.has(best.id)) st = '<span style="color:#10b981;font-weight:700">+ Adicionado pela IA</span>';
    else if (curAlloc.has(best.id)) st = '<span style="color:#f59e0b;font-weight:700">● Alocado</span>';
    const sdHtml = (best.sd || []).map(s => `<div style="color:#93c5fd;margin-top:2px;">${{s}}</div>`).join('');
    tt.innerHTML = `<div style="font-weight:700;color:#fff;font-size:13px;">${{best.dn}}</div><div style="font-size:11px;margin-bottom:4px;">${{st}}</div>${{sdHtml}}`;
    tt.style.display = 'block';
    tt.style.left = Math.min(rect.width - 290, mx + 14) + 'px';
    tt.style.top = Math.max(10, my - 10) + 'px';
  }} else {{
    tt.style.display = 'none';
  }}
}});

canvas.addEventListener('mouseleave', () => {{ tt.style.display = 'none'; hoveredNode = null; drawTree(); }});
canvas.addEventListener('wheel', e => {{
  e.preventDefault();
  const rect = canvas.getBoundingClientRect();
  const mx = e.clientX - rect.left, my = e.clientY - rect.top;
  const [wx, wy] = screenToWorld(mx, my, rect.width, rect.height);
  const factor = e.deltaY < 0 ? 1.18 : (1 / 1.18);
  cam.scale = Math.max(0.012, Math.min(0.35, cam.scale * factor));
  cam.x = wx - (mx - rect.width / 2) / cam.scale;
  cam.y = wy - (my - rect.height / 2) / cam.scale;
  drawTree();
}}, {{ passive: false }});

function switchVariant(idx) {{
  curTabIdx = idx;
  document.querySelectorAll('.tab-pane').forEach(el => {{
    el.style.display = (Number(el.dataset.tabIdx) === idx) ? '' : 'none';
  }});
  document.querySelectorAll('[data-tab-btn]').forEach(btn => {{
    btn.classList.toggle('tab-btn-active', Number(btn.dataset.tabBtn) === idx);
  }});
  const t = TREE_PAYLOAD.tabs[idx];
  if (t) {{
    document.getElementById('pob-code').value = t.share_code || '';
    document.getElementById('pob-preview').textContent = (t.share_code || '').slice(0, 22) + '...';
    document.getElementById('tree-counts').textContent = t.counts || '';
  }}
  hoveredNode = null;
  tt.style.display = 'none';
  renderTreeDiffPanel();
  if (idx > 0) fitDiff(); else fitTree(true);
}}

window.addEventListener('resize', resizeCanvas);
setTimeout(() => {{ resizeCanvas(); renderTreeDiffPanel(); if (curTabIdx > 0) fitDiff(); else fitTree(true); }}, 30);
</script>
</body>
</html>"""


def render_compact_markdown(
    map_bundle: dict[str, Any],
    boss_bundle: dict[str, Any] | None = None,
    economy: dict[str, Any] | None = None,
    html_path: str = "",
) -> str:
    """Short token-efficient summary returned to the LLM."""
    m = map_bundle.get("metrics") or {}
    bm = (boss_bundle or {}).get("metrics") or m
    cs = map_bundle.get("campaignSpiritQuests") or {}
    lvl = int(map_bundle.get("level") or 80)
    bns = detect_bottlenecks(m, campaign_spirit=cs, level=lvl)
    bn_text = "; ".join(f"[{b['severity']}] {b['msg']}" for b in bns) if bns else "Nenhum gargalo crítico"
    rates = (economy or {}).get("rates_per_divine") or {}
    rate_str = f"1 Div = {rates.get('exalted', '?')} Ex / {rates.get('chaos', '?')} Chaos" if rates else "N/A"
    eff_unres = cs.get("effectiveSpiritUnreserved", m.get("SpiritUnreserved", 0))
    eff_tot = cs.get("effectiveSpirit", m.get("Spirit", 0))
    return (
        f"Build: {Path(str(map_bundle.get('buildName') or '')).stem} ({map_bundle.get('className')}/{map_bundle.get('ascendClassName')} Lv{lvl})\n"
        f"DPS MAP/BOSS: {_fmt_num(m.get('CombinedDPS'))} / {_fmt_num(bm.get('CombinedDPS'))} | EHP: {_fmt_num(m.get('TotalEHP'))}\n"
        f"Pools/Res: Life {_fmt_num(m.get('Life'))}, ES {_fmt_num(m.get('EnergyShield'))}, Res {m.get('FireResist',0):.0f}/{m.get('ColdResist',0):.0f}/{m.get('LightningResist',0):.0f}/{m.get('ChaosResist',0):.0f}% | MaxHit Phys/Chaos: {_fmt_num(m.get('PhysicalMaximumHitTaken'))}/{_fmt_num(m.get('ChaosMaximumHitTaken'))}\n"
        f"Conforto: ManaNet {m.get('NetManaSustain',0):+.1f}/s | Move {(float(m.get('EffectiveMovementSpeedMod',1))-1)*100:+.1f}% | Spirit {eff_unres:+.0f}/{eff_tot:.0f}\n"
        f"Gargalos: {bn_text}\n"
        f"Economia ({(economy or {}).get('league', 'N/A')}): {rate_str}\n"
        f"HTML Dashboard: {html_path}\n"
        f"Share Code (prefix): {str(map_bundle.get('share_code', ''))[:48]}... ({len(str(map_bundle.get('share_code', '')))} chars)"
    )
