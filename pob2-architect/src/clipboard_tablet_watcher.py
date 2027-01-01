"""Passive Windows clipboard watcher for PoE 2 item tooltips (100% ToS-safe).

Does NOT touch game memory, does NOT inject input, does NOT automate clicks.
Simply watches text that the user manually copies with Ctrl+C and appends
unique PoE 2 items to an output file for batch price-checking.

Usage:
    python clipboard_tablet_watcher.py --out tablets_clipboard.txt
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import sys
import time
from pathlib import Path

CF_UNICODETEXT = 13
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

user32.OpenClipboard.argtypes = [ctypes.c_void_p]
user32.OpenClipboard.restype = ctypes.c_bool
user32.GetClipboardData.argtypes = [ctypes.c_uint]
user32.GetClipboardData.restype = ctypes.c_void_p
user32.CloseClipboard.restype = ctypes.c_bool
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.restype = ctypes.c_bool


def get_clipboard_text() -> str:
    if not user32.OpenClipboard(None):
        return ""
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr) or ""
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def is_poe2_item(text: str, tablets_only: bool = True) -> bool:
    if "Item Class:" not in text or "Rarity:" not in text:
        return False
    if tablets_only and "Tablet" not in text:
        return False
    return True


def summarize_item(text: str) -> str:
    lines = [l.strip() for l in text.splitlines() if l.strip() and not l.startswith("--------")]
    name = lines[2] if len(lines) > 2 else (lines[0] if lines else "Item")
    return name


def main() -> None:
    ap = argparse.ArgumentParser(description="Passive PoE 2 clipboard watcher")
    ap.add_argument("--out", required=True, help="Output text file path")
    ap.add_argument("--all-items", action="store_true", help="Capture any PoE 2 item, not just Tablets")
    ap.add_argument("--poll", type=float, default=0.25, help="Poll interval in seconds")
    args = ap.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()

    # Load existing hashes so restarts never duplicate
    if out_path.exists():
        raw = out_path.read_text(encoding="utf-8", errors="ignore")
        for chunk in raw.split("\n===ITEM===\n"):
            c = chunk.strip()
            if c:
                seen.add(hashlib.sha1(c.encode("utf-8")).hexdigest())

    count = len(seen)
    last_text = ""
    print(f"[WATCHER STARTED] Saving to: {out_path} (already captured: {count}, tablets_only={not args.all_items})", flush=True)

    while True:
        try:
            txt = get_clipboard_text().replace("\r\n", "\n").strip()
            if txt and txt != last_text:
                last_text = txt
                if is_poe2_item(txt, tablets_only=not args.all_items):
                    h = hashlib.sha1(txt.encode("utf-8")).hexdigest()
                    if h not in seen:
                        seen.add(h)
                        count += 1
                        with out_path.open("a", encoding="utf-8") as fp:
                            if count > 1:
                                fp.write("\n===ITEM===\n")
                            fp.write(txt + "\n")
                        print(f"[#{count}] Captured: {summarize_item(txt)}", flush=True)
        except Exception as exc:
            print(f"[WARN] {exc}", flush=True)
        time.sleep(args.poll)


if __name__ == "__main__":
    main()
