"""Regression tests for PoE2 knowledge DB, synergy packs, pasted-item crafting advisor, and compact mode."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "knowledge"))

import knowledge_query as kq


def main() -> None:
    # 1. Currency lookup
    ex = kq.lookup("Exalted Orb", kind="currency", limit=3)
    assert ex["count"] >= 1, "Exalted Orb missing"
    assert "Omen" in ex["results"][0]["text"], "Exalted Orb should mention Omens"
    print("[OK] poe2_lookup('Exalted Orb'):", ex["results"][0]["name"])

    # 2. Mechanic note lookup
    fm = kq.lookup("Freezing Mark Paradox", kind="mechanic", limit=1)
    assert fm["count"] == 1, "Freezing Mark Paradox missing"
    print("[OK] poe2_lookup('Freezing Mark Paradox'): found")

    # 3. Synergy pack for Pain Attunement (Low Life prototype)
    pack = kq.synergy_pack("Pain Attunement", limit_per_role=10)
    assert "target" in pack, f"synergy_pack failed: {pack}"
    assert "low_life" in pack["enablers"], "Missing low_life enablers"
    enabler_names = {x["name"] for x in pack["enablers"]["low_life"]}
    assert "Coward's Legacy" in enabler_names, f"Coward's Legacy missing from {enabler_names}"
    assert "Cat O' Nine Tails" in enabler_names, f"Cat O' Nine Tails missing from {enabler_names}"

    assert "enemy_crit_damage_taken" in pack["mitigators"], "Missing enemy_crit_damage_taken mitigators"
    mit_names = {x["name"] for x in pack["mitigators"]["enemy_crit_damage_taken"]}
    assert "Desensitisation" in mit_names, f"Desensitisation missing from {mit_names}"
    print(f"[OK] poe2_synergy_pack('Pain Attunement'): {len(enabler_names)} enablers, {len(mit_names)} crit mitigators")

    # 4. Pasted item crafting advisor
    sample_item = """Item Class: Talismans
Rarity: RARE
Corruption Hide
Spiny Talisman
--------
Item Level: 81
--------
Adds 2 to 60 Lightning Damage (rune)
--------
161% increased Physical Damage
Adds 139 to 214 Fire Damage
17% increased Attack Speed
+3 to Level of all Attack Skills
"""
    parsed = kq.parse_pasted_item(sample_item)
    assert parsed["rarity"] == "RARE"
    assert parsed["ilvl"] == 81
    assert parsed["explicit_count"] == 4
    assert parsed["estimated_open_slots"] == 2
    assert any("Exalted Orb" in opt for opt in parsed["crafting_options"])
    print(f"[OK] parse_pasted_item: {parsed['name']} (ilvl {parsed['ilvl']}, open_slots={parsed['estimated_open_slots']})")

    print("\nALL_KNOWLEDGE_TESTS_PASSED")


if __name__ == "__main__":
    main()
