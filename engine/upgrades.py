"""Upgrade suggestions for a PoE1 character, with prices and buy links.

python -I upgrades.py [--slot SLOT] [--budget DIVINES|CHAOSc] [--flasks on|off] [--account ..] [--character ..] [--main ..] [--pob ..]

Without --slot: free upgrades (passive swaps, masteries, gem quality/levels, support swaps) with gem prices.
With --slot (Helmet, Body Armour, Gloves, Boots, Belt, Amulet, Ring 1, Ring 2, Weapon 2): finds the stats that
matter for that slot, searches the trade site within the budget, tests every listing on the character in
Path of Building, and ranks them with a buy link per listing.
With --query (trade API query JSON; stat filters may give "text" instead of "id"): runs that search instead,
testing each listing in --slot when given, else listing the cheapest five with buy links.
With --plan "Helmet,Boots" (up to 4 slots): searches each, picks the best set within --budget and tests it together.
With --timeless all|NAME: ranks every seed of the timeless jewels for your allocated sockets (timeless.lua), searches
trade for the best seeds within --budget and tests each listing in its socket.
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


ready, stopped = 0.0, False  # when the next trade request may go; set once the site's limits are used up


def pause(headers):
    """Seconds to wait so the next request stays under the trade site's limits, from its response headers
    ("5:10:60,15:60:300" = hits:period:lockout rules; the -State header holds the hits so far)."""
    wait = 0
    for kind in ("Ip", "Account"):
        rules = headers.get(f"X-Rate-Limit-{kind}", "").split(",")
        state = headers.get(f"X-Rate-Limit-{kind}-State", "").split(",")
        for rule, now in zip(rules, state):
            try:
                limit, period = (int(x) for x in rule.split(":")[:2])
                hits = int(now.split(":")[0])
            except ValueError:
                continue
            if hits >= limit - 1:
                wait = max(wait, period)
    return wait


def call(url, body=None):
    global ready, stopped
    for _ in range(5):
        if stopped:
            return None
        time.sleep(max(0, ready - time.time()))
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers=UA)
            with urllib.request.urlopen(req, timeout=40) as resp:
                wait = pause(resp.headers)
                # going over locks this computer out of trade searches (in the browser too), so stop short of it
                if wait > 90:
                    stopped = True
                    print(f"  (stopping trade requests here: the site's limit for the next {wait} s is nearly used up)")
                ready = time.time() + wait
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                retry = exc.headers.get("Retry-After", "")
                wait = int(retry) if retry.isdigit() else 60
                if wait > 90:
                    stopped = True
                    print(f"  (the trade site is rate-limiting this computer for {wait} s; try again after that)")
                    return None
                time.sleep(wait + 2)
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
    """A search filtered to one seller, so the link opens on that listing. The search rides in the link (?q=), so
    making it costs no trade request and it never expires; only a query too long for a URL gets a stored search."""
    q = json.loads(json.dumps(query))
    q.setdefault("filters", {}).setdefault("trade_filters", {}).setdefault("filters", {})["account"] = {"input": account}
    body = {"query": q, "sort": {"price": "asc"}}
    url = (f"https://www.pathofexile.com/trade/search/{urllib.parse.quote(league)}"
           f"?q={urllib.parse.quote(json.dumps(body, separators=(',', ':')))}")
    if len(url) <= 8000:  # web servers commonly refuse longer URLs
        return url
    time.sleep(5)
    r = call(TRADE + "search/" + urllib.parse.quote(league), body)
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


def gear(base_args, league, rates, slot, budget_div, show=True):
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
    print(f"GEAR: {slot}, budget {budget_div:.3g} div (about {round(budget)}c at {round(divine)}c per divine)\n")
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
    if w.get("anoint") and slot == "Amulet":
        print(f"(Each listing is tested with your anoint, {w['anoint']}: re-anoint the new amulet to match.)")
    return test_listings(base_args, league, rates, slot, query, found, w.get("anoint") if slot == "Amulet" else None, show)


def test_listings(base_args, league, rates, slot, query, found, anoint=None, show=True):
    """Equip each listing in the slot in Path of Building and print the ones that beat the current item, with buy links.
    show=False prints the count only and returns the good ones (with listing, item text and query) for a plan."""
    cands = [{"id": i, "raw": to_raw(x["item"], anoint)} for i, x in enumerate(found)]
    json.dump(cands, open(os.path.join(DATA, "gear_candidates.json"), "w", encoding="utf-8"))
    run_lua(base_args, "gear.lua", offline=True, variables=["GEAR_MODE=eval", f"GEAR_SLOT={slot}"])
    res = json.load(open(os.path.join(DATA, "gear_eval.json"), encoding="utf-8")).get("results", [])
    good = sorted((r for r in res if not r.get("problem") and r["gain"] > 0.002), key=lambda r: -r["gain"])[:5]
    print(f"Tested {len(res)} listings on your character; {len(good)} beat your current {slot} without breaking anything.")
    if not show:
        return [dict(r, x=found[r["id"]], raw=cands[r["id"]]["raw"], query=query) for r in good]
    skipped = [r for r in res if r.get("problem")]
    if skipped:
        print(f"Skipped {len(skipped)} that would break something (most often: {max(set(r['problem'] for r in skipped), key=[r['problem'] for r in skipped].count)}).")
    if not good and skipped:
        # still show the best few, so a small fix elsewhere (1% chaos res on another item) can rescue one
        print("Best of those, with what each would break:")
        good = sorted(skipped, key=lambda r: -r["gain"])[:3]
    for r in good:
        print(listing_row(found[r["id"]], r, league, query, rates))


def listing_row(x, r, league, query, rates, note=""):
    """One tested listing: what it does on the character, its price, and a buy link that opens on that seller."""
    p, acct = x["listing"]["price"], x["listing"]["account"]["name"]
    c = chaos(p, rates)
    name = (x["item"].get("name", "") + " " + x["item"]["typeLine"]).strip()
    return (f"  - {name}{note}: damage {r['dps']:+.1f}%, EHP {r['ehp']:+.1f}%" + (f", breaks: {r['problem']}" if r.get("problem") else "")
            + f" | {p['amount']} {p['currency']}" + (f" (~{round(c)}c)" if c and p["currency"] != "chaos" else "")
            + f" from {acct} | {link(league, query, acct)}")


def plan(base_args, league, rates, slots, budget_div):
    """The best set of purchases across several slots within one budget, then tested together on the character."""
    budget = budget_div * (rates.get("Divine Orb") or 200)
    options = {}
    for slot in slots:
        print(f"\n===== {slot}")
        got = gear(base_args, league, rates, slot, budget_div, show=False) or []
        options[slot] = [(round(c), r) for r in got for c in [chaos(r["x"]["listing"]["price"], rates)] if c]
        time.sleep(5)
    # at most one listing per slot, total price within budget, largest summed gain (gains are log-scores, so they add)
    best = {0: (0.0, [])}  # chaos spent -> (gain, picks)
    for slot, opts in options.items():
        nxt = dict(best)
        for spent, (gain, picks) in best.items():
            for price, r in opts:
                k = spent + price
                if k <= budget and (k not in nxt or nxt[k][0] < gain + r["gain"]):
                    nxt[k] = (gain + r["gain"], picks + [(slot, price, r)])
        best = nxt
    spent, (gain, picks) = max(best.items(), key=lambda kv: kv[1][0])
    print(f"\nPLAN: {budget_div:.3g} div (about {round(budget)}c)")
    if not picks:
        print("No listing in these slots improves the character within the budget.")
        return
    lua = ['try("all of them together", function()']
    for slot, price, r in picks:
        lua.append(f'  equip("{slot}", [==[\n{r["raw"]}\n]==])')
    lua.append("end)")
    open(os.path.join(DATA, "plan.lua"), "w", encoding="utf-8").write("\n".join(lua))
    rows = run_lua(base_args, os.path.join("data", "plan.lua"), offline=True).split("(current build)", 1)[-1]
    for slot, price, r in picks:
        x = r["x"]
        name = (x["item"].get("name", "") + " " + x["item"]["typeLine"]).strip()
        acct = x["listing"]["account"]["name"]
        print(f"  - {slot}: {name}: damage {r['dps']:+.1f}%, EHP {r['ehp']:+.1f}% on its own | ~{price}c from {acct}"
              f" | {link(league, r['query'], acct)}")
    print(f"Total about {spent}c. Together on your character (current build first):\n(current build){rows.rstrip()}")


def norm(text):
    return re.sub(r"[+-]?\d+(\.\d+)?", "#", text).replace("+#", "#").lower().strip()


def resolve_stats(query):
    """Let a stat filter name its stat by text ({"text": "+# to maximum Life", "kind": "explicit"}) instead of a trade id."""
    wanted = [f for g in query.get("stats", []) for f in g.get("filters", []) if "text" in f and "id" not in f]
    if not wanted:
        return
    every = [s for g in (call(TRADE + "data/stats") or {}).get("result", []) for s in g["entries"]]
    for f in wanted:
        text, kind = norm(f.pop("text")), f.pop("kind", "explicit")
        hits = [s for s in every if norm(s["text"]) == text]
        pick = next((s for s in hits if s["id"].startswith(kind + ".")), None)
        if not pick:
            near = [s["text"] for s in every if s["id"].startswith(kind + ".") and all(w in norm(s["text"]) for w in sorted(text.split(), key=len)[-2:])][:6]
            sys.exit(f"No {kind} trade stat reads {text!r}." + (f" Close: {near}" if near else "")
                     + (f" It exists as: {sorted({s['id'].split('.')[0] for s in hits})}" if hits else ""))
        f["id"] = pick["id"]


def custom(base_args, league, rates, slot, query):
    """A trade query written for a goal: with a slot, every listing is tested on the character; without, the cheapest are listed."""
    query = {"status": {"option": "securable"}, **query}
    resolve_stats(query)
    sid, found = search(league, query, 30 if slot else 10)
    print(f"Trade search: https://www.pathofexile.com/trade/search/{urllib.parse.quote(league)}/{sid}" if sid
          else "The trade site rejected the query (see the message above).")
    if not found:
        print("No instant-buyout listings matched.")
        return
    if slot:
        test_listings(base_args, league, rates, slot, query, found)
        return
    print("Cheapest instant-buyout listings:")
    sellers = {}
    for x in found:  # one row per seller: the buy link opens on all of that seller's matching listings
        sellers.setdefault(x["listing"]["account"]["name"], x)
    for x in list(sellers.values())[:5]:
        it, p, acct = x["item"], x["listing"]["price"], x["listing"]["account"]["name"]
        props = {pr["name"]: pr["values"][0][0] for pr in it.get("properties", []) if pr.get("values")}
        about = ", ".join(f"{k} {props[k]}" for k in ("Level", "Quality") if k in props) + (" corrupted" if it.get("corrupted") else "")
        c = chaos(p, rates)
        print(f"  - {(it.get('name', '') + ' ' + it['typeLine']).strip()}" + (f" ({about.strip(', ')})" if about else "")
              + f": {p['amount']} {p['currency']}" + (f" (~{round(c)}c)" if c and p["currency"] != "chaos" else "")
              + f" from {acct} | {link(league, query, acct)}")


TIMELESS = ["Glorious Vanity", "Lethal Pride", "Brutal Restraint", "Militant Faith", "Elegant Hubris", "Heroic Tragedy"]


def timeless(base_args, league, rates, jewel, budget_div):
    """Timeless jewels: rank every seed for the allocated sockets in PoB, search trade for the best, test each listing."""
    want = [i + 1 for i, n in enumerate(TIMELESS) if jewel.lower() == "all" or n.lower().startswith(jewel.lower())]
    if not want:
        sys.exit(f"--timeless takes all or one of: {', '.join(TIMELESS)}")
    # a logged-out trade search takes at most 30 stat filters: 10 seeds, each under any of the 3 conquerors
    run_lua(base_args, "timeless.lua", offline=True, variables=[f"TL_TYPES={','.join(map(str, want))}", "TL_TOP=10"])
    d = json.load(open(os.path.join(DATA, "timeless.json"), encoding="utf-8"))
    budget = budget_div * (rates.get("Divine Orb") or 200)
    sockets = {s["id"]: s for s in d["sockets"]}
    if not sockets:
        sys.exit("No allocated jewel socket on the passive tree.")
    print(f"TIMELESS JEWELS: budget {budget_div:.3g} div (about {round(budget)}c). Your sockets:")
    for s in d["sockets"]:
        dmg, ehp = ((2.718281828 ** v - 1) * 100 for v in s["lost"])
        print(f"  - {s['label']}" + ("" if not s["jewel"] else f": taking the jewel out costs damage {dmg:+.1f}%, EHP {ehp:+.1f}%"
              + (" (PoB sees no value in it; check what it does before replacing it)" if abs(dmg) + abs(ehp) < 0.1 else "")))
    cands, plans = [], []
    for t in d["types"]:
        seeds = t["seeds"]
        if not seeds or seeds[0]["gain"] <= 0.002:  # no seed helps: save the trade searches
            plans.append((t, seeds, False, None, None, []))
            continue
        # when the best seeds all score the same (common for Militant Faith), any seed will do: search without seeds
        tie = len(seeds) > 1 and seeds[-1]["gain"] >= seeds[0]["gain"] - 1e-6
        query = {"status": {"option": "securable"}, "name": t["name"], "type": "Timeless Jewel", "stats": [],
                 "filters": {"trade_filters": {"filters": {"price": {"max": round(budget)}}}}}
        if not tie:
            query["stats"].append({"type": "count", "value": {"min": 1}, "filters": [
                {"id": k, "value": {"min": x["seed"], "max": x["seed"]}} for x in seeds for k in t["trade"]]})
        if t.get("require"):
            query["stats"].append({"type": "and", "filters": [{"text": t["require"], "kind": "explicit"}]})
        resolve_stats(query)
        sid, found = search(league, query, 10)
        best = {x["seed"]: x["socket"] for x in seeds}
        mine = []
        for x in found:
            raw = to_raw(x["item"]).replace("Rarity: RARE", "Rarity: UNIQUE", 1).replace("\nQuality:", "\nRadius: Large\nQuality:", 1)
            seed = next((n for n in map(int, re.findall(r"\d+", raw)) if n in best), None)
            socket = best.get(seed, seeds[0]["socket"] if tie else None)
            if socket is None:
                continue
            mine.append(len(cands))
            cands.append({"id": len(cands), "raw": raw, "slot": f"Jewel {socket}", "x": x, "socket": socket})
        plans.append((t, seeds, tie, query, sid, mine))
        time.sleep(2)
    res = {}
    if cands:
        json.dump([{k: c[k] for k in ("id", "raw", "slot")} for c in cands], open(os.path.join(DATA, "gear_candidates.json"), "w", encoding="utf-8"))
        run_lua(base_args, "gear.lua", offline=True, variables=["GEAR_MODE=eval", f"GEAR_SLOT={cands[0]['slot']}"])
        res = {r["id"]: r for r in json.load(open(os.path.join(DATA, "gear_eval.json"), encoding="utf-8")).get("results", [])}
    for t, seeds, tie, query, sid, mine in plans:
        print(f"\n===== {t['name']}")
        if query is None:
            print("No seed improves your build in these sockets." + (f" Best: damage {seeds[0]['dps']:+.1f}%, EHP {seeds[0]['ehp']:+.1f}%"
                  f" in {sockets[seeds[0]['socket']]['label']}." if seeds else ""))
            continue
        print("Best seeds for your passives (an estimate; the conqueror only matters for a keystone in radius):")
        for x in seeds[:3]:
            print(f"  - seed {x['seed']} in {sockets[x['socket']]['label']}: damage {x['dps']:+.1f}%, EHP {x['ehp']:+.1f}%")
            for c in x["changes"]:
                print(f"      {c}")
        if t.get("require"):
            print(f"Valued with \"{t['require']}\" on the jewel (it rolls two random devotion mods); the search requires it.")
        print(f"Trade search ({'any seed, they score the same' if tie else f'the best {len(seeds)} seeds'}): "
              + (f"https://www.pathofexile.com/trade/search/{urllib.parse.quote(league)}/{sid}" if sid
                 else "skipped, the trade site's limit is used up; try again in a few minutes" if stopped else "rejected by the trade site"))
        tested = [(res[i], cands[i]) for i in mine if i in res]
        good = sorted(((r, c) for r, c in tested if not r.get("problem") and r["gain"] > 0.002), key=lambda rc: -rc[0]["gain"])[:3]
        if not tested:
            print("No instant-buyout listing of these seeds within the budget.")
        elif not good:
            r, c = max(tested, key=lambda rc: rc[0]["gain"])
            print(f"Tested {len(tested)} listings; none beats what you have now. Closest: damage {r['dps']:+.1f}%, EHP {r['ehp']:+.1f}%"
                  + (f" (breaks: {r['problem']})" if r.get("problem") else "") + f" in {sockets[c['socket']]['label']}.")
        else:
            print(f"Tested {len(tested)} listings on your character; the best:")
            for r, c in good:
                print(listing_row(c["x"], r, league, query, rates, f" in {sockets[c['socket']]['label']}"))


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    for flag in ("--account", "--character", "--main", "--pob"):
        ap.add_argument(flag, default="")
    ap.add_argument("--flasks", choices=("on", "off"), default="on")
    ap.add_argument("--slot", default="")
    ap.add_argument("--budget", default="5", help='divines ("3"), or chaos with a c ("150c")')
    ap.add_argument("--query", default="", help="trade query JSON to run instead of the automatic search")
    ap.add_argument("--plan", default="", help="comma-separated slots (up to 4) to shop for together within --budget")
    ap.add_argument("--timeless", default="", help='"all" or a timeless jewel name: best seeds for your sockets, then listings')
    args = ap.parse_args()
    budget = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(c?)", args.budget.strip().lower())
    if not budget:
        sys.exit('--budget takes divines ("3") or chaos with a c ("150c")')
    planned = [s.strip() for s in args.plan.split(",") if s.strip()]
    if planned and (len(planned) > 4 or any(s not in CATEGORY for s in planned)):
        sys.exit(f"--plan takes up to 4 of: {', '.join(CATEGORY)}")
    try:
        query = json.loads(args.query) if args.query else None
    except ValueError as exc:
        sys.exit(f"--query is not valid JSON: {exc}")
    slots = list(CATEGORY) + ["Weapon 1"] + [f"Flask {i}" for i in range(1, 6)]
    if query and args.slot and args.slot not in slots:
        sys.exit(f"--slot must be one of: {', '.join(slots)}")
    base_args = ["--flasks", args.flasks]
    for flag in ("account", "character", "main", "pob"):
        if getattr(args, flag):
            base_args += [f"--{flag}", getattr(args, flag)]
    os.makedirs(DATA, exist_ok=True)
    run_lua(base_args, None, offline=False)  # one fresh download; every pass below reuses it
    league = json.load(open(os.path.join(DATA, "items.json"), encoding="utf-8"))["character"]["league"]
    rates = ninja(league)
    # a chaos budget becomes divines at today's rate; everything below works in divines
    budget = float(budget[1]) / ((rates.get("Divine Orb") or 200) if budget[2] else 1)
    if args.timeless:
        timeless(base_args, league, rates, args.timeless, budget)
    elif planned:
        plan(base_args, league, rates, planned, budget)
    elif query:
        custom(base_args, league, rates, args.slot, query)
    elif args.slot:
        gear(base_args, league, rates, args.slot, budget)
    else:
        free(base_args, league, rates)


if __name__ == "__main__":
    main()
