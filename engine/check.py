"""Import a PoE1 character into a headless Path of Building and print a build summary.

python -I check.py --account NAME#1234 --character NAME [--main SKILL] [--pob DIR] [--flasks on|off] [--lua FILE | --code LUA]
python -I check.py --build LINK_OR_CODE_OR_FILE [...]   (someone else's build: a pobb.in/poe.ninja/pastebin/... link,
                                                          a PoB export code, a profile link, or a file with one)
python -I check.py --game poe2 [--pob2 DIR] [...]       (PoE2: the newest build saved in Path of Building (PoE2), which
                                                          imports the character with the player's own sign-in)

Defaults come from settings.json when it exists (a local file, never shared), Wickerman items
from wickerman.txt. Runs the desktop PoB install (default %APPDATA%/Path of Building Community,
or --pob) so it stays current when PoB updates. The imported
build is saved to data/last.xml. --lua (a file) or --code (inline, URL-encoded) runs extra Lua afterwards with the
build loaded: globals build, refresh, snap, equip, print_, plus the experiment helpers in lab.lua.
"""
import argparse
import base64
import ctypes
import json
import os
import re
import sys
import urllib.parse
import time
import urllib.request
import xml.etree.ElementTree as ET
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_POB = os.path.join(os.environ.get("APPDATA", ""), "Path of Building Community")
# shortcut: PoB2's installer folder isn't documented; these are guesses until one is confirmed (pob2Path overrides)
POB2_DIRS = [os.path.join(os.environ.get(v, ""), n) for v in ("APPDATA", "LOCALAPPDATA")
             for n in ("Path of Building Community (PoE2)", "Path of Building (PoE2)")]
POE1_IMPORT = ("PoE1 characters are read from your public profile: check the account name (with its #1234) and character "
               "name, and that Characters is public at https://www.pathofexile.com/my-account/privacy")
POE2_IMPORT = ("To import your character: open Path of Building (PoE2), go to Import/Export Build, sign in with your "
               "Path of Exile account, pick your character and import it, then save the build (Ctrl+S). Do the same "
               "again whenever your gear or passives change.")


def documents():
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf)  # CSIDL_PERSONAL: the Documents folder PoB saves to
    return buf.value


def poe2_build():
    """The newest build saved in Path of Building (PoE2): it imports the character itself, with the player's sign-in."""
    user = os.path.join(documents(), "Path of Building (PoE2)")
    folder = os.path.join(user, "Builds")
    try:  # PoB2's options can move the build folder
        misc = ET.parse(os.path.join(user, "Settings.xml")).getroot().find("Misc")
        folder = (misc.get("buildPath") if misc is not None else None) or folder
    except (OSError, ET.ParseError):
        pass
    builds = [os.path.join(d, f) for d, _, files in os.walk(folder) for f in files if f.lower().endswith(".xml")]
    if not builds:
        sys.exit(f"No saved Path of Building (PoE2) build in {folder}.\n{POE2_IMPORT}")
    newest = max(builds, key=os.path.getmtime)
    hours = (time.time() - os.path.getmtime(newest)) / 3600
    age = "under an hour" if hours < 1 else f"{hours:.0f} hours" if hours < 48 else f"{hours / 24:.0f} days"
    print(f"PoE2 build: {os.path.basename(newest)[:-4]}, saved in Path of Building (PoE2) {age} ago. "
          "If your gear changed since, import the character there again and save.")
    return newest


def fetch(endpoint, account, character):
    query = urllib.parse.urlencode({"accountName": account, "character": character, "realm": "pc"})
    req = urllib.request.Request(f"https://www.pathofexile.com/character-window/{endpoint}?{query}",
                                 headers={"User-Agent": "pob-check/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": "pob-check/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8").strip()


def resolve_build(spec, pob):
    """Someone else's build -> (PoB XML, None), or (None, (account, character)) for a profile or poe.ninja character link."""
    s = spec.strip()
    m = (re.search(r"pathofexile\.com/account/view-profile/([^/?#]+)[^#]*?characterName=([^&#]+)", s)
         or re.search(r"poe\.ninja/(?:poe1/)?builds/[^/]+/character/([^/?#]+)/([^/?#]+)", s))
    if m:
        account, character = (urllib.parse.unquote(x) for x in m.groups())
        return None, (re.sub(r"-(\d{4})$", r"#\1", account), character)  # URLs write the #1234 tag as -1234
    if os.path.isfile(s):
        s = open(s, encoding="utf-8").read().strip()
    elif s.startswith("http"):
        # PoB's own list of build sites (regexURL/downloadURL are Lua patterns), so new sites follow PoB updates
        sites = open(os.path.join(pob, "Modules", "BuildSiteTools.lua"), encoding="utf-8").read()
        for rx, dl in re.findall(r'regexURL = "([^"]+)", downloadURL = "([^"]+)"', sites):
            rx = re.sub(r"%(.)", lambda c: {"s": r"\s", "w": r"\w", "d": r"\d"}.get(c.group(1), "\\" + c.group(1)), rx)
            hit = re.search(rx, s)
            if hit:
                try:
                    s = download("https://" + dl.replace("%.", ".").replace("%1", hit.group(1)))
                except OSError as exc:
                    sys.exit(f"Could not download the build from {s}: {exc}")
                break
        else:
            sys.exit("That link isn't from a build site Path of Building knows (pobb.in, poe.ninja/pob, pastebin, ...).")
    if s.startswith("<"):
        return s, None
    try:
        return zlib.decompress(base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))).decode("utf-8"), None
    except (ValueError, zlib.error):
        sys.exit("--build needs a build link, a PoB export code, a profile or poe.ninja character link, or a file with one.")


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
    ap.add_argument("--main", default=None)
    ap.add_argument("--pob", default=settings.get("pobPath", ""))
    ap.add_argument("--flasks", choices=("on", "off"), default="on")
    ap.add_argument("--lua", default="")
    ap.add_argument("--code", default="", help="URL-encoded Lua (JavaScript's encodeURIComponent) to run like --lua")
    ap.add_argument("--offline", action="store_true", help="reuse the last downloaded character")
    ap.add_argument("--var", action="append", default=[], help="NAME=VALUE, set as a Lua global string")
    ap.add_argument("--build", default="", help="someone else's build: link, PoB export code, profile link, or a file")
    ap.add_argument("--game", choices=("poe1", "poe2"), default="poe1")
    ap.add_argument("--pob2", default="", help="Path of Building (PoE2) folder, if not in a default place")
    args = ap.parse_args()

    poe2 = args.game == "poe2"
    if poe2:
        dirs = ([args.pob2] if args.pob2 else []) + POB2_DIRS
        pob = next((d for d in dirs if os.path.isfile(os.path.join(d, "lua51.dll"))), "")
        if not pob:
            sys.exit("Path of Building (PoE2) not found. Install it from "
                     "https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases (or set its folder in the "
                     f"plugin's options).\n{POE2_IMPORT}")
    else:
        pob = args.pob or DEFAULT_POB
        if not os.path.isfile(os.path.join(pob, "lua51.dll")):
            sys.exit(f"Path of Building (Community, Windows) not found at {pob}. Set its folder in the plugin's options.")
    data = os.path.join(HERE, "data")
    os.makedirs(data, exist_ok=True)
    os.makedirs(os.path.join(HERE, "user"), exist_ok=True)
    # someone else's build keeps its own files, so --offline runs on your character still find yours
    xml, prefix, name = None, "other-" if args.build else "poe2-" if poe2 else "", ""
    buildxml = os.path.join(data, "other.xml")
    if args.build:
        xml, who = resolve_build(args.build, pob)
        if who and poe2:
            sys.exit("PoE2 characters can't be fetched from a profile link: pathofexile.com only shares them after "
                     "their owner signs in. Use a build link or PoB export code instead.")
        if who:
            args.account, args.character = who
        if xml:
            open(os.path.join(data, "other.xml"), "w", encoding="utf-8").write(xml)
    elif poe2:  # a copy on an ASCII path: Lua's io.open can't open non-ASCII Windows paths
        built = poe2_build()
        xml, name, buildxml = open(built, encoding="utf-8").read(), os.path.basename(built)[:-4], os.path.join(data, "poe2.xml")
        open(buildxml, "w", encoding="utf-8").write(xml)
    main_skill = args.main if args.main is not None else ("" if args.build or poe2 else settings.get("mainSkill", ""))
    if not xml and (not args.account or not args.character):
        sys.exit("Set your PoE account name (with its #1234) and character name in the plugin's options.")
    try:
        for endpoint, name in (() if args.offline or xml else (("get-items", "items.json"), ("get-passive-skills", "passives.json"))):
            body = fetch(endpoint, args.account, args.character)
            if body.strip() in ("", "false"):
                sys.exit(f"pathofexile.com returned no data for {args.character}.\n{POE1_IMPORT}")
            open(os.path.join(data, prefix + name), "w", encoding="utf-8").write(body)
    except OSError as exc:
        sys.exit(f"Could not fetch the character: {exc}\n{POE1_IMPORT}")

    if args.lua and args.code:
        sys.exit("Give --lua or --code, not both.")
    extra = os.path.abspath(args.lua) if args.lua else ""
    if extra and not os.path.isfile(extra):
        sys.exit(f"--lua file not found: {extra}")
    if args.code:
        extra = os.path.join(data, "code.lua")
        open(extra, "w", encoding="utf-8").write(urllib.parse.unquote(args.code))
    log = os.path.join(data, "out.log")
    # PoB loads its modules relative to its own folder, so run from there.
    os.chdir(pob)
    os.add_dll_directory(pob)
    lua = ctypes.CDLL(os.path.join(pob, "lua51.dll"))
    lua.luaL_newstate.restype = ctypes.c_void_p
    lua.luaL_openlibs.argtypes = [ctypes.c_void_p]
    lua.luaL_loadstring.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lua.lua_pcall.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    lua.lua_tolstring.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_size_t)]
    lua.lua_tolstring.restype = ctypes.c_void_p  # not c_char_p: compressed data has NUL bytes
    lua.lua_pushlstring.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
    lua_fn = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p)
    lua.lua_pushcclosure.argtypes = [ctypes.c_void_p, lua_fn, ctypes.c_int]
    lua.lua_setfield.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p]
    state = lua.luaL_newstate()
    lua.luaL_openlibs(state)

    @lua_fn
    def inflate(L):
        """INFLATE(data) for Lua: the desktop app's Inflate, which PoB needs for its timeless jewel tables."""
        size = ctypes.c_size_t()
        p = lua.lua_tolstring(L, 1, ctypes.byref(size))
        try:
            out = zlib.decompress(ctypes.string_at(p, size.value)) if p else b""
        except zlib.error:
            return 0  # nil: PoB then reports the table as missing
        lua.lua_pushlstring(L, out, len(out))
        return 1
    lua.lua_pushcclosure(state, inflate, 0)
    lua.lua_setfield(state, -10002, b"INFLATE")  # -10002 = LUA_GLOBALSINDEX
    src = f'''
LOGF = io.open("{lua_path(log)}", "w")
USERPATH = "{lua_path(os.path.join(HERE, 'user'))}/"
ENGINE = "{lua_path(HERE)}/"
FLASKS = "{args.flasks}"
MAINSKILL = {json.dumps(main_skill)}
DATAPREFIX = "{prefix}"
BUILDXML = "{lua_path(buildxml) if xml else ''}"
BUILDNAME = {json.dumps(name, ensure_ascii=False)}
{lua_vars(args.var)}
local ok, err = xpcall(function()
  dofile(ENGINE .. "headless.lua")
  dofile(ENGINE .. "check.lua")
  if "{lua_path(extra)}" ~= "" then dofile(ENGINE .. "lab.lua") dofile("{lua_path(extra)}") end
end, function(e) return tostring(e) .. "\\n" .. debug.traceback() end)
if not ok then LOGF:write("LUAERR " .. tostring(err) .. "\\n") end
LOGF:close()
'''
    if lua.luaL_loadstring(state, src.encode()) or lua.lua_pcall(state, 0, 0, 0):
        print("HOSTERR", ctypes.string_at(lua.lua_tolstring(state, -1, None)).decode(errors="replace"))
    out = open(log, encoding="utf-8", errors="replace").read()
    print(out)
    if "LUAERR" in out:
        sys.exit(1)


if __name__ == "__main__":
    main()
