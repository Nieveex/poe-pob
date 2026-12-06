# poe-pob

A Claude Code plugin that lets Claude check your Path of Exile 1 character in Path of Building (PoB) for you. It downloads your character from pathofexile.com, loads it into your own PoB install in the background (no PoB window), and reports your DPS, EHP, life and energy shield, block, resistances, ailment avoidance, mana and attribute warnings, plus your jewels and gems.

Use it by typing `/poe-check`, or by asking Claude things like "check my PoB" or "what's my DPS now?". Claude can also use it to test changes, such as different gems or passives, on a copy of your build.

## What you need

- **Windows**, with **Path of Building Community** installed (the normal installer puts it in `%APPDATA%\Path of Building Community`).
- **Python 3**, runnable as `python` from a terminal.
- Your pathofexile.com profile's **Characters tab set to public** (Privacy Settings on the website).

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

## Use

- `/poe-check`: fresh import and summary, counting your flasks as active.
- `/poe-check off`: the same with flasks off, to see your numbers between flask uses.
- Or just ask Claude to check your build. It has a `pob_check` tool it can call, which can also run extra Path of Building calculations on your build.

## Upgrades with prices

- `/poe-upgrades`: **free upgrades**, each tested on your character in Path of Building:
  - passive point swaps (which points to refund, which to take)
  - unspent points
  - better mastery choices
  - gem quality and levels
  - support gem swaps for your main skill

  Gems come with their cheapest trade price and a buy link. Nothing is suggested that would break your attribute requirements, drop a capped resistance, or leave you without mana for your main skill.
- `/poe-upgrades amulet 5`: **shop a gear slot** with a budget in divines. Slots: `helmet`, `body armour`, `gloves`, `boots`, `belt`, `amulet`, `ring1`, `ring2`, `shield`. Write rings as `ring1`/`ring2`: in `ring 2`, the 2 is read as the budget.

  The search runs in four steps:
  1. It works out which stats matter for that slot, and what your current item is holding up: attributes or resistances you'd lose, and any mod worth a lot on its own, such as an eldritch implicit or a socketed-gem support.
  2. It searches the trade site for instant-buyout listings that keep those.
  3. It tests every listing on your character.
  4. It ranks the ones that are actually better, each with a buy link to that exact listing.

  An amulet is tested with your current anoint, so plan to re-anoint.
- Claude can do the same through its `pob_upgrades` tool when you ask for upgrades.

Prices come from the live trade site and poe.ninja, so listings can sell before you click. Ask again for fresh ones. A slot search takes about 30 seconds; free upgrades take 1–2 minutes.

## Map modifiers to avoid

`/poe-maps` lists the map modifiers that hurt your character the most, worst first, and gives you a search text to paste into your map stash tab or the map device:

- `"!..."` highlights maps that are **safe** to run.
- The same text without the `!` highlights maps to **skip or reroll**.

How it decides:
- **Modelled modifiers:** it applies every map modifier Path of Building models (at its top tier) and measures how much damage and EHP each one costs you.
- **Rules for what PoB can't simulate:**
  - **Reflect**, based on how hard your hits land compared with your life and energy shield.
  - **No regeneration**, based on how many casts your unreserved mana gives you.

By default it flags modifiers that cost at least 25% of your damage or EHP; `/poe-maps 35` flags only the worse ones. The game's search box holds 50 characters, so if more modifiers are dangerous than fit, the worst go in and the rest are listed for you to check by eye. The search pieces are matched against the map text the plugin knows about. Test a new regex on a few maps you can read before trusting it fully.

## Wickerman pieces

The Wickerman league mechanic's pieces aren't in pathofexile.com's public character data, so PoB can't see them on its own. To include them, hover each piece in game, press **Ctrl+C**, and paste the text into the plugin's `engine/wickerman.txt`, with a line of `=====` between pieces. Or paste them into the chat and ask Claude to add them.

## Optional: Path of Building settings

To set PoB's Configuration-tab options (enemy shocked or ignited, charges, pantheon and so on) for every check, copy `engine/settings.example.json` to `engine/settings.json` and edit the `config` values. The keys are PoB's own config names.

## How it works

`engine/check.py` downloads your character from `pathofexile.com/character-window/get-items` and `get-passive-skills`, the same public endpoints PoB's own account-name import uses. It then runs your installed PoB's Lua code headlessly (`engine/headless.lua` stands in for PoB's window) and uses PoB's own import and calculation code. Because it uses your PoB install rather than a copy, results match your PoB version and follow its updates. Nothing is uploaded anywhere.

## License

MIT, see `LICENSE`. Path of Building Community is a separate project with its own license; this plugin only runs your installed copy of it.
