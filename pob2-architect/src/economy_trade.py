"""PoE 2 Economy (poe.ninja) and Official Trade2 API client."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


NINJA_BASE = "https://poe.ninja"
GGG_BASE = "https://www.pathofexile.com"
USER_AGENT = "PathOfAI-PoB2Architect/0.1 (contact: local-desktop-tool)"

NINJA_CATEGORIES = (
    "Currency",
    "Fragments",
    "Abyss",
    "UncutGems",
    "LineageSupportGems",
    "Essences",
    "SoulCores",
    "Idols",
    "Runes",
    "Ritual",
    "Expedition",
    "Delirium",
    "Breach",
    "Verisium",
)

_CACHE: dict[str, tuple[float, Any]] = {}


def _cache_get(key: str, ttl_s: float) -> Any | None:
    hit = _CACHE.get(key)
    if hit and (time.time() - hit[0]) < ttl_s:
        return hit[1]
    return None


def _cache_set(key: str, value: Any) -> Any:
    _CACHE[key] = (time.time(), value)
    return value


def _http_json(
    url: str,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict[str, str], Any]:
    req_headers = {
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    if body is not None:
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, resp_headers, json.loads(raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        resp_headers = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}
        try:
            parsed = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            parsed = {"raw_text": raw[:500]}
        return exc.code, resp_headers, parsed


def get_leagues(force: bool = False) -> dict[str, Any]:
    """Return active PoE 2 leagues from poe.ninja index-state (and GGG fallback)."""
    if not force:
        cached = _cache_get("leagues", 600.0)
        if cached is not None:
            return cached

    ninja_leagues: list[dict[str, Any]] = []
    suggested = ""
    ninja_err = None
    try:
        status, _, data = _http_json(f"{NINJA_BASE}/poe2/api/data/index-state")
        if status == 200 and isinstance(data, dict):
            ninja_leagues = data.get("economyLeagues") or []
            for lg in ninja_leagues:
                name = str(lg.get("name") or "")
                if lg.get("indexed") and not lg.get("hardcore") and name and name != "Standard":
                    suggested = name
                    break
            if not suggested and ninja_leagues:
                suggested = str(ninja_leagues[0].get("name") or "")
    except Exception as exc:
        ninja_err = str(exc)

    ggg_leagues: list[dict[str, Any]] = []
    ggg_err = None
    try:
        status, _, data = _http_json(f"{GGG_BASE}/api/trade2/data/leagues")
        if status == 200 and isinstance(data, dict):
            ggg_leagues = [{"id": l.get("id"), "text": l.get("text")} for l in (data.get("result") or [])]
        else:
            ggg_err = f"HTTP {status}"
    except Exception as exc:
        ggg_err = str(exc)

    if not suggested and ggg_leagues:
        for lg in ggg_leagues:
            lid = str(lg.get("id") or "")
            if lid and not any(lid.startswith(p) for p in ("HC ", "Hardcore", "Standard", "SSF")):
                suggested = lid
                break
        if not suggested:
            suggested = str(ggg_leagues[0].get("id") or "Standard")

    result = {
        "suggested_league": suggested or "Standard",
        "ninja_leagues": ninja_leagues,
        "ggg_leagues": ggg_leagues,
        "errors": {k: v for k, v in (("ninja", ninja_err), ("ggg", ggg_err)) if v},
    }
    return _cache_set("leagues", result)


def get_economy_overview(
    league: str | None = None,
    category: str = "Currency",
    search: str | None = None,
    limit: int = 15,
    force: bool = False,
) -> dict[str, Any]:
    """Fetch live PoE 2 exchange rates and item values (in Divine) from poe.ninja."""
    if category not in NINJA_CATEGORIES:
        return {
            "ok": False,
            "error": f"Unknown category '{category}'. Valid: {', '.join(NINJA_CATEGORIES)}",
        }
    if not league:
        league = get_leagues().get("suggested_league") or "Standard"

    cache_key = f"ninja:{league}:{category}"
    overview = None if force else _cache_get(cache_key, 900.0)
    if overview is None:
        url = (
            f"{NINJA_BASE}/poe2/api/economy/exchange/current/overview"
            f"?league={urllib.parse.quote(league)}&type={urllib.parse.quote(category)}"
        )
        status, _, data = _http_json(url)
        if status != 200 or not isinstance(data, dict):
            return {
                "ok": False,
                "league": league,
                "category": category,
                "status": status,
                "error": data,
            }
        items_by_id = {it.get("id"): it for it in (data.get("items") or []) if it.get("id")}
        primary = (data.get("core") or {}).get("primary") or "divine"
        rates = (data.get("core") or {}).get("rates") or {}
        lines: list[dict[str, Any]] = []
        for row in data.get("lines") or []:
            lid = row.get("id")
            meta = items_by_id.get(lid) or {}
            val_div = row.get("primaryValue")
            ex_rate = rates.get("exalted")
            chaos_rate = rates.get("chaos")
            lines.append(
                {
                    "id": lid,
                    "name": meta.get("name") or lid,
                    "divine_value": round(float(val_div), 4) if val_div is not None else None,
                    "exalted_value": round(float(val_div * ex_rate), 1) if (val_div is not None and ex_rate) else None,
                    "chaos_value": round(float(val_div * chaos_rate), 1) if (val_div is not None and chaos_rate) else None,
                    "change_7d_pct": round(float((row.get("sparkline") or {}).get("totalChange")), 1) if (row.get("sparkline") or {}).get("totalChange") is not None else None,
                    "volume_divine": round(float(row.get("volumePrimaryValue")), 1) if row.get("volumePrimaryValue") is not None else None,
                }
            )
        if primary in items_by_id and not any(x["id"] == primary for x in lines):
            pit = items_by_id[primary]
            lines.insert(
                0,
                {
                    "id": primary,
                    "name": pit.get("name") or primary,
                    "divine_value": 1.0,
                    "exalted_value": rates.get("exalted"),
                    "chaos_value": rates.get("chaos"),
                    "change_7d_pct": 0.0,
                    "volume_divine": None,
                },
            )
        lines.sort(key=lambda x: (x.get("volume_divine") or 0.0), reverse=True)
        overview = _cache_set(
            cache_key,
            {
                "ok": True,
                "league": league,
                "category": category,
                "primary_currency": primary,
                "rates_per_divine": rates,
                "total_items": len(lines),
                "lines": lines,
                "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            },
        )

    filtered = overview["lines"]
    if search:
        q = search.strip().lower()
        filtered = [x for x in filtered if q in str(x.get("name", "")).lower() or q in str(x.get("id", "")).lower()]

    return {
        "ok": True,
        "league": overview["league"],
        "category": overview["category"],
        "primary_currency": overview["primary_currency"],
        "rates_per_divine": overview["rates_per_divine"],
        "total_matching": len(filtered),
        "items": filtered[: max(1, min(limit, 200))],
        "fetched_at": overview["fetched_at"],
    }


def _normalize_anonymous_query(trader_result: dict[str, Any], max_filters: int = 12) -> dict[str, Any]:
    """Mirror guia-do-exilado's anonymous count fallback for complex weighted queries."""
    if trader_result.get("is_weapon"):
        return trader_result
    anon_body = trader_result.get("anonymous_post_body")
    if not isinstance(anon_body, dict):
        return trader_result
    query = anon_body.get("query")
    if not isinstance(query, dict):
        return trader_result

    existing_stats = query.get("stats") or []
    and_filters = []
    not_filters = []
    for grp in existing_stats:
        if isinstance(grp, dict):
            if grp.get("type") == "and" and grp.get("filters"):
                and_filters = grp["filters"]
            elif grp.get("type") == "not" and grp.get("filters"):
                not_filters = grp["filters"]

    ranked = []
    for entry in trader_result.get("mod_weights") or []:
        if not isinstance(entry, dict):
            continue
        mid = str(entry.get("id") or "").strip()
        weight = abs(float(entry.get("weight") or 0.0))
        mean_diff = float(entry.get("mean_stat_diff") or 0.0)
        if mid and weight > 1e-4 and mean_diff > 0.01:
            ranked.append((abs(mean_diff), weight, mid))
    ranked.sort(reverse=True)

    limit = max(1, min(max_filters, max_filters - len(and_filters) - len(not_filters)))
    selected = []
    seen = set()
    for _, _, mid in ranked:
        if len(selected) >= limit:
            break
        if mid not in seen:
            seen.add(mid)
            selected.append(mid)
    if not selected:
        return trader_result

    count_filters = [{"id": mid} for mid in selected]
    is_jewel = str(trader_result.get("category_query") or "").startswith("jewel")
    min_match = max(1, min(2 if is_jewel else 3, len(count_filters)))
    new_stats = [{"type": "count", "value": {"min": min_match}, "filters": count_filters}]
    if and_filters:
        new_stats.append({"type": "and", "filters": and_filters})
    if not_filters:
        new_stats.append({"type": "not", "filters": not_filters})

    query["stats"] = new_stats
    top_id = next((f["id"] for f in count_filters if str(f["id"]).startswith("explicit.")), count_filters[0]["id"])
    anon_body["sort"] = {f"stat.{top_id}": "desc"} if top_id else {"price": "asc"}
    return trader_result


def search_trade2(
    league: str,
    post_body: dict[str, Any],
    max_fetch: int = 10,
    poesessid: str | None = None,
) -> dict[str, Any]:
    """Execute a PoE 2 official Trade search + fetch up to max_fetch listings."""
    sess = poesessid or os.environ.get("POE2_POESESSID") or ""
    headers = {"Cookie": f"POESESSID={sess}"} if sess else {}

    search_url = f"{GGG_BASE}/api/trade2/search/poe2/{urllib.parse.quote(league)}"
    status, resp_headers, data = _http_json(search_url, method="POST", body=post_body, headers=headers)
    if status != 200 or not isinstance(data, dict) or "id" not in data:
        return {
            "ok": False,
            "status": status,
            "authenticated": bool(sess),
            "cloudflare_or_auth_required": status in (401, 403),
            "rate_limit": resp_headers.get("x-rate-limit-ip-state") or resp_headers.get("x-rate-limit-account-state"),
            "error": data,
            "post_body": post_body,
        }

    query_id = data["id"]
    result_ids = (data.get("result") or [])[: max(1, min(max_fetch, 10))]
    listings: list[dict[str, Any]] = []
    if result_ids:
        fetch_url = f"{GGG_BASE}/api/trade2/fetch/{','.join(result_ids)}?query={urllib.parse.quote(query_id)}&realm=poe2"
        f_status, _, f_data = _http_json(fetch_url, method="GET", headers=headers)
        if f_status == 200 and isinstance(f_data, dict):
            listings = [r for r in (f_data.get("result") or []) if r]

    return {
        "ok": True,
        "league": league,
        "query_id": query_id,
        "trade_url": f"{GGG_BASE}/trade2/search/poe2/{urllib.parse.quote(league)}/{query_id}",
        "total": data.get("total", 0),
        "fetched": len(listings),
        "listings": listings,
    }
