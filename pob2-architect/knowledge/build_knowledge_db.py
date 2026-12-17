"""Build a compact, queryable SQLite + FTS5 knowledge base (poe2.db) from local PoB2 data.

Indexes:
  - Passive tree nodes (Keystone, Notable, Ascendancy, Socket, Normal)
  - Unique items (Data/Uniques/*.lua)
  - Gems & Supports (Data/Gems.lua + Data/Skills/*.lua)
  - Item bases (Data/Bases/*.lua)
  - Runes & Liquid Emotions (Data/ModRunes.lua, Data/LiquidEmotions.lua)

Derives synergy roles on every entry:
  - enables: states/ailments/charges this entity activates
  - requires_condition: conditions needed for the effect to work
  - downsides: explicit penalties/risks (even those PoB EHP may not model)
  - mitigates: defensive countermeasures (e.g. reduced enemy crit bonus)
  - sustains: recovery mechanics (regen, leech, recoup, ES recharge, low life sustain)
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from pathlib import Path
from typing import Any

POB2_APPDATA = Path(os.environ.get("APPDATA", "")) / "Path of Building Community (PoE2)"
KNOWLEDGE_DIR = Path(__file__).resolve().parent
DB_PATH = KNOWLEDGE_DIR / "poe2.db"


def _classify_roles(text: str, name: str = "", kind: str = "") -> dict[str, list[str]]:
    tl = text.lower()
    enables: set[str] = set()
    requires: set[str] = set()
    downsides: set[str] = set()
    mitigates: set[str] = set()
    sustains: set[str] = set()

    # --- Enables ---
    if any(k in tl for k in ("considered on low life", "count as on low life", "cannot recover life to above low life", "reserves life")):
        enables.add("low_life")
    if "extra cold damage" in tl or "adds " in tl and "cold damage" in tl or "damage converted to cold" in tl:
        enables.add("cold_damage")
        enables.add("chill")
    if "chill" in tl and "taken" not in tl and "reduced" not in tl:
        enables.add("chill")
    if "extra fire damage" in tl or ("adds " in tl and "fire damage" in tl) or "chance to ignite" in tl:
        enables.add("fire_damage")
        enables.add("ignite")
    if "extra lightning damage" in tl or ("adds " in tl and "lightning damage" in tl) or "chance to shock" in tl:
        enables.add("lightning_damage")
        enables.add("shock")
    if "power charge" in tl and ("gain" in tl or "grant" in tl):
        enables.add("power_charge")
    if "frenzy charge" in tl and ("gain" in tl or "grant" in tl):
        enables.add("frenzy_charge")
    if "endurance charge" in tl and ("gain" in tl or "grant" in tl):
        enables.add("endurance_charge")
    if "gain" in tl and "rage" in tl:
        enables.add("rage")
    if "from keystone" in tl or "without being connected" in tl:
        enables.add("disconnected_allocation")

    # --- Requires Condition ---
    if "on low life" in tl or "when on low life" in tl or "while on low life" in tl:
        requires.add("low_life")
    if "on low mana" in tl or "while on low mana" in tl:
        requires.add("low_mana")
    if "against chilled" in tl:
        requires.add("chilled_enemy")
    if "against frozen" in tl or "when the marked target is frozen" in tl:
        requires.add("frozen_enemy")
    if "against ignited" in tl or "against burning" in tl:
        requires.add("ignited_enemy")
    if "against shocked" in tl:
        requires.add("shocked_enemy")
    if "while shapeshifted" in tl:
        requires.add("shapeshifted")
    if "shapeshifted to an animal form recently" in tl:
        requires.add("shapeshifted_recently")
    if "while channelling" in tl or "channelling skills" in tl:
        requires.add("channelling")
    if "been hit recently" in tl:
        requires.add("hit_recently")
    if "while stationary" in tl:
        requires.add("stationary")
    if "used a flask" in tl or "used a life flask" in tl or "used a mana flask" in tl:
        requires.add("flask_recently")
    if "consumed a power charge" in tl:
        requires.add("consumed_power_charge")
    if "consumed a frenzy charge" in tl:
        requires.add("consumed_frenzy_charge")
    if "for each elemental ailment" in tl or "for each type of elemental ailment" in tl:
        requires.add("multiple_ailments")

    # --- Downsides ---
    if "hits against you have" in tl and ("more critical damage bonus" in tl or "increased critical" in tl):
        downsides.add("enemy_crit_damage_taken")
    if "you have no mana" in tl:
        downsides.add("no_mana")
    if "you have no spirit" in tl:
        downsides.add("no_spirit")
    if "energy shield does not recharge" in tl:
        downsides.add("no_es_recharge")
    if "cannot recover energy shield from regeneration" in tl:
        downsides.add("no_es_regen")
    if "cannot recover life other than from leech" in tl:
        downsides.add("no_life_regen_or_flask")
    if "cannot recover life to above low life" in tl:
        downsides.add("capped_at_low_life")
    if "less spirit" in tl or "less reservation efficiency" in tl:
        downsides.add("spirit_penalty")
    if "less mana recovery" in tl:
        downsides.add("mana_recovery_penalty")
    if "deal no " in tl:
        downsides.add("damage_type_lockout")
    if "never deal critical hits" in tl:
        downsides.add("no_crits")
    if "your critical damage bonus is" in tl:
        downsides.add("fixed_crit_multi")
    if "cannot be rerolled" in tl:
        downsides.add("no_crit_reroll")
    if "movement speed bonus from sprinting is halved" in tl:
        downsides.add("sprinting_penalty")
    if "totems reserve" in tl:
        downsides.add("totem_spirit_cost")
    if "lose " in tl and "on kill" in tl:
        downsides.add("loss_on_kill")

    # --- Mitigates ---
    if "hits against you have" in tl and "reduced critical damage bonus" in tl:
        mitigates.add("enemy_crit_damage_taken")
    if "critical hit chance against you is unlucky" in tl or "damage of enemies hitting you is unlucky" in tl:
        mitigates.add("enemy_crit_damage_taken")
        mitigates.add("hit_damage_taken")
    if "chaos resistance" in tl or "armour also applies to chaos damage" in tl:
        mitigates.add("chaos_damage")
    if "armour also applies to elemental damage" in tl or "maximum fire resistance" in tl or "maximum cold resistance" in tl or "maximum lightning resistance" in tl:
        mitigates.add("elemental_damage")
    if "taken from mana before life" in tl:
        mitigates.add("hit_damage_taken")
    if "cannot be light stunned" in tl or "stun threshold" in tl:
        mitigates.add("stun")
    if "avoid death" in tl:
        mitigates.add("one_shot")

    # --- Sustains ---
    if "regenerate " in tl and "life per second" in tl:
        sustains.add("life_regen")
    if "leech" in tl and "life" in tl:
        sustains.add("life_leech")
    if "recouped as life" in tl or "recoup" in tl:
        sustains.add("recoup")
    if "energy shield recharge" in tl:
        sustains.add("es_recharge")
    if "mana regeneration" in tl or "recover " in tl and "mana" in tl:
        sustains.add("mana_sustain")
    if "life flasks used while on low life apply recovery instantly" in tl:
        sustains.add("low_life_recovery")
    if "mana costs converted to life costs" in tl:
        sustains.add("mana_cost_relief")

    return {
        "enables": sorted(enables),
        "requires": sorted(requires),
        "downsides": sorted(downsides),
        "mitigates": sorted(mitigates),
        "sustains": sorted(sustains),
    }


def _extract_passive_nodes(pob_dir: Path) -> list[dict[str, Any]]:
    tree_path = pob_dir / "TreeData" / "1_0" / "tree.lua"
    txt = tree_path.read_text(encoding="utf-8")
    top_keys = [(m.start(), m.group(1)) for m in re.finditer(r"^\t([a-zA-Z0-9_]+)=\{", txt, re.M)]
    secs = {
        top_keys[i][1]: txt[top_keys[i][0] : (top_keys[i + 1][0] if i + 1 < len(top_keys) else len(txt))]
        for i in range(len(top_keys))
    }
    nsec = secs.get("nodes", "")

    items: list[dict[str, Any]] = []
    for m in re.finditer(r"\n\t\t\[(\d+)\]=\{(.*?)\n\t\t\}", nsec, re.S):
        nid = int(m.group(1))
        body = m.group(2)
        nm = re.search(r'name="([^"]+)"', body)
        name = nm.group(1) if nm else ""
        if not name:
            continue
        stats = re.findall(r'\[\d+\]="([^"]+)"', body)
        asc = re.search(r'ascendancyName="([^"]+)"', body)
        if asc:
            subtype = f"Ascendancy:{asc.group(1)}"
        elif "isKeystone=true" in body:
            subtype = "Keystone"
        elif "isJewelSocket=true" in body:
            subtype = "Socket"
        elif "isNotable=true" in body:
            subtype = "Notable"
        else:
            subtype = "Normal"

        raw_text = " | ".join(s.replace("\\n", "; ") for s in stats)
        roles = _classify_roles(raw_text, name=name, kind="passive")
        items.append({
            "id": f"passive:{nid}",
            "num_id": nid,
            "kind": "passive",
            "subtype": subtype,
            "name": name,
            "text": raw_text,
            "meta": {"ascendancy": asc.group(1) if asc else None},
            **roles,
        })
    return items


def _extract_uniques(pob_dir: Path) -> list[dict[str, Any]]:
    udir = pob_dir / "Data" / "Uniques"
    items: list[dict[str, Any]] = []
    for f in sorted(udir.glob("*.lua")):
        txt = f.read_text(encoding="utf-8", errors="ignore")
        cat = f.stem
        for m in re.finditer(r'\[\[\s*(.*?)\s*\]\]', txt, re.S):
            raw = m.group(1).strip()
            lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
            if len(lines) < 2:
                continue
            name = lines[0]
            base = lines[1]
            body_text = " | ".join(lines[2:])
            roles = _classify_roles(body_text, name=name, kind="unique")
            items.append({
                "id": f"unique:{cat}:{name}",
                "num_id": None,
                "kind": "unique",
                "subtype": cat,
                "name": name,
                "text": f"[{base}] {body_text}",
                "meta": {"base": base, "category": cat},
                **roles,
            })
    return items


def _extract_gems(pob_dir: Path) -> list[dict[str, Any]]:
    gems_path = pob_dir / "Data" / "Gems.lua"
    txt = gems_path.read_text(encoding="utf-8", errors="ignore")
    # Also map skill descriptions from Data/Skills/*.lua
    desc_map: dict[str, str] = {}
    for sf in sorted((pob_dir / "Data" / "Skills").glob("*.lua")):
        stxt = sf.read_text(encoding="utf-8", errors="ignore")
        for sm in re.finditer(r'skills\["([^"]+)"\]\s*=\s*\{(.*?)\n\tname\s*=\s*"([^"]+)"(.*?)(?:\n\tdescription\s*=\s*"([^"]*)")?', stxt, re.S):
            sid, _, sname, _, sdesc = sm.groups()
            if sdesc:
                desc_map[sid] = sdesc
                desc_map[sname] = sdesc

    items: list[dict[str, Any]] = []
    for gm in re.finditer(r'\["([^"]+)"\]\s*=\s*\{(.*?)\n\t\}', txt, re.S):
        gpath, gbody = gm.groups()
        nm = re.search(r'name\s*=\s*"([^"]+)"', gbody)
        if not nm:
            continue
        name = nm.group(1)
        gtype_m = re.search(r'gemType\s*=\s*"([^"]+)"', gbody)
        gtype = gtype_m.group(1) if gtype_m else "Gem"
        gsid_m = re.search(r'grantedEffectId\s*=\s*"([^"]+)"', gbody)
        gsid = gsid_m.group(1) if gsid_m else ""
        tags_m = re.search(r'tags\s*=\s*\{(.*?)\}', gbody, re.S)
        tags = re.findall(r'(\w+)\s*=\s*true', tags_m.group(1)) if tags_m else []
        desc = desc_map.get(gsid) or desc_map.get(name) or ""
        raw_text = f"[{gtype} | {', '.join(tags)}] {desc}".strip()
        roles = _classify_roles(raw_text, name=name, kind="gem")
        items.append({
            "id": f"gem:{name}",
            "num_id": None,
            "kind": "gem",
            "subtype": gtype,
            "name": name,
            "text": raw_text,
            "meta": {"grantedEffectId": gsid, "tags": tags},
            **roles,
        })
    return items


def _extract_runes(pob_dir: Path) -> list[dict[str, Any]]:
    rpath = pob_dir / "Data" / "ModRunes.lua"
    if not rpath.exists():
        return []
    txt = rpath.read_text(encoding="utf-8", errors="ignore")
    items: list[dict[str, Any]] = []
    for rm in re.finditer(r'\["([^"]+)"\]\s*=\s*\{(.*?)\n\t\}', txt, re.S):
        rname, rbody = rm.groups()
        lines = re.findall(r'\[\d+\]\s*=\s*"([^"]+)"', rbody)
        # Also capture slot-keyed rune blocks (e.g. weapon = { ... })
        slot_lines = re.findall(r'(\w+)\s*=\s*\{[^}]*"([^"]+)"', rbody)
        parts = list(lines) + [f"{sl}: {st}" for sl, st in slot_lines]
        raw_text = " | ".join(parts)
        if not raw_text:
            continue
        roles = _classify_roles(raw_text, name=rname, kind="rune")
        items.append({
            "id": f"rune:{rname}",
            "num_id": None,
            "kind": "rune",
            "subtype": "Rune",
            "name": rname,
            "text": raw_text,
            "meta": {},
            **roles,
        })
    return items


def _extract_bases(pob_dir: Path) -> list[dict[str, Any]]:
    bdir = pob_dir / "Data" / "Bases"
    items: list[dict[str, Any]] = []
    for f in sorted(bdir.glob("*.lua")):
        txt = f.read_text(encoding="utf-8", errors="ignore")
        for bm in re.finditer(r'itemBases\["([^"]+)"\]\s*=\s*\{(.*?)\n\}', txt, re.S):
            bname, bbody = bm.groups()
            tm = re.search(r'type\s*=\s*"([^"]+)"', bbody)
            im = re.search(r'implicit\s*=\s*"([^"]+)"', bbody)
            btype = tm.group(1) if tm else f.stem
            imp = im.group(1).replace("\\n", "; ") if im else ""
            raw_text = f"[{btype}] {imp}".strip()
            roles = _classify_roles(raw_text, name=bname, kind="base")
            items.append({
                "id": f"base:{bname}",
                "num_id": None,
                "kind": "base",
                "subtype": btype,
                "name": bname,
                "text": raw_text,
                "meta": {"file": f.stem},
                **roles,
            })
    return items


def _extract_currencies_and_mechanics() -> list[dict[str, Any]]:
    cm_path = KNOWLEDGE_DIR / "currencies_mechanics.json"
    if not cm_path.exists():
        return []
    data = json.loads(cm_path.read_text(encoding="utf-8"))
    meta_info = data.get("meta", {})
    items: list[dict[str, Any]] = []
    for kind, key in (("currency", "currencies"), ("mechanic", "mechanics")):
        for entry in data.get(key, []):
            items.append({
                "id": entry["id"],
                "num_id": None,
                "kind": kind,
                "subtype": entry.get("subtype", ""),
                "name": entry["name"],
                "text": entry["text"],
                "enables": entry.get("enables", []),
                "requires": entry.get("requires", []),
                "downsides": entry.get("downsides", []),
                "mitigates": entry.get("mitigates", []),
                "sustains": entry.get("sustains", []),
                "meta": meta_info,
            })
    return items


def build_db(pob_dir: Path = POB2_APPDATA, db_path: Path = DB_PATH) -> dict[str, int]:
    if not pob_dir.exists():
        raise FileNotFoundError(f"PoB2 directory not found: {pob_dir}")

    all_entries = (
        _extract_passive_nodes(pob_dir)
        + _extract_uniques(pob_dir)
        + _extract_gems(pob_dir)
        + _extract_runes(pob_dir)
        + _extract_bases(pob_dir)
        + _extract_currencies_and_mechanics()
    )

    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE entities (
            id TEXT PRIMARY KEY,
            num_id INTEGER,
            kind TEXT NOT NULL,
            subtype TEXT,
            name TEXT NOT NULL,
            text TEXT NOT NULL,
            enables TEXT,
            requires TEXT,
            downsides TEXT,
            mitigates TEXT,
            sustains TEXT,
            meta TEXT
        );
        CREATE INDEX idx_entities_kind ON entities(kind);
        CREATE INDEX idx_entities_name ON entities(name);

        CREATE VIRTUAL TABLE entities_fts USING fts5(
            id UNINDEXED,
            kind,
            subtype,
            name,
            text,
            enables,
            requires,
            downsides,
            mitigates,
            sustains,
            content='entities',
            content_rowid='rowid'
        );
        """
    )

    rows = []
    for e in all_entries:
        rows.append((
            e["id"],
            e["num_id"],
            e["kind"],
            e["subtype"],
            e["name"],
            e["text"],
            " ".join(e["enables"]),
            " ".join(e["requires"]),
            " ".join(e["downsides"]),
            " ".join(e["mitigates"]),
            " ".join(e["sustains"]),
            json.dumps(e["meta"], ensure_ascii=False),
        ))

    cur.executemany(
        "INSERT OR REPLACE INTO entities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        rows,
    )
    cur.execute("INSERT INTO entities_fts(entities_fts) VALUES('rebuild')")
    conn.commit()

    counts = dict(cur.execute("SELECT kind, COUNT(*) FROM entities GROUP BY kind").fetchall())
    conn.close()
    return counts


if __name__ == "__main__":
    counts = build_db()
    print(f"Built {DB_PATH}: {counts} (total={sum(counts.values())})")
