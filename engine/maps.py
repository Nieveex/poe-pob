"""Map modifiers this character should avoid, and an in-game search regex for them.

python -I maps.py [--min PERCENT] [--account ..] [--character ..] [--main ..] [--pob ..]

Applies every map modifier Path of Building models to the character (top tier, one at a time) and
measures the damage and EHP lost, adds rules for what PoB cannot simulate (reflect, no regeneration),
then builds the shortest search text that picks those modifiers out (the in-game search box holds 50
characters, so the worst ones go first).
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIMIT = 50  # characters the in-game search box accepts
# Map modifiers Path of Building has no simulation for: name, in-game text.
UNMODELLED = {
    "elemental reflect": "Monsters reflect %d%% of Elemental Damage",
    "physical reflect": "Monsters reflect %d%% of Physical Damage",
}
# Other lines a map can show, so a search piece doesn't match them by accident.
OTHER_MAP_TEXT = [
    "Item Quantity", "Item Rarity", "Monster Pack Size", "More Currency", "More Scarabs", "More Maps", "Map Tier", "Quality",
    "Area is inhabited by Abominations", "Area is inhabited by Undead", "Area is inhabited by Ghosts", "Area is inhabited by Goatmen",
    "Area is inhabited by Sea Witches and their Spawn", "Area is inhabited by Skeletons", "Area is inhabited by Animals",
    "Area is inhabited by Demons", "Area is inhabited by Humanoids", "Area is inhabited by Lunaris fanatics",
    "Area is inhabited by Solaris fanatics", "Area is inhabited by ranged monsters", "Area is inhabited by %d additional Rogue Exiles",
    "Area has increased monster variety", "Area contains many Totems", "Area contains two Unique Bosses",
    "Area has patches of Burning Ground", "Area has patches of Chilled Ground", "Area has patches of Shocked Ground",
    "Area has patches of desecrated ground", "Area has patches of Consecrated Ground",
    "Players are Cursed with Elemental Weakness", "Players are Cursed with Vulnerability", "Players are Cursed with Enfeeble",
    "Players are Cursed with Temporal Chains", "Monsters fire %d additional Projectiles", "Monsters' skills Chain %d additional times",
    "Rare Monsters each have %d additional Modifiers", "Monsters gain an Endurance Charge on Hit", "Monsters gain a Frenzy Charge on Hit",
    "Monsters gain a Power Charge on Hit", "Monsters have %d%% increased Area of Effect", "Monsters cannot be Stunned",
    "Monsters steal Power, Frenzy and Endurance charges on Hit", "Unique Bosses are Possessed", "Magic Monster Packs",
    "Rare Monsters", "%d%% more Magic Monsters", "%d%% more Rare Monsters", "Monsters have %d%% increased Critical Strike Chance",
    "Monsters are Immune to randomly chosen Elemental Ailments or Stun", "Players have %d%% less Area of Effect",
    "Buried Treasure", "Strongbox", "Abyss", "Breach", "Harbinger", "Shrine", "Ritual", "Expedition", "Legion", "Delirium",
]


def words(line):
    """In-game mod text without its numbers, lower case, as the search matches it."""
    line = re.sub(r"\(%d to %d\)%%|%d%%|%d|%%|\d+(\.\d+)?|[+\-()%]", " ", line.lower())
    return re.sub(r"\s+", " ", line).strip()


def unmodelled(pob):
    """Map mods Path of Building lists without simulating them, name -> in-game text (the comments in its ModMap.lua)."""
    try:
        text = open(os.path.join(pob, "Data", "ModMap.lua"), encoding="utf-8").read()
    except OSError:
        return {}
    return dict(re.findall(r'\["([^"]+)"\]\s*=\s*\{\s*\},\s*--\s*(.+)', text))


def shortest_unique(own, others):
    """Shortest piece of one of `own` lines that appears in no line of `others`."""
    best = None
    for line in own:
        text = words(line)
        for size in range(3, len(text) + 1):
            if best and size >= len(best):
                break
            for i in range(len(text) - size + 1):
                piece = text[i:i + size]
                # whole-looking pieces only: 4+ letters, or two parts of 2+ letters ("s max"), so they don't
                # match text this list doesn't know about
                if not re.fullmatch(r"[a-z']{4,}|[a-z']{2,} [a-z']{2,}", piece):
                    continue
                if not any(piece in o for o in others):
                    best = piece
                    break
    return best


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    for flag in ("--account", "--character", "--main", "--pob"):
        ap.add_argument(flag, default="")
    ap.add_argument("--min", type=float, default=25, help="flag a mod that costs at least this %% of damage or EHP")
    ap.add_argument("--avoid", default="", help='map mods to always avoid, by name ("of Flames"), comma-separated')
    args = ap.parse_args()
    path = os.path.join(HERE, "settings.json")
    settings = json.load(open(path, encoding="utf-8")) if os.path.isfile(path) else {}
    pob = args.pob or settings.get("pobPath") or os.path.join(os.environ.get("APPDATA", ""), "Path of Building Community")
    extra = unmodelled(pob)
    argv = [sys.executable, "-I", os.path.join(HERE, "check.py"), "--lua", os.path.join(HERE, "maps.lua")]
    for flag in ("account", "character", "main", "pob"):
        if getattr(args, flag):
            argv += [f"--{flag}", getattr(args, flag)]
    done = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        sys.exit(done.stdout + done.stderr)
    d = json.load(open(os.path.join(HERE, "data", "maps.json"), encoding="utf-8"))
    f = d["facts"]
    pool = max(f["life"] + f["es"], 1)

    bad = []  # (severity %, name, lines, why)
    for m in d["mods"]:
        loss = max(-m["dps"], -m["ehp"])
        if m["name"] == "of Stasis" and f["manaCost"] > 0 and f["unreserved"] < f["manaCost"] * 6:
            bad.append((90, m["name"], m["lines"], f"no mana regeneration: {round(f['unreserved'])} unreserved mana is only {int(f['unreserved'] // f['manaCost'])} casts of your main skill"))
        elif m["noMana"]:
            bad.append((90, m["name"], m["lines"], "your main skill can no longer be cast"))
        elif loss >= args.min:
            what = f"damage {m['dps']:+.0f}%" if -m["dps"] >= -m["ehp"] else f"EHP {m['ehp']:+.0f}%"
            bad.append((loss, m["name"], m["lines"], what))
    # Reflect: a hit reflects up to about 18% of its damage; deadly once that is a big share of life + ES.
    for kind, hit in (("elemental", f["elementalHits"]), ("physical", f["physicalHits"])):
        reflected = hit * 0.18
        if reflected > pool * 0.3:
            bad.append((100 if reflected > pool else 60, kind + " reflect", [UNMODELLED[kind + " reflect"]],
                        f"your hits average {round(hit):,} {kind} damage; reflect would send back about {round(reflected):,} (you have {round(pool):,} life + ES)"))
    # mods the player knows kill them, often ones PoB can't simulate (burning ground): always first in the regex
    avoid = settings.get("mapsAvoid", []) + [n.strip() for n in args.avoid.split(",") if n.strip()]
    for name in {n.lower(): n for n in avoid}.values():
        lines = next((m["lines"] for m in d["mods"] if m["name"].lower() == name.lower()), None)
        lines = lines or [t for k, t in extra.items() if k.lower() == name.lower()]
        if not lines:
            print(f"Unknown map mod {name!r}: use the name Path of Building gives it, such as \"of Flames\" or \"Burning\".")
            continue
        bad = [b for b in bad if b[1].lower() != name.lower()] + [(200, name, lines, "on your always-avoid list")]
    if not bad:
        print("No map modifier costs this character a big share of damage or EHP. Every map is fair game.")
        return
    bad.sort(key=lambda b: -b[0])
    every = ([words(line) for m in d["mods"] for line in m["lines"]] + [words(t) for t in UNMODELLED.values()]
             + [words(t) for t in extra.values()] + [words(t) for t in OTHER_MAP_TEXT])
    print("MAP MODIFIERS TO AVOID (worst first)\n")
    pieces, regex_mods, left_out = [], [], []
    for severity, name, lines, why in bad:
        own = {words(line) for line in lines}
        piece = shortest_unique(lines, [o for o in every if o not in own])
        print(f"  - {' / '.join(lines).replace('%%', '%').replace('%d', '#')}  ({why})")
        if not piece:
            left_out.append(name)
            continue
        trial = pieces + [piece]
        if len('"!' + "|".join(trial) + '"') <= LIMIT:
            pieces, regex_mods = trial, regex_mods + [name]
        else:
            left_out.append(name)
    if pieces:
        body = "|".join(pieces)
        print("\nPaste into the search box of your map stash tab or the map device:")
        print(f'  Highlight maps that are SAFE to run:   "!{body}"')
        print(f'  Highlight maps to SKIP (or reroll):    "{body}"')
        print(f"  Covers: {', '.join(regex_mods)}")
    if left_out:
        print(f"  Didn't fit in the {LIMIT}-character search box: {', '.join(left_out)}. Check those by eye.")
    print("\nMeasured with your gear and Path of Building config; each modifier at its top tier, one at a time.")


if __name__ == "__main__":
    main()
