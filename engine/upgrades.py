"""Upgrade suggestions for a PoE1 character, with prices and buy links.

python -I upgrades.py [--slot SLOT] [--budget DIVINES] [--flasks on|off] [--account ..] [--character ..] [--main ..] [--pob ..]

Without --slot: free upgrades (passive swaps, masteries, gem quality/levels, support swaps) with gem prices.
With --slot (Helmet, Body Armour, Gloves, Boots, Belt, Amulet, Ring 1, Ring 2, Weapon 2): finds the stats that
matter for that slot, searches the trade site within the budget, tests every listing on the character in
Path of Building, and ranks them with a buy link per listing.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
UA = {"User-Agent": "poe-pob-upgrades/1.0", "Content-Type": "application/json"}
TRADE = "https://www.pathofexile.com/api/trade/"
CATEGORY = {"Helmet": "armour.helmet", "Body Armour": "armour.chest", "Gloves": "armour.gloves", "Boots": "armour.boots",
            "Weapon 2": "armour.shield", "Belt": "accessory.belt", "Amulet": "accessory.amulet",
            "Ring 1": "accessory.ring", "Ring 2": "accessory.ring"}
# Stats worth testing on gear: the PoB line ("#" = value) and its trade-site stat (a pseudo id, or the explicit text).
STATS = [
    ("+# to maximum Life", "pseudo.pseudo_total_life"),
    ("+# to maximum Energy Shield", "pseudo.pseudo_total_energy_shield"),
    ("#% increased maximum Life", None),
    ("+#% to Fire Resistance", "pseudo.pseudo_total_fire_resistance"),
    ("+#% to Cold Resistance", "pseudo.pseudo_total_cold_resistance"),
    ("+#% to Lightning Resistance", "pseudo.pseudo_total_lightning_resistance"),
    ("+#% to Chaos Resistance", "pseudo.pseudo_total_chaos_resistance"),
    ("+# to Strength", "pseudo.pseudo_total_strength"),
    ("+# to Dexterity", "pseudo.pseudo_total_dexterity"),
    ("+# to Intelligence", "pseudo.pseudo_total_intelligence"),
    ("+#% to Damage over Time Multiplier", None),
    ("+#% to Fire Damage over Time Multiplier", None),
    ("+#% to Cold Damage over Time Multiplier", None),
    ("+#% to Chaos Damage over Time Multiplier", None),
    ("+#% to Physical Damage over Time Multiplier", None),
    ("Gain #% of Physical Damage as Extra Fire Damage", None),
    ("#% increased Spell Damage", None),
    ("#% increased Elemental Damage", None),
    ("#% increased Fire Damage", None),
    ("#% increased Cold Damage", None),
    ("#% increased Lightning Damage", None),
    ("#% increased Cast Speed", None),
    ("#% increased Attack Speed", None),
    ("+#% to Global Critical Strike Multiplier", None),
    ("+# to Level of Socketed Gems", None),
    ("+# to Level of all Spell Skill Gems", None),
]


def call(url, body=None):
    for _ in range(5):
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers=UA)
            with urllib.request.urlopen(req, timeout=40) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                time.sleep(int(exc.headers.get("Retry-After", 60)) + 2)
                continue
            print(f"  (trade site said {exc.code}: {exc.read()[:150].decode(errors='replace')})")
            return None
        except OSError as exc:
            print(f"  (network error: {exc})")
            time.sleep(5)
    return None


def run_lua(base_args, script, offline, variables=()):
    argv = [sys.executable, "-I", os.path.join(HERE, "check.py"), *base_args]
    if script:
        argv += ["--lua", os.path.join(HERE, script)]
    if offline:
        argv.append("--offline")
    for v in variables:
        argv += ["--var", v]
    done = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        sys.exit(done.stdout + done.stderr)
    return done.stdout


def ninja(league):
    url = f"https://poe.ninja/poe1/api/economy/exchange/current/overview?league={urllib.parse.quote(league)}&type=Currency"
    try:
        j = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]}), timeout=30))
    except (OSError, ValueError):
        return {}
    names = {str(d["id"]): d.get("name") for d in j.get("items", [])}
    return {names.get(str(line["id"])): line.get("primaryValue") for line in j.get("lines", [])}


def search(league, query, n):
    """Cheapest n listings for a trade query: (search id, [listing json])."""
    r = call(TRADE + "search/" + urllib.parse.quote(league), {"query": query, "sort": {"price": "asc"}})
    if not r or not r.get("result"):
        return (r or {}).get("id"), []
    found = []
    for k in range(0, min(n, len(r["result"])), 10):
        time.sleep(1.5)
        got = call(TRADE + "fetch/" + ",".join(r["result"][k:k + 10]) + "?query=" + r["id"])
        found += [x for x in (got or {}).get("result", []) if x]
    return r["id"], found


def link(league, query, account):
    """A search filtered to one seller, so the link opens on that listing."""
    q = json.loads(json.dumps(query))
    q.setdefault("filters", {}).setdefault("trade_filters", {}).setdefault("filters", {})["account"] = {"input": account}
    time.sleep(5)
    r = call(TRADE + "search/" + urllib.parse.quote(league), {"query": q, "sort": {"price": "asc"}})
    return f"https://www.pathofexile.com/trade/search/{urllib.parse.quote(league)}/{r['id']}" if r else "(no link)"


def chaos(price, rates):
    rate = 1 if price["currency"] == "chaos" else rates.get({"divine": "Divine Orb", "exalted": "Exalted Orb"}.get(price["currency"], ""))
    return price["amount"] * rate if rate else None


def to_raw(item, anoint=None):
    """Trade listing JSON -> Path of Building item text."""
    def clean(mods):
        out = []
        for mod in mods:
            text = mod if isinstance(mod, str) else mod.get("description", "")
            out += [re.sub(r"\[([^\]|]*\|)?([^\]]*)\]", r"\2", part) for part in text.split("\n")]
        return out
    props = {p["name"]: p["values"][0][0] for p in item.get("properties", []) if p.get("values")}
    head = ["Rarity: RARE", item.get("name") or "Item", item.get("baseType", item["typeLine"])]
    head += [f"{k.replace(' Rating', '')}: {props[k]}" for k in ("Armour", "Evasion Rating", "Energy Shield") if k in props]
    imp = clean(item.get("enchantMods", [])) + clean(item.get("implicitMods", []))
    if anoint:
        imp = [m for m in imp if not m.startswith("Allocates")] + [anoint]
    ex = clean(item.get("fracturedMods", [])) + clean(item.get("explicitMods", [])) + clean(item.get("craftedMods", []))
    sockets, group = "", None
    for sock in item.get("sockets", []):
        sockets += ("" if group is None else "-" if sock["group"] == group else " ") + sock["sColour"]
        group = sock["group"]
    quality = re.sub(r"\D", "", props.get("Quality", "0")) or "0"
    lines = head + ([f"Sockets: {sockets}"] if sockets else []) + [f"Quality: {quality}", f"Implicits: {len(imp)}"] + imp + ex
    return "\n".join(lines + (["Corrupted"] if item.get("corrupted") else []))


def free(base_args, league, rates):
    run_lua(base_args, "upgrades.lua", offline=True)
    d = json.load(open(os.path.join(DATA, "upgrades.json"), encoding="utf-8"))
    pct = lambda r: f"damage {r['dps']:+.1f}%, EHP {r['ehp']:+.1f}%"
    print("FREE UPGRADES (gold respec or gem changes)\n")
    for key, title in (("unspent", "Unspent passive points"), ("tree", "Passive swaps (refund the listed points, take the new ones)"),
                       ("mastery", "Mastery changes")):
        if d.get(key):
            print(title + ":")
            for r in d[key]:
                print(f"  - {r['text']}: {pct(r)}")
            print()
    prism = rates.get("Gemcutter's Prism")
    gems = [(r, "support") for r in d.get("supports", [])[:3]] + [(r, "quality") for r in d.get("quality", [])[:4]]
    if d.get("levels"):
        print("Gem levels (level these up, or buy a higher-level copy):")
        for r in d["levels"]:
            print(f"  - {r['text']}: {pct(r)}" + ("  (would break an attribute requirement)" if r.get("breaks") else ""))
        print()
    if gems:
        print("Gem upgrades with prices:")
    for r, kind in gems:
        level = r.get("level", 20)
        name = r["gem"] + (" Support" if kind == "support" or r.get("support") else "")
        query = {"type": name, "status": {"option": "securable"},
                 "filters": {"misc_filters": {"filters": {"gem_level": {"min": level}, "quality": {"min": 20}, "corrupted": {"option": "false"}}},
                             "trade_filters": {"filters": {"price": {"option": "chaos_divine"}}}}}
        _, found = search(league, query, 1)
        time.sleep(5)
        label = (f"Swap {r['replaces']} for {r['gem']} {level}/20" if kind == "support"
                 else f"20% quality on {r['gem']} (now {r['from']}%)")
        extra = f"; or Gemcutter's Prisms about {round((20 - r['from']) * prism)}c" if kind == "quality" and prism else ""
        if found:
            p, acct = found[0]["listing"]["price"], found[0]["listing"]["account"]["name"]
            print(f"  - {label}: {pct(r)} | {p['amount']} {p['currency']} from {acct}{extra} | {link(league, query, acct)}")
        else:
            print(f"  - {label}: {pct(r)} | none listed{extra}")
    if not any(d.get(k) for k in ("unspent", "tree", "mastery", "levels", "supports", "quality")):
        print("No free upgrades found that keep your resistances, attributes and mana intact.")


def gear(base_args, league, rates, slot, budget_div):
    if slot not in CATEGORY:
        sys.exit(f"--slot must be one of: {', '.join(CATEGORY)}")
    divine = rates.get("Divine Orb") or 200
    budget = budget_div * divine
    json.dump([{"line": line} for line, _ in STATS], open(os.path.join(DATA, "gear_stats.json"), "w", encoding="utf-8"))
    run_lua(base_args, "gear.lua", offline=True, variables=["GEAR_MODE=weights", f"GEAR_SLOT={slot}"])
    w = json.load(open(os.path.join(DATA, "gear_weights.json"), encoding="utf-8"))
    if not w.get("current"):
        sys.exit(f"Nothing is equipped in {slot}.")
    ranked = sorted((s for s in w.get("stats", []) if s["gain"] > 0.003), key=lambda s: -s["gain"])[:3]
    print(f"GEAR: {slot}, budget {budget_div:g} div (about {round(budget)}c at {round(divine)}c per divine)\n")
    if not ranked:
        print("No stat this slot can roll would improve your damage or EHP noticeably.")
        return
    print("Stats that matter most here (a good roll of each, added to your current item):")
    for s in ranked:
        print(f"  - {s['line'].replace('#', str(s['value']))}: damage {s['dps']:+.1f}%, EHP {s['ehp']:+.1f}%")
    # the same text is listed as explicit, fractured, crafted...: search the normal (explicit) one
    stats = {s["text"]: s["id"] for g in call(TRADE + "data/stats")["result"] for s in g["entries"] if s["id"].startswith("explicit.")}
    ids = {line: tid or stats.get(line) for line, tid in STATS}
    group = [{"id": ids[s["line"]], "value": {"min": max(1, int(s["value"] * 0.6))}} for s in ranked if ids.get(s["line"])]
    stat_groups = [{"type": "count", "value": {"min": min(2, len(group))}, "filters": group}]
    keep = []
    ms = re.search(r"(\d+)% increased Movement Speed", w["current"])
    if slot == "Boots" and ms:
        keep.append({"id": "pseudo.pseudo_increased_movement_speed", "value": {"min": max(20, int(ms.group(1)) - 5)}})
    # require what the current item holds up, so results keep attribute requirements and resistance caps
    pseudo = {"Str": "strength", "Dex": "dexterity", "Int": "intelligence", "Fire": "fire_resistance",
              "Cold": "cold_resistance", "Lightning": "lightning_resistance", "Chaos": "chaos_resistance"}
    every = [s for g in call(TRADE + "data/stats")["result"] for s in g["entries"]]
    for k in w.get("key") or []:
        texts = {re.sub(r"\d+(\.\d+)?", "#", k["line"]), re.sub(r"[+-]?\d+(\.\d+)?", "#", k["line"])}
        kind = "implicit." if k["implicit"] else "explicit."
        sid_ = next((s["id"] for s in every if s["id"].startswith(kind) and s["text"] in texts), None)
        if sid_:
            keep.append({"id": sid_, "value": {}})
            print(f"Keeping \"{k['line']}\" (worth {round((2.718 ** k['loss'] - 1) * 100)}% of your score on its own)")
        else:
            print(f"Note: \"{k['line']}\" is worth a lot but can't be searched on trade; results may lack it")
    needs = w.get("needs") or {}
    for key, short in needs.items():
        keep.append({"id": f"pseudo.pseudo_total_{pseudo[key]}", "value": {"min": int(short) + 1}})
    if needs:
        print("Your current item is covering: " + ", ".join(f"{k} {int(v)}" for k, v in needs.items()) + " (required from listings)")
    if keep:
        stat_groups.append({"type": "and", "filters": keep})
    level = json.load(open(os.path.join(DATA, "items.json"), encoding="utf-8"))["character"]["level"]
    filters = {"type_filters": {"filters": {"category": {"option": CATEGORY[slot]}, "rarity": {"option": "nonunique"}}},
               "trade_filters": {"filters": {"price": {"max": round(budget)}}},
               "req_filters": {"filters": {"lvl": {"max": level}}}}
    if w.get("sockets") and CATEGORY[slot].startswith("armour"):
        sock = {"sockets": {"min": w["sockets"]}}
        if w.get("links", 0) >= 5:
            sock["links"] = {"min": w["links"]}
        filters["socket_filters"] = {"filters": sock}
    query = {"status": {"option": "securable"}, "stats": stat_groups, "filters": filters}
    sid, found = search(league, query, 30)
    if not found and stat_groups[0]["value"]["min"] > 1:
        print("Nothing had two of those stats in budget; searching for items with at least one.")
        stat_groups[0]["value"]["min"] = 1
        time.sleep(5)
        sid, found = search(league, query, 30)
    print(f"\nTrade search: https://www.pathofexile.com/trade/search/{urllib.parse.quote(league)}/{sid}" if sid else "")
    if not found:
        print("No instant-buyout listings matched within the budget.")
        return
    cands = [{"id": i, "raw": to_raw(x["item"], w.get("anoint") if slot == "Amulet" else None)} for i, x in enumerate(found)]
    json.dump(cands, open(os.path.join(DATA, "gear_candidates.json"), "w", encoding="utf-8"))
    run_lua(base_args, "gear.lua", offline=True, variables=["GEAR_MODE=eval", f"GEAR_SLOT={slot}"])
    res = json.load(open(os.path.join(DATA, "gear_eval.json"), encoding="utf-8")).get("results", [])
    good = sorted((r for r in res if not r.get("problem") and r["gain"] > 0.002), key=lambda r: -r["gain"])[:5]
    print(f"Tested {len(res)} listings on your character; {len(good)} beat your current {slot} without breaking anything.")
    if w.get("anoint") and slot == "Amulet":
        print(f"(Each was tested with your anoint, {w['anoint']}: re-anoint the new amulet to match.)")
    for r in good:
        x = found[r["id"]]
        p, acct = x["listing"]["price"], x["listing"]["account"]["name"]
        c = chaos(p, rates)
        name = (x["item"].get("name", "") + " " + x["item"]["typeLine"]).strip()
        print(f"  - {name}: damage {r['dps']:+.1f}%, EHP {r['ehp']:+.1f}% | {p['amount']} {p['currency']}"
              + (f" (~{round(c)}c)" if c and p["currency"] != "chaos" else "") + f" from {acct} | {link(league, query, acct)}")
    skipped = [r for r in res if r.get("problem")]
    if skipped:
        print(f"Skipped {len(skipped)} that would break something (most often: {max(set(r['problem'] for r in skipped), key=[r['problem'] for r in skipped].count)}).")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    for flag in ("--account", "--character", "--main", "--pob"):
        ap.add_argument(flag, default="")
    ap.add_argument("--flasks", choices=("on", "off"), default="on")
    ap.add_argument("--slot", default="")
    ap.add_argument("--budget", type=float, default=5, help="divines")
    args = ap.parse_args()
    base_args = ["--flasks", args.flasks]
    for flag in ("account", "character", "main", "pob"):
        if getattr(args, flag):
            base_args += [f"--{flag}", getattr(args, flag)]
    os.makedirs(DATA, exist_ok=True)
    run_lua(base_args, None, offline=False)  # one fresh download; every pass below reuses it
    league = json.load(open(os.path.join(DATA, "items.json"), encoding="utf-8"))["character"]["league"]
    rates = ninja(league)
    if args.slot:
        gear(base_args, league, rates, args.slot, args.budget)
    else:
        free(base_args, league, rates)


if __name__ == "__main__":
    main()
