"""PoE 2 1.0 Tablet Crafting & Market Profit Scanner.

Uses the local verified catalog `knowledge/tablets_mods.json` (all 8 mechanics:
Abyss, Breach, Delirium, Expedition, Irradiated, Overseer, Ritual, Temple),
live `poe.ninja` currency prices (`economy_trade.py`), and rate-limited
official Trade2 searches to evaluate which tablet mods and pairs are worth
crafting and selling.

CLI usage:
    python tablet_market.py --list
    python tablet_market.py --mechanic Breach
    python tablet_market.py --mechanic Ritual --ev
    python tablet_market.py --mechanic Breach --scan --min-ex 50
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
CATALOG_PATH = HERE.parent / "knowledge" / "tablets_mods.json"
GGG_BASE = "https://www.pathofexile.com"
USER_AGENT = "PathOfAI-PoB2Architect/0.1 (contact: local-desktop-tool)"

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

try:
    import economy_trade  # type: ignore
except Exception:
    economy_trade = None


def load_catalog() -> dict[str, Any]:
    if not CATALOG_PATH.exists():
        raise FileNotFoundError(f"Tablet catalog missing: {CATALOG_PATH}")
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def resolve_mechanic(catalog: dict[str, Any], name: str) -> tuple[str, dict[str, Any]]:
    needle = name.strip().lower().replace("tablet", "").replace("_", " ").strip()
    for slug, info in catalog["tablets"].items():
        bname = info["name"].lower().replace("tablet", "").strip()
        if needle == bname or needle in slug.lower() or needle in bname:
            return slug, info
    avail = ", ".join(v["name"] for v in catalog["tablets"].values())
    raise ValueError(f"Unknown tablet mechanic {name!r}. Available: {avail}")


def print_list(catalog: dict[str, Any]) -> None:
    print(f"PoE 2 Tablets Catalog v{catalog['schema_version']} "
          f"({catalog['mechanics_count']} mechanics, {catalog['total_mod_rows']} mod rows, "
          f"{catalog['trade2_matched_rows']} Trade2 hashes matched)")
    print("-" * 78)
    for info in catalog["tablets"].values():
        p_h = sum(1 for x in info["prefixes"] if x.get("trade2_id"))
        s_h = sum(1 for x in info["suffixes"] if x.get("trade2_id"))
        print(f"  {info['name']:20s} | Prefixes: {len(info['prefixes']):2d} ({p_h:2d} hashed) "
              f"| Suffixes: {len(info['suffixes']):2d} ({s_h:2d} hashed) "
              f"| Corruptions: {len(info['other'])}")


def print_mechanic(info: dict[str, Any]) -> None:
    print(f"=== {info['name']} (max {info['max_prefixes']}P / {info['max_suffixes']}S, ilvl {info['drop_level']}+) ===")
    print("\n-- PREFIXES (shared map-juice pool) --")
    for m in info["prefixes"]:
        tag = f"[{m['trade2_id']}]" if m.get("trade2_id") else "[no-hash]"
        print(f"  w={str(m['weight'] or '?'):>4s} | {m['stat_text']}  {tag}")
    print("\n-- SUFFIXES (mechanic-specific pool) --")
    for m in info["suffixes"]:
        tag = f"[{m['trade2_id']}]" if m.get("trade2_id") else "[no-hash]"
        print(f"  w={str(m['weight'] or '?'):>4s} | {m['stat_text']}  {tag}")
    if info["other"]:
        print("\n-- CORRUPTION UPGRADES (Vaal Orb) --")
        for m in info["other"]:
            print(f"  {m['stat_text']}")


def calc_single_hit_ev(mods: list[dict[str, Any]], target_text: str) -> dict[str, Any] | None:
    """Compute exact weighted hit probability for a mod inside a prefix or suffix pool."""
    total_w = sum(int(m["weight"]) for m in mods if isinstance(m.get("weight"), (int, float)) and m["weight"] > 0)
    if total_w <= 0:
        return None
    needle = target_text.lower()
    matched_w = 0
    matched_mods: list[str] = []
    for m in mods:
        if needle in m["stat_text"].lower() and isinstance(m.get("weight"), (int, float)) and m["weight"] > 0:
            matched_w += int(m["weight"])
            matched_mods.append(m["stat_text"])
    if matched_w <= 0:
        return None
    p = matched_w / total_w
    return {
        "matched_weight": matched_w,
        "total_weight": total_w,
        "probability": round(p, 5),
        "expected_rolls": round(1.0 / p, 2),
        "matched_mods": matched_mods,
    }


def fetch_currency_prices(league: str) -> dict[str, float]:
    """Fetch live Exalted-denominated prices for crafting orbs via economy_trade."""
    if economy_trade is None:
        return {}
    out: dict[str, float] = {}
    try:
        ov = economy_trade.poe2_economy_overview(league=league, category="Currency", limit=40)
        for item in (ov.get("items") or ov.get("top_items") or []):
            name = str(item.get("name") or "")
            val = item.get("chaos_value") or item.get("exalted_value") or item.get("divine_value")
            if name and val is not None:
                out[name] = float(val)
    except Exception:
        pass
    return out


def _trade2_post(url: str, payload: dict[str, Any]) -> tuple[int, dict[str, str], Any]:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Accept": "application/json", "Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        try:
            data = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            data = {"raw": raw[:300]}
        return exc.code, {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}, data


def _trade2_get(url: str) -> tuple[int, dict[str, str], Any]:
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        try:
            data = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            data = {"raw": raw[:300]}
        return exc.code, {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}, data


def _clean_mod_str(m: Any) -> str:
    if isinstance(m, str):
        return m
    if isinstance(m, dict):
        d = str(m.get("description") or "")
        import re
        d = re.sub(r"\[[^|\]]+\|([^\]]+)\]", r"\1", d)
        d = re.sub(r"\[([^\]]+)\]", r"\1", d)
        return d
    return str(m)


def scan_tablet_market(
    info: dict[str, Any],
    league: str,
    status_opt: str = "securable",
    price_option: str = "divine",
    min_price: int = 1,
    max_price: int | None = None,
    limit: int = 6,
    delay_s: float = 2.2,
) -> dict[str, Any]:
    """Query live Trade2 for the highest-priced rare/magic tablets of a mechanic
    to discover which exact mods and mod pairs are commanding a premium."""
    encoded_league = urllib.parse.quote(league)
    price_filter: dict[str, Any] = {"min": min_price, "option": price_option}
    if max_price is not None:
        price_filter["max"] = max_price
    payload = {
        "query": {
            "status": {"option": status_opt},
            "type": info["name"],
            "filters": {
                "trade_filters": {
                    "filters": {
                        "price": price_filter
                    }
                }
            },
        },
        "sort": {"price": "desc"},
    }
    st, hdrs, res = _trade2_post(f"{GGG_BASE}/api/trade2/search/poe2/{encoded_league}", payload)
    if st != 200:
        return {
            "error": f"Trade2 search failed (HTTP {st})",
            "retry_after": hdrs.get("retry-after"),
            "rate_state": hdrs.get("x-rate-limit-ip-state"),
            "detail": res,
        }
    total = int(res.get("total", 0))
    ids = (res.get("result") or [])[:limit]
    qid = res.get("id", "")
    items_out: list[dict[str, Any]] = []
    if ids:
        time.sleep(max(delay_s, 1.5))
        fst, _, fdata = _trade2_get(f"{GGG_BASE}/api/trade2/fetch/{','.join(ids)}?query={qid}")
        if fst == 200:
            for x in fdata.get("result") or []:
                it = x.get("item") or {}
                pr = (x.get("listing") or {}).get("price") or {}
                raw_mods = list(it.get("explicitMods") or [])
                raw_imp = list(it.get("implicitMods") or [])
                items_out.append({
                    "price": f"{pr.get('amount')} {pr.get('currency')}",
                    "corrupted": bool(it.get("corrupted")),
                    "mods": [_clean_mod_str(m) for m in raw_mods],
                    "implicits": [_clean_mod_str(m) for m in raw_imp],
                })
    return {
        "tablet": info["name"],
        "league": league,
        "status": status_opt,
        "total_listings": total,
        "search_url": f"{GGG_BASE}/trade2/search/poe2/{encoded_league}/{qid}",
        "top_listings": items_out,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="PoE 2 1.0 Tablet Crafting & Market Scanner")
    ap.add_argument("--list", action="store_true", help="List all 8 tablet mechanics and mod counts")
    ap.add_argument("--mechanic", type=str, help="Tablet mechanic name (e.g., Breach, Ritual, Abyss)")
    ap.add_argument("--ev", type=str, help="Substring of a mod to compute exact weighted roll EV")
    ap.add_argument("--scan", action="store_true", help="Scan live Trade2 top-priced listings")
    ap.add_argument("--league", type=str, default="Conquerors of Wraeclast")
    ap.add_argument("--min-price", type=int, default=1)
    ap.add_argument("--currency", type=str, default="divine", choices=["exalted", "chaos", "divine"])
    ap.add_argument("--limit", type=int, default=6)
    args = ap.parse_args()

    catalog = load_catalog()
    if args.list or not args.mechanic:
        print_list(catalog)
        return

    _, info = resolve_mechanic(catalog, args.mechanic)
    if args.ev:
        p_ev = calc_single_hit_ev(info["prefixes"], args.ev)
        s_ev = calc_single_hit_ev(info["suffixes"], args.ev)
        print(json.dumps({"tablet": info["name"], "query": args.ev, "prefix_ev": p_ev, "suffix_ev": s_ev}, indent=2, ensure_ascii=False))
        return

    if args.scan:
        result = scan_tablet_market(
            info, league=args.league, price_option=args.currency, min_price=args.min_price, limit=args.limit
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return

    print_mechanic(info)


if __name__ == "__main__":
    main()
