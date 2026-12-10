---
name: poe-build-lab
description: Use for any goal or question about the user's Path of Exile character (PoE1, or PoE2 through Path of Building PoE2) when the poe-pob tools are available, such as "I keep dying to X", "more damage", "I run out of mana", "is this gem/passive/item worth it", "what should I buy". Turns the goal into Path of Building experiments on the real build (pob_check with code), finds items on trade (pob_upgrades with query) and reports measured results with buy links.
---

# Solving build goals with Path of Building

The tools import the user's character into their own Path of Building (PoB) and measure changes on a copy. Nothing changes in game. Your job is the reasoning the scripted commands can't do:
1. Work out what the goal really depends on.
2. Pick candidate changes.
3. Measure them all.
4. Recommend the ones that hold up, with buy links for anything that costs currency.

**PoE2 characters:** with `game: "poe2"` (or the plugin's Game option set to poe2), `pob_check` reads the newest build the player saved in Path of Building (PoE2). PoE2 has no public character download, so PoB2 imports it with the player's own sign-in. Never ask for their login; if the output says the build is old or missing, pass on its import steps. `pob_upgrades` and `pob_maps` are PoE1 only. The `code` helpers were written for PoE1: if one fails on a PoE2 build, say so instead of guessing.

## Workflow

1. **Baseline:** call `pob_check` with no code. Read the summary: damage, EHP, life/ES, resistances, ailment avoidance, free mana vs skill cost, attribute warnings, and every gem with its slot.
2. **Translate the goal into numbers PoB computes.** Examples:
   - "Dying to burning ground" means a damage-over-time problem: life pool, life regeneration, fire res and max fire res.
   - "Mana rings drain me" means the mana buffer: free mana ÷ skill cost = casts in reserve.
   - "Too squishy" means EHP, life, armour or evasion, block and suppression, by damage type.
   - "Not enough damage" means `CombinedDPS`. Run `pob_upgrades` with no slot first for the scripted free wins.
3. **Brainstorm widely, then measure in one call.** Put every candidate in one `pob_check` call: `offline: true`, `code` with one `try(...)` per idea. Include the obvious costs too, such as dropping each aura or herald, so the trade-offs are visible.
4. **Buy:** for anything worth buying, call `pob_upgrades` with a `query`.
   - Gems, uniques and flasks: no slot. You get the cheapest listings with buy links.
   - Rare gear: add a `slot`. Every listing is tested on the character, and the best come back with buy links.
   - Several slots with one budget: `plan` (up to 4 slots). It picks the best set within the budget and tests the items together.
   - Timeless jewels: `timeless` ("all" or one jewel name). It ranks every seed for the allocated sockets, then tests real listings in their socket. Seed numbers it prints are estimates; only the tested listings are measured. Say what the socket's current jewel is worth before suggesting to replace it.
   - Every search counts against the trade site's limit (buy links don't: the search is in the URL) (about 30 searches per 5 minutes per IP, then a lockout that also blocks the user's browser). Don't run several trade-heavy calls back to back.
5. **Report:**
   - Lead with the recommendation and its measured cost and benefit.
   - Give a buy link for every item to buy.
   - Name what PoB can't simulate (below) and what your conclusion rests on instead.
   - Never present a guess as a PoB number.

**Check mechanics, don't recall them.** Before you state how a mechanic, modifier, unique or monster works, look it up on the PoE Wiki (poewiki.net) or PoEDB (poedb.tw) and cite the page, unless PoB has measured it. Game rules change between patches.

**Other people's builds:** pass `build` to `pob_check`. It takes:
- a link from a build site (pobb.in, poe.ninja, pastebin, maxroll and others)
- a PoB export code
- a pathofexile.com profile link or poe.ninja character link
- a file holding one of these

`code` tests work on it the same way. Use this to check a build someone shares or to compare it with the user's character: run both and compare the numbers.

## The `code` helpers

`code` runs as Lua after the import. Each `try` prints one row and returns all of PoB's numbers for that state. A row shows damage %, EHP %, life/ES, resistances, and free mana vs cost. If the change breaks attributes, a capped resistance or the mana for the main skill, the row ends with `BREAKS: ...`. Everything the helpers change inside `try` is undone afterwards. Outside `try`, changes stay for the rest of the script, so you can stack them.

| Helper | Does |
|---|---|
| `try(label, function() ... end)` | Measure the changes inside, print a row, undo them. Returns the output table. |
| `swap_gem(old, new, level, quality)` | Put `new` in `old`'s socket. Level defaults to its normal max, quality to 0. `swap_gem("X", "X", 21, 20)` changes a gem's level or quality. |
| `set_gem(name, false)` | Turn a gem off, e.g. to test dropping a herald or aura. `true` turns it back on. |
| `config(var, value)` | Set a PoB Configuration option, e.g. `config("conditionEnemyShocked", true)`. Map mods: `config("MapPrefix1", "Burning")`, `config("MapSuffix1", "of Exposure")`. |
| `find_config("text")` | List Configuration option names matching the text, with their current values. |
| `equip(slot, itemText)` | Wear an item, given as the text the game copies with Ctrl+C or PoB item text. Slots: Helmet, Body Armour, Gloves, Boots, Belt, Amulet, Ring 1, Ring 2, Weapon 1, Weapon 2, Flask 1-5. |
| `show(slot)` | Print the item in a slot. Use it to read its mods or to copy and edit it into a test item. |
| `alloc(name)` / `refund(name)` | Inside `try` only. Take a passive by name plus the path to it, or refund one plus everything hanging off it. The row shows the net point change. Masteries can't be chosen this way. |
| `print_(...)` | Print anything, such as `print_(o.IgniteDPS)`. |

Gem names are PoB's, without "Support". A wrong name fails with close matches.

Useful fields in the table `try` returns:
- **Damage:** `CombinedDPS`, `TotalDPS` (hits), `IgniteDPS`
- **Defence:** `TotalEHP`, `Life`, `EnergyShield`, `Armour`, `Evasion`, `PhysicalDamageReduction`, `EffectiveBlockChance`, `EffectiveSpellBlockChance`
- **Mana and regeneration:** `Mana`, `ManaUnreserved`, `ManaCost`, `ManaRegenRecovery`, `LifeRegenRecovery`
- **Resistances:** `FireResist` and `FireResistTotal` (the difference is overcap), same for Cold, Lightning, Chaos
- **Ailments:** `FreezeAvoidChance`, `ShockAvoidChance`, `IgniteAvoidChance`
- **Attributes:** `Str`/`ReqStr`, `Dex`/`ReqDex`, `Int`/`ReqInt`

```lua
try("Combustion -> Inspiration", function() swap_gem("Combustion", "Inspiration") end)
for _, g in ipairs({ "Herald of Ash", "Herald of Ice", "Herald of Thunder" }) do
  try("without " .. g, function() set_gem(g, false) end)
end
try("Divine Fury for Presage", function() alloc("Divine Fury") refund("Presage") end)
try("candidate boots", function() equip("Boots", [[Rarity: RARE
Test Boots
Precursor Greaves
+80 to maximum Life
+40% to Fire Resistance
30% increased Movement Speed]]) end)
local o = try("enemy shocked", function() config("conditionEnemyShocked", true) end)
print_("ignite share: " .. math.floor(100 * o.IgniteDPS / o.CombinedDPS) .. "%")
```

## Trade queries (`pob_upgrades` query)

The query is the trade site's own format. The league, instant-buyout status and the buy links are added for you.

**Gems:**

```json
{"type": "Inspiration Support", "filters": {"misc_filters": {"filters": {"gem_level": {"min": 20}, "quality": {"min": 20}, "corrupted": {"option": "false"}}}}}
```

**Uniques:** `{"name": "Cinderswallow Urn", "type": "Silver Flask"}`

**Rare gear:** a category plus stats, such as:

```json
{"stats": [{"type": "and", "filters": [{"text": "+# to maximum Life", "value": {"min": 70}}, {"text": "Unaffected by Burning Ground"}]}], "filters": {"type_filters": {"filters": {"category": {"option": "armour.boots"}}}, "trade_filters": {"filters": {"price": {"max": 400}}}}}
```

**Stat filters:**
- Give `text` as the mod reads, with `#` for numbers. Add `"kind": "implicit"` (or `crafted`, `enchant`, `fractured`) for anything other than an explicit mod.
- Pseudo totals are written as ids: `pseudo.pseudo_total_life`, `pseudo.pseudo_total_fire_resistance` (also cold, lightning, chaos) and `pseudo.pseudo_total_strength` (also dexterity, intelligence).
- Use a `{"type": "count", "value": {"min": 2}, "filters": [...]}` group for "at least two of these".

**Categories:** `armour.helmet`, `armour.chest`, `armour.gloves`, `armour.boots`, `armour.shield`, `accessory.amulet`, `accessory.ring`, `accessory.belt`, `jewel`, `flask`.

**Prices** are in chaos (`price.max`). Convert divines with the rate the gear search prints, or about 200c if unknown.

When a slot test reports that every listing breaks something, it still shows the best few with what each breaks. Check whether a small fix elsewhere covers it, for example 1% chaos res from a craft, before giving up on the item.

## What PoB can't simulate

Never claim a PoB number for any of these:
- Ground effects: burning, shocked, chilled, desecrated
- Rare-monster modifiers, such as Mana Siphoner's mana-draining rings and on-death effects
- Damage reflect
- League-mechanic monsters
- Movement and positioning, and flask uptime in real play

Reason about them from what PoB does measure:
- **Damage over time:** life pool and regeneration
- **Mana drains:** casts in reserve (free mana ÷ cost)
- **Reflect:** hit size against life + ES

Then say it's an estimate. The game wiki covers a mechanic's details.

For map modifiers, `pob_maps` already measures every one PoB models and builds the in-game search regex. For a map mod PoB can't simulate but the user says kills them, pass it in `avoid` by PoB's name. For example, "of Flames" is burning ground; `Data/ModMap.lua` in the PoB folder lists every name. It then goes first in the regex.
