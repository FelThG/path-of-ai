"""Unified automatic icon resolver for PathOfAI (PoB2 1.0).

Resolution pipeline (zero manual maintenance for any future build/item):
1. Persistent local disk cache: pob2-architect/assets/icon_cache/
2. Official PoB2 1.0 spritesheets (_refs/PathOfBuilding-PoE2-dev/src/TreeData/1_0/):
   - All 30+ Ascendancy portraits cropped via Pillow from background-<class>.webp
   - All Keystone & Ascendancy Notable medallions cropped via Pillow from skills.webp
3. Local guia-do-exilado icon catalogs (_refs/guia-do-exilado-main/renderer/public/)
4. On-demand official 2D artwork auto-fetch with permanent disk cache:
   - GGG Trade2 static catalog (web.poecdn.com) + poe2db CDN (cdn.poe2db.tw/image/Art/2DItems/...)
"""

from __future__ import annotations

import base64
import io
import json
import re
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image

import os

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
REFS_DIR = WORKSPACE_ROOT / "_refs"
_INSTALLED_POB2_TREEDATA = (
    Path(os.environ.get("POB2_APP_DIR") or (Path(os.environ.get("APPDATA", "")) / "Path of Building Community (PoE2)"))
    / "TreeData"
    / "1_0"
)
_REF_POB2_TREEDATA = REFS_DIR / "PathOfBuilding-PoE2-dev" / "src" / "TreeData" / "1_0"
POB2_TREEDATA_DIR = _INSTALLED_POB2_TREEDATA if (_INSTALLED_POB2_TREEDATA / "tree.lua").exists() else _REF_POB2_TREEDATA
GUIA_PUBLIC_DIR = REFS_DIR / "guia-do-exilado-main" / "renderer" / "public"

CACHE_ROOT = Path(__file__).resolve().parents[1] / "assets" / "icon_cache"
CACHE_INDEX_PATH = CACHE_ROOT / "index.json"

_HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PathOfAI/1.0",
    "Accept": "text/html,application/json,image/webp,image/png,*/*",
}

_POE2DB_IMG_RE = re.compile(
    r"https://cdn\.poe2db\.tw/image/Art/2D(?:Items|Art)/[^\"'\\\s<>)]+\.(?:webp|png)",
    re.IGNORECASE,
)


def _ensure_cache_dirs() -> None:
    for sub in ("items", "gems", "ascendancies", "nodes"):
        (CACHE_ROOT / sub).mkdir(parents=True, exist_ok=True)


def _load_cache_index() -> dict[str, str]:
    if not CACHE_INDEX_PATH.exists():
        return {}
    try:
        data = json.loads(CACHE_INDEX_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_cache_index(idx: dict[str, str]) -> None:
    _ensure_cache_dirs()
    CACHE_INDEX_PATH.write_text(json.dumps(idx, indent=2, ensure_ascii=False), encoding="utf-8")


def _file_to_data_uri(path: Path) -> str:
    if not path.exists():
        return ""
    mime = "image/png" if path.suffix.lower() == ".png" else "image/webp"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


@lru_cache(maxsize=1)
def _load_guia_catalogs() -> dict[str, dict[str, str]]:
    cats: dict[str, dict[str, str]] = {
        "gems": {},
        "bases": {},
        "equipment": {},
        "ninja": {},
        "extra": {},
        "gems_by_slug": {},
    }
    files = {
        "gems": GUIA_PUBLIC_DIR / "data" / "gem-icons.json",
        "bases": GUIA_PUBLIC_DIR / "data" / "base-icons.json",
        "equipment": GUIA_PUBLIC_DIR / "data" / "equipment-icons.json",
        "ninja": GUIA_PUBLIC_DIR / "data" / "icons.json",
        "extra": GUIA_PUBLIC_DIR / "data" / "icons-extra.json",
    }
    for key, fpath in files.items():
        if not fpath.exists():
            continue
        try:
            raw = json.loads(fpath.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                names = raw.get("names") if isinstance(raw.get("names"), dict) else raw
                cats[key] = {
                    str(k).strip().lower(): str(v).strip()
                    for k, v in names.items()
                    if isinstance(v, str) and not str(k).startswith("_") and str(k) not in ("generated", "league")
                }
        except Exception:
            pass
    gems_dir = GUIA_PUBLIC_DIR / "icons" / "gems"
    if gems_dir.exists():
        for p in gems_dir.glob("*.webp"):
            cats["gems_by_slug"][p.stem.lower()] = f"icons/gems/{p.name}"
    return cats


@lru_cache(maxsize=1)
def _parse_pob2_tree_sprites() -> dict[str, Any]:
    """Parse PoB2 1.0 tree.lua for all Ascendancy background quadrants and skills.webp node icon coords."""
    tree_lua = POB2_TREEDATA_DIR / "tree.lua"
    result: dict[str, Any] = {"ascendancies": {}, "bg_sheets": {}, "skills": {}}
    if not tree_lua.exists():
        return result

    text = tree_lua.read_text(encoding="utf-8", errors="ignore")

    # 1. Ascendancy -> classX:ClassY mapping
    asc_pat = re.compile(
        r'image="(class[A-Za-z]+:Class\d+)".*?id="([^"]+)".*?name="([^"]+)"',
        re.DOTALL,
    )
    for m in asc_pat.finditer(text[:65000]):
        img_key, asc_id, asc_name = m.group(1), m.group(2), m.group(3)
        result["ascendancies"][asc_name.strip().lower()] = img_key
        result["ascendancies"][asc_id.strip().lower()] = img_key

    # 2. background-<class>.webp sprite quadrants
    sheet_pat = re.compile(r'\["(background-[a-z]+\.webp)"\]=\{(.*?)\n\t\t\}', re.DOTALL)
    quad_pat = re.compile(r'\["(class[A-Za-z]+:Class\d+)"\]=\{\s*h=(\d+),\s*w=(\d+),\s*x=(\d+),\s*y=(\d+)\s*\}')
    tail = text[text.find('["background-'):]
    for sm in sheet_pat.finditer(tail):
        sheet_file = sm.group(1)
        for qm in quad_pat.finditer(sm.group(2)):
            result["bg_sheets"][qm.group(1)] = {
                "file": sheet_file,
                "h": int(qm.group(2)),
                "w": int(qm.group(3)),
                "x": int(qm.group(4)),
                "y": int(qm.group(5)),
            }

    # 3. skills.webp node icon rects
    sk_idx = tail.find('["skills.webp"]={')
    if sk_idx != -1:
        sk_block = tail[sk_idx:]
        icon_pat = re.compile(r'\["(Art/2DArt/SkillIcons/[^"]+)"\]=\{\s*h=(\d+),\s*w=(\d+),\s*x=(\d+),\s*y=(\d+)\s*\}')
        for im in icon_pat.finditer(sk_block):
            result["skills"][im.group(1)] = {
                "h": int(im.group(2)),
                "w": int(im.group(3)),
                "x": int(im.group(4)),
                "y": int(im.group(5)),
            }
    return result


@lru_cache(maxsize=64)
def resolve_ascendancy_portrait(asc_name: str) -> str:
    """Resolve portrait for ANY PoE2 1.0 Ascendancy (local guia portrait or cropped PoB2 TreeData 1_0 art)."""
    key = str(asc_name or "").strip().lower()
    if not key:
        return ""
    slug = re.sub(r"[^a-z0-9]+", "-", key).strip("-")

    # 1. Check guia-do-exilado pre-cropped portrait first
    guia_p = GUIA_PUBLIC_DIR / "builds" / f"{slug}.webp"
    if guia_p.exists():
        return _file_to_data_uri(guia_p)

    # 2. Check our icon_cache
    _ensure_cache_dirs()
    cached_p = CACHE_ROOT / "ascendancies" / f"{slug}.webp"
    if cached_p.exists():
        return _file_to_data_uri(cached_p)

    # 3. Crop automatically from PoB2 TreeData/1_0/background-<class>.webp!
    sprites = _parse_pob2_tree_sprites()
    img_key = sprites["ascendancies"].get(key)
    quad = sprites["bg_sheets"].get(img_key or "")
    if quad:
        sheet_path = POB2_TREEDATA_DIR / quad["file"]
        if sheet_path.exists():
            try:
                with Image.open(sheet_path) as im:
                    x, y, w, h = quad["x"], quad["y"], quad["w"], quad["h"]
                    sub = im.crop((x, y, x + w, y + h))
                    # Center-focus crop on the medallion artwork (inner 58% of the 1500x1500 circle)
                    margin_x = int(w * 0.21)
                    margin_y = int(h * 0.18)
                    focused = sub.crop((margin_x, margin_y, w - margin_x, h - int(h * 0.24)))
                    thumb = focused.resize((160, 160), Image.Resampling.LANCZOS)
                    thumb.save(cached_p, format="WEBP", quality=88)
                    return _file_to_data_uri(cached_p)
            except Exception:
                pass
    return ""


@lru_cache(maxsize=256)
def resolve_passive_node_icon(icon_path: str) -> str:
    """Crop official Keystone / Ascendancy / Notable icon from PoB2 TreeData/1_0/skills.webp."""
    if not icon_path:
        return ""
    _ensure_cache_dirs()
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", icon_path).strip("_").lower()
    cached_p = CACHE_ROOT / "nodes" / f"{slug}.webp"
    if cached_p.exists():
        return _file_to_data_uri(cached_p)

    sprites = _parse_pob2_tree_sprites()
    rect = sprites["skills"].get(icon_path)
    skills_sheet = POB2_TREEDATA_DIR / "skills.webp"
    if rect and skills_sheet.exists():
        try:
            with Image.open(skills_sheet) as im:
                x, y, w, h = rect["x"], rect["y"], rect["w"], rect["h"]
                sub = im.crop((x, y, x + w, y + h))
                sub.save(cached_p, format="WEBP", quality=90)
                return _file_to_data_uri(cached_p)
        except Exception:
            pass
    return ""


def _poe2db_slug(name: str) -> str:
    cleaned = name.replace("'", "").replace("\u2019", "").strip()
    return re.sub(r"[^A-Za-z0-9]+", "_", cleaned).strip("_")


def _fetch_and_cache_poe2db_icon(candidates: list[str], cache_subdir: str = "items") -> str:
    """Auto-fetch 2D item artwork from poe2db CDN on first encounter and cache permanently on disk."""
    _ensure_cache_dirs()
    idx = _load_cache_index()

    for cand in candidates:
        ckey = cand.strip().lower()
        if not ckey:
            continue
        if ckey in idx:
            rel = idx[ckey]
            if rel == "__MISS__":
                continue
            p = CACHE_ROOT / rel
            if p.exists():
                return _file_to_data_uri(p)

    for cand in candidates:
        ckey = cand.strip().lower()
        slug = _poe2db_slug(cand)
        if not slug:
            continue
        url = f"https://poe2db.tw/us/{slug}"
        try:
            req = urllib.request.Request(url, headers=_HTTP_HEADERS)
            with urllib.request.urlopen(req, timeout=6) as resp:
                page_html = resp.read().decode("utf-8", errors="ignore")
            m = _POE2DB_IMG_RE.search(page_html)
            if not m:
                idx[ckey] = "__MISS__"
                continue
            img_url = m.group(0)
            img_req = urllib.request.Request(img_url, headers=_HTTP_HEADERS)
            with urllib.request.urlopen(img_req, timeout=6) as img_resp:
                raw_bytes = img_resp.read()
            if len(raw_bytes) < 120:
                continue
            ext = ".png" if img_url.lower().endswith(".png") else ".webp"
            rel_file = f"{cache_subdir}/{slug.lower()}{ext}"
            dest = CACHE_ROOT / rel_file
            # Convert/normalize via Pillow to compact webp if possible
            try:
                with Image.open(io.BytesIO(raw_bytes)) as im:
                    rel_file = f"{cache_subdir}/{slug.lower()}.webp"
                    dest = CACHE_ROOT / rel_file
                    im.save(dest, format="WEBP", quality=88)
            except Exception:
                dest.write_bytes(raw_bytes)
            idx[ckey] = rel_file
            _save_cache_index(idx)
            return _file_to_data_uri(dest)
        except Exception:
            continue

    _save_cache_index(idx)
    return ""


def resolve_item_icon(item: dict[str, Any], allow_network_fetch: bool = True) -> str:
    """Resolve 2D artwork for ANY Unique, Rare/Magic/Normal Base, Flask, Charm, Jewel, or Currency."""
    cats = _load_guia_catalogs()
    raw_name = str(item.get("name") or "").strip()
    base_name = str(item.get("baseName") or "").strip()
    rarity = str(item.get("rarity") or "NORMAL").upper()
    short_name = raw_name.split(",")[0].strip() if "," in raw_name else raw_name

    # For Unique items, prioritize unique artwork first (e.g. Ingenuity, Prism of Belief, Ngamahu's Chosen)!
    search_order = [short_name, raw_name, base_name] if rarity == "UNIQUE" else [raw_name, short_name, base_name]
    dedup_cands: list[str] = []
    for c in search_order:
        if c and c not in dedup_cands:
            dedup_cands.append(c)

    # 1. Check persistent icon_cache index first (prioritizes already-fetched Unique art!)
    idx = _load_cache_index()
    for cand in dedup_cands:
        rel = idx.get(cand.lower())
        if rel and rel != "__MISS__":
            p = CACHE_ROOT / rel
            if p.exists():
                return _file_to_data_uri(p)

    # 2. If UNIQUE and not in local guia ninja/extra unique catalogs, try auto-fetching exact Unique 2D art BEFORE falling back to generic base icon!
    if rarity == "UNIQUE" and short_name:
        for bucket in ("ninja", "extra", "equipment"):
            rel = cats[bucket].get(short_name.lower())
            if rel and (GUIA_PUBLIC_DIR / rel).exists():
                return _file_to_data_uri(GUIA_PUBLIC_DIR / rel)
        if allow_network_fetch and short_name.lower() != base_name.lower():
            unique_uri = _fetch_and_cache_poe2db_icon([short_name], cache_subdir="items")
            if unique_uri:
                return unique_uri

    # 3. Check all local guia-do-exilado catalogs (equipment, bases, ninja, extra)
    for cand in dedup_cands:
        clow = cand.lower()
        for bucket in ("equipment", "bases", "ninja", "extra"):
            rel = cats[bucket].get(clow)
            if rel:
                full = GUIA_PUBLIC_DIR / rel.lstrip("/")
                if full.exists():
                    return _file_to_data_uri(full)

    # 4. Check icons/quest/ directly for Charms / Quest rewards
    for cand in dedup_cands:
        q_slug = _poe2db_slug(cand)
        q_path = GUIA_PUBLIC_DIR / "icons" / "quest" / f"{q_slug}.webp"
        if q_path.exists():
            return _file_to_data_uri(q_path)

    # 5. Auto-fetch base/flask/charm/item from poe2db CDN and cache permanently!
    if allow_network_fetch and dedup_cands:
        fetched = _fetch_and_cache_poe2db_icon(dedup_cands, cache_subdir="items")
        if fetched:
            return fetched

    return ""


@lru_cache(maxsize=512)
def resolve_gem_icon(gem_name: str, allow_network_fetch: bool = True) -> str:
    """Resolve 2D skill/support gem icon automatically."""
    key = str(gem_name or "").strip()
    if not key:
        return ""
    klow = key.lower()
    cats = _load_guia_catalogs()

    rel = cats["gems"].get(klow)
    if not rel and klow.endswith(" support"):
        rel = cats["gems"].get(klow[: -len(" support")].strip())
    if not rel:
        slug = re.sub(r"[^a-z0-9]", "", klow)
        for cand_slug in (slug, f"{slug}support", f"4k-{slug}support"):
            if cand_slug in cats["gems_by_slug"]:
                rel = cats["gems_by_slug"][cand_slug]
                break
    if rel:
        full = GUIA_PUBLIC_DIR / rel.lstrip("/")
        if full.exists():
            return _file_to_data_uri(full)

    if allow_network_fetch:
        return _fetch_and_cache_poe2db_icon([key, f"{key} Support"], cache_subdir="gems")
    return ""
