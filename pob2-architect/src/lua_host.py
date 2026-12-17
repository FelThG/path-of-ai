"""Headless Python host for Path of Building Community (PoE2) via lua51.dll."""

from __future__ import annotations

import ctypes
import json
import os
import zlib
from pathlib import Path
from typing import Any


LUA_MULTRET = -1
LUA_GLOBALSINDEX = -10002
DEFAULT_POB2_DIR = Path(os.environ.get("POB2_APP_DIR") or (Path(os.environ.get("APPDATA", "")) / "Path of Building Community (PoE2)"))
DEFAULT_BUILDS_DIR = Path(os.environ.get("POB2_BUILDS_DIR") or (Path(os.environ.get("USERPROFILE", "")) / "Documents" / "Path of Building (PoE2)" / "Builds"))
DEFAULT_WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REFS_DIR = DEFAULT_WORKSPACE_ROOT / "_refs"
DEFAULT_VENDORED_LUA_DIR = Path(__file__).resolve().parent / "lua_bridge"
DEFAULT_GUIA_LUA_DIR = (
    DEFAULT_VENDORED_LUA_DIR
    if (DEFAULT_VENDORED_LUA_DIR / "worker_init.lua").exists()
    else (DEFAULT_REFS_DIR / "guia-do-exilado-main" / "main" / "src" / "pob" / "lua")
)


class PobHostError(RuntimeError):
    """Structured error raised by the PoB2 LuaJIT host."""

    def __init__(self, code: str, message: str, details: Any = None) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message
        self.details = details


def _to_posix(path: Path | str) -> str:
    return str(path).replace("\\", "/")


def _lua_quote(value: str) -> str:
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", "\\r")
        .replace("\n", "\\n")
    )


class Pob2LuaHost:
    """Manages an in-process LuaJIT 5.1 state running the installed PoB2 engine."""

    def __init__(
        self,
        pob_dir: Path | str | None = None,
        guia_lua_dir: Path | str | None = None,
        builds_dir: Path | str | None = None,
    ) -> None:
        self.pob_dir = Path(pob_dir) if pob_dir else DEFAULT_POB2_DIR
        self.guia_lua_dir = Path(guia_lua_dir) if guia_lua_dir else DEFAULT_GUIA_LUA_DIR
        self.builds_dir = Path(builds_dir) if builds_dir else DEFAULT_BUILDS_DIR
        self.ai_lua_path = Path(__file__).resolve().parent / "ai_extensions.lua"

        if not (self.pob_dir / "lua51.dll").exists():
            raise PobHostError(
                "POB_NOT_FOUND",
                f"lua51.dll not found in '{self.pob_dir}'",
                {"pob_dir": str(self.pob_dir)},
            )
        if not (self.pob_dir / "Launch.lua").exists():
            raise PobHostError(
                "POB_NOT_FOUND",
                f"Launch.lua not found in '{self.pob_dir}'",
                {"pob_dir": str(self.pob_dir)},
            )
        for req_file in ("pob_headless_wrapper.lua", "pob_simplegraphic.def.lua", "worker_init.lua", "bridge.lua", "trader_bridge.lua"):
            if not (self.guia_lua_dir / req_file).exists():
                raise PobHostError(
                    "BRIDGE_LUA_MISSING",
                    f"Required Lua bridge file '{req_file}' missing in '{self.guia_lua_dir}'",
                )

        self._cwd_anchor = os.getcwd()
        self._callbacks: list[Any] = []
        self._loaded_deps: list[Any] = []
        self._req_id = 0
        self._booted = False
        self._trader_loaded = False
        self._ai_loaded = False
        self._console_logs: list[str] = []

        self._load_dll()
        self.L = self.lua.luaL_newstate()
        if not self.L:
            raise PobHostError("POB_BOOT_FAILED", "Failed to allocate Lua state via lua51.dll")

    def _load_dll(self) -> None:
        if os.name == "nt":
            try:
                ctypes.windll.kernel32.SetDllDirectoryW(str(self.pob_dir))
            except OSError:
                pass

        for dep in ("zlib1.dll", "libcurl.dll", "lcurl.dll"):
            dep_path = self.pob_dir / dep
            if dep_path.exists():
                try:
                    self._loaded_deps.append(ctypes.CDLL(str(dep_path)))
                except OSError:
                    pass

        self.lua = ctypes.CDLL(str(self.pob_dir / "lua51.dll"))
        self.LuaCFunction = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p)

        self.lua.luaL_newstate.restype = ctypes.c_void_p
        self.lua.luaL_openlibs.argtypes = [ctypes.c_void_p]
        self.lua.luaL_loadbuffer.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p]
        self.lua.luaL_loadbuffer.restype = ctypes.c_int
        self.lua.lua_pcall.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        self.lua.lua_pcall.restype = ctypes.c_int
        self.lua.lua_tolstring.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_size_t)]
        self.lua.lua_tolstring.restype = ctypes.POINTER(ctypes.c_char)
        self.lua.lua_pushlstring.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
        self.lua.lua_pushstring.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        self.lua.lua_pushnil.argtypes = [ctypes.c_void_p]
        self.lua.lua_pushcclosure.argtypes = [ctypes.c_void_p, self.LuaCFunction, ctypes.c_int]
        self.lua.lua_setfield.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p]
        self.lua.lua_getfield.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p]
        self.lua.lua_gettop.argtypes = [ctypes.c_void_p]
        self.lua.lua_gettop.restype = ctypes.c_int
        self.lua.lua_settop.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lua.lua_close.argtypes = [ctypes.c_void_p]

    def _with_pob_cwd(self, fn):
        prev = os.getcwd()
        try:
            os.chdir(self.pob_dir)
            return fn()
        finally:
            try:
                os.chdir(prev)
            except OSError:
                os.chdir(self._cwd_anchor)

    def _read_lua_bytes(self, L: int, idx: int) -> bytes | None:
        length = ctypes.c_size_t(0)
        ptr = self.lua.lua_tolstring(L, idx, ctypes.byref(length))
        if not ptr:
            return None
        return ctypes.string_at(ptr, length.value)

    def _read_lua_str(self, L: int, idx: int) -> str:
        raw = self._read_lua_bytes(L, idx)
        if raw is None:
            return ""
        return raw.decode("utf-8", errors="replace")

    def _push_lua_bytes(self, L: int, data: bytes) -> None:
        if not data:
            self.lua.lua_pushstring(L, b"")
        else:
            self.lua.lua_pushlstring(L, data, len(data))

    def _check(self, status: int, what: str, close_on_error: bool = False) -> None:
        if status == 0:
            return
        err_msg = self._read_lua_str(self.L, -1) or "?"
        self.lua.lua_settop(self.L, 0)
        if close_on_error:
            self.close()
        raise PobHostError("POB_BOOT_FAILED" if close_on_error else "LUA_ERROR", f"Lua error during {what}: {err_msg}")

    def _dostring(self, code: str, what: str, close_on_error: bool = False) -> None:
        raw = code.encode("utf-8")
        self._check(self.lua.luaL_loadbuffer(self.L, raw, len(raw), f"={what}".encode("utf-8")), what, close_on_error)
        self._check(self.lua.lua_pcall(self.L, 0, LUA_MULTRET, 0), what, close_on_error)

    def _load_file(self, file_path: Path, what: str, close_on_error: bool = False) -> None:
        raw = file_path.read_bytes()
        chunk_name = f"@{_to_posix(file_path)}".encode("utf-8")
        self._check(self.lua.luaL_loadbuffer(self.L, raw, len(raw), chunk_name), what, close_on_error)
        self._check(self.lua.lua_pcall(self.L, 0, LUA_MULTRET, 0), what, close_on_error)

    def _bind_global(self, name: str, func) -> None:
        cb = self.LuaCFunction(func)
        self._callbacks.append(cb)
        self.lua.lua_pushcclosure(self.L, cb, 0)
        self.lua.lua_setfield(self.L, LUA_GLOBALSINDEX, name.encode("utf-8"))

    def _register_callbacks(self) -> None:
        def deflate_cb(L):
            try:
                if self.lua.lua_gettop(L) < 1:
                    self.lua.lua_pushnil(L)
                    self.lua.lua_pushstring(L, b"Deflate expects 1 argument")
                    return 2
                raw = self._read_lua_bytes(L, 1)
                if raw is None:
                    self.lua.lua_pushnil(L)
                    self.lua.lua_pushstring(L, b"Deflate argument must be a string")
                    return 2
                self._push_lua_bytes(L, zlib.compress(raw))
                return 1
            except Exception as exc:
                self.lua.lua_pushnil(L)
                self.lua.lua_pushstring(L, str(exc).encode("utf-8", errors="replace"))
                return 2

        def inflate_cb(L):
            try:
                if self.lua.lua_gettop(L) < 1:
                    self.lua.lua_pushnil(L)
                    self.lua.lua_pushstring(L, b"Inflate expects 1 argument")
                    return 2
                raw = self._read_lua_bytes(L, 1)
                if raw is None:
                    self.lua.lua_pushnil(L)
                    self.lua.lua_pushstring(L, b"Inflate argument must be a string")
                    return 2
                try:
                    out = zlib.decompress(raw)
                except zlib.error:
                    out = zlib.decompress(raw, -zlib.MAX_WBITS)
                self._push_lua_bytes(L, out)
                return 1
            except Exception as exc:
                self.lua.lua_pushnil(L)
                self.lua.lua_pushstring(L, str(exc).encode("utf-8", errors="replace"))
                return 2

        def conprintf_cb(L):
            try:
                if self.lua.lua_gettop(L) >= 1:
                    msg = self._read_lua_str(L, 1)
                    if msg:
                        self._console_logs.append(msg)
                        if len(self._console_logs) > 200:
                            self._console_logs.pop(0)
            except Exception:
                pass
            return 0

        def conprinttable_cb(_L):
            return 0

        self._bind_global("ConPrintf", conprintf_cb)
        self._bind_global("ConPrintTable", conprinttable_cb)

        zlib_lua = """
do
  local ffi = require("ffi")
  pcall(ffi.cdef, [[
    unsigned long compressBound(unsigned long sourceLen);
    int compress2(uint8_t *dest, unsigned long *destLen, const uint8_t *source, unsigned long sourceLen, int level);
    int uncompress(uint8_t *dest, unsigned long *destLen, const uint8_t *source, unsigned long sourceLen);
  ]])
  local z = ffi.load("zlib1")
  function Deflate(raw)
    if type(raw) ~= "string" then return nil, "Deflate expects string" end
    local bound = z.compressBound(#raw)
    local dst = ffi.new("uint8_t[?]", bound)
    local dlen = ffi.new("unsigned long[1]", bound)
    local rc = z.compress2(dst, dlen, raw, #raw, 6)
    if rc ~= 0 then return nil, "compress2 failed: " .. tostring(rc) end
    return ffi.string(dst, dlen[0])
  end
  function Inflate(raw)
    if type(raw) ~= "string" then return nil, "Inflate expects string" end
    local cap = math.max(65536, #raw * 8)
    while cap <= 33554432 do
      local dst = ffi.new("uint8_t[?]", cap)
      local dlen = ffi.new("unsigned long[1]", cap)
      local rc = z.uncompress(dst, dlen, raw, #raw)
      if rc == 0 then
        return ffi.string(dst, dlen[0])
      elseif rc ~= -5 then
        return nil, "uncompress failed: " .. tostring(rc)
      end
      cap = cap * 4
    end
    return nil, "uncompress exceeded 32MB"
  end
end
"""
        self._with_pob_cwd(lambda: self._dostring(zlib_lua, "zlib_ffi_bind"))

    def boot(self) -> None:
        if self._booted:
            return
        if not self.L:
            raise PobHostError("POB_BOOT_FAILED", "Lua state is closed")
        if (self.pob_dir / "first.run").exists():
            raise PobHostError("POB_FIRST_RUN", "PoB2 has a pending first.run file; open PoB2 GUI once first.")

        self.lua.luaL_openlibs(self.L)

        src = _to_posix(self.pob_dir)
        lua_modules = _to_posix(self.pob_dir / "lua")
        bridge = _to_posix(self.guia_lua_dir / "bridge.lua")
        headless = _to_posix(self.guia_lua_dir / "pob_headless_wrapper.lua")
        sg_def = _to_posix(self.guia_lua_dir / "pob_simplegraphic.def.lua")
        worker_init = _to_posix(self.guia_lua_dir / "worker_init.lua")

        prelude = "\n".join(
            [
                f'POE2VALUE_BRIDGE = "{_lua_quote(bridge)}"',
                f'POE2VALUE_HEADLESS_WRAPPER = "{_lua_quote(headless)}"',
                f'POE2VALUE_SIMPLEGRAPHIC_DEF = "{_lua_quote(sg_def)}"',
                f'POE2VALUE_POB_PROGRAM = "{_lua_quote(src)}"',
                f'package.path = table.concat({{ "{_lua_quote(src)}/?.lua", "{_lua_quote(src)}/?/init.lua", "{_lua_quote(lua_modules)}/?.lua", "{_lua_quote(lua_modules)}/?/init.lua", package.path }}, ";")',
                f'package.cpath = table.concat({{ "{_lua_quote(src)}/?.dll", package.cpath }}, ";")',
                f'arg = {{ [0] = "{_lua_quote(worker_init)}" }}',
                'io.stdout:setvbuf("no")',
                "io.stdout = io.stderr",
            ]
        )
        self._dostring(prelude, "prelude", close_on_error=True)
        self._with_pob_cwd(lambda: self._load_file(self.guia_lua_dir / "worker_init.lua", "worker_init.lua", close_on_error=True))
        self._register_callbacks()
        self._booted = True

    def ensure_trader_loaded(self) -> None:
        if not self._booted:
            self.boot()
        if self._trader_loaded:
            return
        self._with_pob_cwd(lambda: self._load_file(self.guia_lua_dir / "trader_bridge.lua", "trader_bridge.lua"))
        self._trader_loaded = True

    def ensure_ai_loaded(self) -> None:
        if not self._booted:
            self.boot()
        if self._ai_loaded:
            return
        self._with_pob_cwd(lambda: self._load_file(self.ai_lua_path, "ai_extensions.lua"))
        self._ai_loaded = True

    def _call_json_global(self, global_fn: str, payload_obj: dict[str, Any], label: str) -> dict[str, Any]:
        payload = json.dumps(payload_obj, ensure_ascii=False).encode("utf-8")

        def _run() -> str:
            self.lua.lua_getfield(self.L, LUA_GLOBALSINDEX, global_fn.encode("utf-8"))
            self._push_lua_bytes(self.L, payload)
            self._check(self.lua.lua_pcall(self.L, 1, 1, 0), label)
            reply_str = self._read_lua_str(self.L, -1)
            self.lua.lua_settop(self.L, 0)
            return reply_str

        raw_reply = self._with_pob_cwd(_run)
        if not raw_reply:
            raise PobHostError("LUA_EMPTY_RESPONSE", f"Empty response from {label}")
        reply = json.loads(raw_reply)
        if not reply.get("ok"):
            err = reply.get("error") or {}
            raise PobHostError(err.get("code", "CALC_FAILED"), err.get("message", f"Error in {label}"), err.get("details"))
        return reply.get("result") or {}

    def dispatch_bridge(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self._booted:
            self.boot()
        self._req_id += 1
        return self._call_json_global(
            "poe2value_dispatch",
            {"id": self._req_id, "method": method, "params": params or {}},
            f"bridge:{method}",
        )

    def dispatch_trader(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.ensure_trader_loaded()
        return self._call_json_global(
            "gde_trader_dispatch",
            {"method": method, "params": params or {}},
            f"trader:{method}",
        )

    def dispatch_ai(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.ensure_ai_loaded()
        self._req_id += 1
        return self._call_json_global(
            "poe2ai_dispatch",
            {"id": self._req_id, "method": method, "params": params or {}},
            f"ai:{method}",
        )

    def close(self) -> None:
        if self.L:
            try:
                self.lua.lua_close(self.L)
            except Exception:
                pass
            self.L = None
        self._booted = False
        self._trader_loaded = False
        self._ai_loaded = False
        self._callbacks.clear()
        try:
            os.chdir(self._cwd_anchor)
        except OSError:
            pass
