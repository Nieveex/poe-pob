"""Import a PoE1 character into a headless Path of Building and print a build summary.

python -I check.py --account NAME#1234 --character NAME [--main SKILL] [--pob DIR] [--flasks on|off] [--lua FILE]

Defaults come from settings.json when it exists (a local file, never shared), Wickerman items
from wickerman.txt. Runs the desktop PoB install (default %APPDATA%/Path of Building Community,
or --pob) so it stays current when PoB updates. The imported
build is saved to data/last.xml. --lua runs an extra Lua file afterwards with the
build loaded (globals: build, refresh, snap, equip, print_).
"""
import argparse
import ctypes
import json
import os
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_POB = os.path.join(os.environ.get("APPDATA", ""), "Path of Building Community")


def fetch(endpoint, account, character):
    query = urllib.parse.urlencode({"accountName": account, "character": character, "realm": "pc"})
    req = urllib.request.Request(f"https://www.pathofexile.com/character-window/{endpoint}?{query}",
                                 headers={"User-Agent": "pob-check/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def lua_path(path):
    return path.replace("\\", "/")


def lua_vars(pairs):
    out = []
    for pair in pairs:
        name, _, value = pair.partition("=")
        if not name.isidentifier():
            sys.exit(f"--var needs NAME=VALUE, got {pair!r}")
        out.append(f"{name} = {json.dumps(value)}")
    return "\n".join(out)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    path = os.path.join(HERE, "settings.json")
    settings = json.load(open(path, encoding="utf-8")) if os.path.isfile(path) else {}
    ap = argparse.ArgumentParser()
    ap.add_argument("--account", default=settings.get("account", ""))
    ap.add_argument("--character", default=settings.get("character", ""))
    ap.add_argument("--main", default=settings.get("mainSkill", ""))
    ap.add_argument("--pob", default=settings.get("pobPath", ""))
    ap.add_argument("--flasks", choices=("on", "off"), default="on")
    ap.add_argument("--lua", default="")
    ap.add_argument("--offline", action="store_true", help="reuse the last downloaded character")
    ap.add_argument("--var", action="append", default=[], help="NAME=VALUE, set as a Lua global string")
    args = ap.parse_args()

    if not args.account or not args.character:
        sys.exit("Set your PoE account name (with its #1234) and character name in the plugin's options.")
    pob = args.pob or DEFAULT_POB
    if not os.path.isfile(os.path.join(pob, "lua51.dll")):
        sys.exit(f"Path of Building (Community, Windows) not found at {pob}. Set its folder in the plugin's options.")
    data = os.path.join(HERE, "data")
    os.makedirs(data, exist_ok=True)
    os.makedirs(os.path.join(HERE, "user"), exist_ok=True)
    try:
        for endpoint, name in (() if args.offline else (("get-items", "items.json"), ("get-passive-skills", "passives.json"))):
            body = fetch(endpoint, args.account, args.character)
            if body.strip() in ("", "false"):
                sys.exit(f"pathofexile.com returned no data for {args.character} (profile or characters tab private?)")
            open(os.path.join(data, name), "w", encoding="utf-8").write(body)
    except OSError as exc:
        sys.exit(f"Could not fetch the character: {exc}")

    extra = os.path.abspath(args.lua) if args.lua else ""
    if extra and not os.path.isfile(extra):
        sys.exit(f"--lua file not found: {extra}")
    log = os.path.join(data, "out.log")
    # PoB loads its modules relative to its own folder, so run from there.
    os.chdir(pob)
    os.add_dll_directory(pob)
    lua = ctypes.CDLL(os.path.join(pob, "lua51.dll"))
    lua.luaL_newstate.restype = ctypes.c_void_p
    lua.luaL_openlibs.argtypes = [ctypes.c_void_p]
    lua.luaL_loadstring.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lua.lua_pcall.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    lua.lua_tolstring.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    lua.lua_tolstring.restype = ctypes.c_char_p
    state = lua.luaL_newstate()
    lua.luaL_openlibs(state)
    src = f'''
LOGF = io.open("{lua_path(log)}", "w")
USERPATH = "{lua_path(os.path.join(HERE, 'user'))}/"
ENGINE = "{lua_path(HERE)}/"
FLASKS = "{args.flasks}"
MAINSKILL = {json.dumps(args.main)}
{lua_vars(args.var)}
local ok, err = xpcall(function()
  dofile(ENGINE .. "headless.lua")
  dofile(ENGINE .. "check.lua")
  if "{lua_path(extra)}" ~= "" then dofile("{lua_path(extra)}") end
end, function(e) return tostring(e) .. "\\n" .. debug.traceback() end)
if not ok then LOGF:write("LUAERR " .. tostring(err) .. "\\n") end
LOGF:close()
'''
    if lua.luaL_loadstring(state, src.encode()) or lua.lua_pcall(state, 0, 0, 0):
        print("HOSTERR", lua.lua_tolstring(state, -1, None))
    out = open(log, encoding="utf-8", errors="replace").read()
    print(out)
    if "LUAERR" in out:
        sys.exit(1)


if __name__ == "__main__":
    main()
