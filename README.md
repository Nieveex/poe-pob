# poe-pob

A Claude Code plugin that lets Claude check your Path of Exile 1 character in Path of Building (PoB) for you (PoE2 characters too, through Path of Building PoE2: see [Path of Exile 2](#path-of-exile-2)). It downloads your character from pathofexile.com, loads it into your own PoB install in the background (no PoB window), and reports your DPS, EHP, life and energy shield, block, resistances, ailment avoidance, mana and attribute warnings, plus your jewels and gems.

Use it by typing `/pob`, or by asking Claude things like "check my PoB" or "what's my DPS now?". Claude can also use it to test changes, such as different gems or passives, on a copy of your build.

## What you need

- **Windows**, with **Path of Building Community** installed (the normal installer puts it in `%APPDATA%\Path of Building Community`).
- **Python 3**, runnable as `py` or `python` from a terminal. The plugin tries `py` first, because Windows' Microsoft Store shortcut can take over `python`.
- For PoE1: your pathofexile.com profile's **Characters tab set to public** (Privacy Settings on the website).

## Install

At the prompt of a Claude Code terminal session:

```
/plugin install poe-pob --marketplace Nieveex/poe-pob
```

Answer `y` to add the marketplace, then pick a scope (Enter takes the first, your user scope).

From a shell (for example a terminal in VS Code, where `/plugin` may not be available in the chat panel):

```
claude plugin install poe-pob --marketplace Nieveex/poe-pob
```

In the Claude desktop app: click + next to the prompt box, then Plugins, Add marketplace with `Nieveex/poe-pob`, then Add plugin.

During install, a settings screen asks for:

| Setting | What to enter |
|---|---|
| PoE account name | Your account name **with its #1234 tag**, as shown on pathofexile.com |
| Character name | The character to check, exactly as spelled in game |
| Main skill (optional) | The skill to report DPS for, e.g. `Penance Brand`. Empty = your highest-damage skill |
| Path of Building folder (optional) | Only if PoB is not in `%APPDATA%\Path of Building Community` |
| Game | `poe1` (default), or `poe2` to check your Path of Building (PoE2) build |
| Path of Building (PoE2) folder (optional) | Only if the plugin doesn't find your PoB2 install by itself |

## Commands

| Command | What it does |
|---|---|
| `/pob` | Fresh import and check: DPS, EHP and defences, with flasks active |
| `/pob off` | The same with flasks off, for your numbers between flask uses |
| `/pob 2` | Your PoE2 build ([see below](#path-of-exile-2)); `/pob 1` for PoE1 |
| `/upg` | [Free upgrades](#upgrades-with-prices): passive swaps, masteries, gems |
| `/upg boots 3` | Shop one slot for 3 divines; `150c` means 150 chaos |
| `/upg plan helmet, boots 10` | The best set across up to 4 slots for 10 divines |
| `/upg tl 10` | Timeless jewels; `/upg tl lethal pride 10` for one kind |
| `/maps` | [Map mods to avoid](#map-modifiers-to-avoid), with a search regex; `/maps 35` for only the worst |
| `/poe` | Everything the plugin can do, then this list (`/pob help` shows the same) |

Slots: `helmet`, `body armour`, `gloves`, `boots`, `belt`, `amulet`, `ring1`, `ring2`, `shield`.

Or just ask Claude to check your build. For anything beyond a check, see [Ask Claude for a goal](#ask-claude-for-a-goal).

## Path of Exile 2

pathofexile.com shares PoE2 characters only with apps you sign in to, and only Path of Building (PoE2) has that sign-in. So PoB2 does the import and this plugin reads the result:

1. Install [Path of Building (PoE2)](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases).
2. In PoB2, open **Import/Export Build**, sign in with your Path of Exile account, pick your character and import it.
3. Save the build (**Ctrl+S**).
4. Run `/pob 2`, or set the Game option to `poe2`.

The plugin checks the newest build saved in PoB2 and says how old it is. When your gear or passives change, import and save in PoB2 again. Your login stays in PoB2; the plugin never sees it. Claude can try changes on a PoE2 build too, but its test helpers were written for PoE1, so some may not work yet. Priced upgrades and map mods are PoE1 only for now.

## Upgrades with prices

- `/upg`: **free upgrades**, each tested on your character in Path of Building:
  - passive point swaps (which points to refund, which to take)
  - unspent points
  - better mastery choices
  - gem quality and levels
  - support gem swaps for your main skill

  Gems come with their cheapest trade price and a buy link. Nothing is suggested that would break your attribute requirements, drop a capped resistance, or leave you without mana for your main skill.
- `/upg amulet 5`: **shop a gear slot** with a budget in divines. Early in a league, give the budget in chaos with a `c` instead: `/upg boots 150c` (this works for `plan` and `timeless` too). Slots: `helmet`, `body armour`, `gloves`, `boots`, `belt`, `amulet`, `ring1`, `ring2`, `shield`. Write rings as `ring1`/`ring2`: in `ring 2`, the 2 is read as the budget.

  The search runs in four steps:
  1. It works out which stats matter for that slot, and what your current item is holding up: attributes or resistances you'd lose, and any mod worth a lot on its own, such as an eldritch implicit or a socketed-gem support.
  2. It searches the trade site for instant-buyout listings that keep those.
  3. It tests every listing on your character.
  4. It ranks the ones that are actually better, each with a buy link to that exact listing.

  An amulet is tested with your current anoint, so plan to re-anoint.
- `/upg plan helmet, boots, amulet 10`: **shop several slots with one budget** (up to 4 slots). It searches each slot as above, then picks the set of listings that gains the most within 10 divines in total. It tests that set together on your character and gives a buy link for each piece.
- `/upg tl 10`: **find a Timeless Jewel** (Glorious Vanity, Lethal Pride, Brutal Restraint, Militant Faith, Elegant Hubris, Heroic Tragedy) for 10 divines. Add a name, such as `/upg tl lethal pride 10`, to search one kind only.

  1. It scores every seed of every kind for each of your allocated jewel sockets. It uses Path of Building's own seed tables and measures each change to your passives in radius on your character.
  2. It shows the best seeds and what they change, and what the jewel already in each socket is worth.
  3. It searches the trade site for the best seeds and tests each listing in its socket, with a buy link.

  For Militant Faith it also picks the devotion mod worth the most to you, such as Brand damage per 10 Devotion, and searches for jewels that have it.
- Claude can do the same through its `pob_upgrades` tool when you ask for upgrades.

Prices come from the live trade site and poe.ninja, so listings can sell before you click. Ask again for fresh ones. A slot search or free upgrades take about 30 seconds; a timeless search takes a few minutes.

The trade site allows about 30 searches per 5 minutes from one internet connection. Buy links don't count: the search is inside the link and only runs when you click it. Going over locks you out of trade searches for up to 30 minutes, in your browser too. The plugin slows down near the limit and stops before it, so a search can end early with "try again in a few minutes".

## Map modifiers to avoid

`/maps` lists the map modifiers that hurt your character the most, worst first, and gives you a search text to paste into your map stash tab or the map device:

- `"!..."` highlights maps that are **safe** to run.
- The same text without the `!` highlights maps to **skip or reroll**.

How it decides:
- **Modelled modifiers:** it applies every map modifier Path of Building models (at its top tier) and measures how much damage and EHP each one costs you.
- **Rules for what PoB can't simulate:**
  - **Reflect**, based on how hard your hits land compared with your life and energy shield.
  - **No regeneration**, based on how many casts your unreserved mana gives you.

By default it flags modifiers that cost at least 25% of your damage or EHP; `/maps 35` flags only the worse ones. The game's search box holds 50 characters, so if more modifiers are dangerous than fit, the worst go in and the rest are listed for you to check by eye.

Each search piece is checked against every map modifier in Path of Building's list, so it doesn't pick out the wrong ones. Still, test a new regex on a few maps you can read before trusting it fully.

**Modifiers you always want to skip:** some kill you even though PoB can't measure them, such as burning ground. Add them by PoB's name to `"mapsAvoid"` in `engine/settings.json`, for example `"mapsAvoid": ["of Flames"]`. Or ask Claude ("always avoid burning ground"). They go first in the search text.

## Ask Claude for a goal

The commands run the same checks every time. For anything else, tell Claude what you want in plain words. Some examples:
- "I keep dying to burning ground"
- "I run out of mana in fights"
- "Is Awakened Deadly Ailments worth it?"
- "Find me boots with burning ground immunity that keep my resistances"

The plugin includes a skill that teaches Claude to:

1. Work out what the goal depends on. For running out of mana, that's your free mana divided by your skill's cost.
2. Test every idea on a copy of your build in Path of Building, all in one go:
   - gem swaps
   - turning auras or heralds off
   - passives taken or refunded
   - items
   - Configuration options

   Each test shows damage, EHP, life, resistances and mana, and flags anything that would break your attributes, capped resistances or mana.
3. Search the trade site for anything worth buying, test listings on your character, and give a buy link for each.
4. Say which parts Path of Building can't simulate (ground effects, rare monster modifiers, reflect, league mechanics) and what the answer rests on instead.

Nothing changes on your character in game: every test runs on a copy.

Claude looks up how mechanics work on the PoE Wiki or PoEDB instead of going from memory.

**Other people's builds:** give Claude any of these:
- a pobb.in, poe.ninja, pastebin or other build link
- a PoB export code
- a pathofexile.com profile link

For example: "check this build: https://pobb.in/…", or "compare my character with this one". It loads the build into Path of Building the same way and can run the same tests on it. Your own settings and Wickerman pieces aren't applied to someone else's build.

## Wickerman pieces

The Wickerman league mechanic's pieces aren't in pathofexile.com's public character data, so PoB can't see them on its own. To include them, hover each piece in game, press **Ctrl+C**, and paste the text into the plugin's `engine/wickerman.txt`, with a line of `=====` between pieces. Or paste them into the chat and ask Claude to add them.

## Optional: Path of Building settings

To set PoB's Configuration-tab options (enemy shocked or ignited, charges, pantheon and so on) for every check, copy `engine/settings.example.json` to `engine/settings.json` and edit the `config` values. The keys are PoB's own config names.

## How it works

`engine/check.py` downloads your character from `pathofexile.com/character-window/get-items` and `get-passive-skills`, the same public endpoints PoB's own account-name import uses. It then runs your installed PoB's Lua code headlessly (`engine/headless.lua` stands in for PoB's window) and uses PoB's own import and calculation code. Because it uses your PoB install rather than a copy, results match your PoB version and follow its updates. Nothing is uploaded anywhere. For PoE2 it skips the download, runs your Path of Building (PoE2) install the same way, and loads the newest build saved in its `Documents\Path of Building (PoE2)\Builds` folder (or the build folder set in PoB2's options).

`engine/lab.lua` holds the test helpers Claude uses (`try`, `swap_gem`, `set_gem`, `config`, `equip`, `alloc`, `refund`), and `skills/poe-build-lab/SKILL.md` explains them and how to turn a goal into tests.

## License

MIT, see `LICENSE`. Path of Building Community is a separate project with its own license; this plugin only runs your installed copy of it.
