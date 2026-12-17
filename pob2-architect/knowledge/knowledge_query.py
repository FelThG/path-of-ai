"""Query helpers for PoE2 knowledge DB (poe2.db), synergy packs, and pasted item crafting advice."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent / "poe2.db"


def _connect() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Knowledge DB missing: {DB_PATH}. Run build_knowledge_db.py first.")
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _row_to_dict(r: sqlite3.Row) -> dict[str, Any]:
    out = {
        "id": r["id"],
        "kind": r["kind"],
        "subtype": r["subtype"],
        "name": r["name"],
        "text": r["text"],
    }
    for col in ("enables", "requires", "downsides", "mitigates", "sustains"):
        val = (r[col] or "").strip()
        if val:
            out[col] = val.split()
    return out


def lookup(
    query: str = "",
    kind: str | None = None,
    role: str | None = None,
    role_value: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Search poe2.db by name/text (FTS5 + exact fallback) or by synergy role."""
    conn = _connect()
    cur = conn.cursor()
    params: list[Any] = []
    where: list[str] = []

    if kind:
        where.append("e.kind = ?")
        params.append(kind)
    if role and role in ("enables", "requires", "downsides", "mitigates", "sustains") and role_value:
        where.append(f"e.{role} LIKE ?")
        params.append(f"%{role_value}%")

    q = (query or "").strip()
    if q:
        # Try exact/prefix name match first, then FTS5
        exact_sql = "SELECT e.* FROM entities e WHERE (lower(e.name) = lower(?) OR lower(e.name) LIKE lower(?))"
        ep: list[Any] = [q, f"%{q}%"]
        if where:
            exact_sql += " AND " + " AND ".join(where)
            ep.extend(params)
        exact_sql += " ORDER BY (lower(e.name) = lower(?)) DESC, length(e.name) ASC LIMIT ?"
        ep.extend([q, limit])
        rows = cur.execute(exact_sql, ep).fetchall()

        if len(rows) < limit:
            tokens = [re.sub(r"[^a-zA-Z0-9_]", "", t) for t in q.split()]
            tokens = [t for t in tokens if t]
            if tokens:
                fts_q = " AND ".join(f'"{t}"*' for t in tokens)
                fts_sql = (
                    "SELECT e.* FROM entities_fts f JOIN entities e ON e.id = f.id "
                    "WHERE entities_fts MATCH ?"
                )
                fp: list[Any] = [fts_q]
                if where:
                    fts_sql += " AND " + " AND ".join(where)
                    fp.extend(params)
                fts_sql += " LIMIT ?"
                fp.append(limit * 2)
                fts_rows = cur.execute(fts_sql, fp).fetchall()
                seen = {r["id"] for r in rows}
                for fr in fts_rows:
                    if fr["id"] not in seen:
                        rows.append(fr)
                        seen.add(fr["id"])
                    if len(rows) >= limit:
                        break
    else:
        sql = "SELECT e.* FROM entities e"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " LIMIT ?"
        params.append(limit)
        rows = cur.execute(sql, params).fetchall()

    conn.close()
    return {
        "query": query,
        "count": min(len(rows), limit),
        "results": [_row_to_dict(r) for r in rows[:limit]],
    }


def synergy_pack(target_name: str, limit_per_role: int = 6) -> dict[str, Any]:
    """Given a Keystone/Unique/Mechanic name, return its full synergy package:
    enablers, sustainers, and mitigators for its requirements and downsides."""
    target_res = lookup(target_name, limit=1)
    if not target_res["results"]:
        return {"error": f"Entity not found: {target_name}"}
    target = target_res["results"][0]

    pack: dict[str, Any] = {
        "target": target,
        "enablers": {},
        "sustainers": {},
        "mitigators": {},
    }

    for req in target.get("requires", []):
        pack["enablers"][req] = lookup(role="enables", role_value=req, limit=limit_per_role)["results"]
        if req == "low_life":
            pack["sustainers"]["low_life"] = (
                lookup(role="sustains", role_value="low_life_recovery", limit=limit_per_role)["results"]
                + lookup(query="on Low Life", kind="unique", limit=limit_per_role)["results"]
            )

    for ds in target.get("downsides", []):
        mits = lookup(role="mitigates", role_value=ds, limit=limit_per_role)["results"]
        if mits:
            pack["mitigators"][ds] = mits

    return pack


def parse_pasted_item(item_text: str) -> dict[str, Any]:
    """Parse a PoE 2 Ctrl+C item block into structured fields for crafting & upgrade analysis."""
    lines = [ln.strip() for ln in item_text.splitlines() if ln.strip()]
    sections: list[list[str]] = []
    cur: list[str] = []
    for ln in lines:
        if ln.startswith("--------"):
            if cur:
                sections.append(cur)
                cur = []
        else:
            cur.append(ln)
    if cur:
        sections.append(cur)

    rarity = "UNKNOWN"
    item_class = ""
    name = ""
    base = ""
    ilvl = None
    quality = 0
    sockets = 0
    corrupted = False
    implicits: list[str] = []
    explicits: list[str] = []

    if sections:
        hdr = sections[0]
        for ln in hdr:
            if ln.startswith("Item Class:"):
                item_class = ln.split(":", 1)[1].strip()
            elif ln.startswith("Rarity:"):
                rarity = ln.split(":", 1)[1].strip().upper()
        non_meta = [ln for ln in hdr if not ln.startswith(("Item Class:", "Rarity:"))]
        if len(non_meta) >= 2:
            name, base = non_meta[0], non_meta[1]
        elif len(non_meta) == 1:
            name = base = non_meta[0]

    for sec in sections[1:]:
        joined = " ".join(sec)
        if joined == "Corrupted":
            corrupted = True
            continue
        if any(ln.startswith("Item Level:") for ln in sec):
            for ln in sec:
                if ln.startswith("Item Level:"):
                    m = re.search(r"(\d+)", ln)
                    if m:
                        ilvl = int(m.group(1))
            continue
        if any(ln.startswith(("Requirements:", "Armour:", "Evasion", "Energy Shield:", "Physical Damage:", "Critical", "Attacks per Second:", "Weapon Range:")) for ln in sec):
            for ln in sec:
                if ln.startswith("Quality:"):
                    m = re.search(r"(\d+)", ln)
                    if m:
                        quality = int(m.group(1))
                elif ln.startswith("Sockets:"):
                    sockets = ln.count("S")
            continue
        # Implicit vs Explicit
        if any("(implicit)" in ln or "(rune)" in ln for ln in sec):
            implicits.extend(sec)
        else:
            explicits.extend(sec)

    affix_count = len(explicits)
    open_slots_est = max(0, (6 if rarity == "RARE" else 2) - affix_count) if rarity in ("RARE", "MAGIC") else 0

    crafting_options = []
    if corrupted:
        crafting_options.append("Corrupted: cannot be modified by normal crafting currencies.")
    elif rarity == "NORMAL":
        crafting_options.append("Normal base: use Orb of Transmutation -> Augmentation -> Essence/Regal, or Orb of Alchemy for 4 random mods.")
    elif rarity == "MAGIC":
        crafting_options.append("Magic item: use Essence (Greater/Perfect) to deterministically upgrade to Rare with a guaranteed mod, or Regal Orb.")
    elif rarity == "RARE":
        if open_slots_est > 0:
            crafting_options.append(f"Has ~{open_slots_est} open affix slot(s): Exalted Orb slam (+ Omen of Sinistral/Dextral/Homogenising Exaltation to target prefix/suffix/tag).")
        crafting_options.append("Swap weak mod: Chaos Orb (+ Omen of Whittling to target lowest-level mod, or Sinistral/Dextral Erasure).")
        crafting_options.append("Remove unwanted mod: Orb of Annulment (+ Omen of Sinistral/Dextral Annulment).")

    return {
        "rarity": rarity,
        "item_class": item_class,
        "name": name,
        "base": base,
        "ilvl": ilvl,
        "quality": quality,
        "sockets": sockets,
        "corrupted": corrupted,
        "implicits": implicits,
        "explicits": explicits,
        "explicit_count": affix_count,
        "estimated_open_slots": open_slots_est,
        "crafting_options": crafting_options,
    }
