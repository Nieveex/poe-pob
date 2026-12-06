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

## Wickerman pieces

The Wickerman league mechanic's pieces aren't in pathofexile.com's public character data, so PoB can't see them on its own. To include them, hover each piece in game, press **Ctrl+C**, and paste the text into the plugin's `engine/wickerman.txt`, with a line of `=====` between pieces. Or paste them into the chat and ask Claude to add them.

## Optional: Path of Building settings

To set PoB's Configuration-tab options (enemy shocked or ignited, charges, pantheon and so on) for every check, copy `engine/settings.example.json` to `engine/settings.json` and edit the `config` values. The keys are PoB's own config names.

## How it works

`engine/check.py` downloads your character from `pathofexile.com/character-window/get-items` and `get-passive-skills`, the same public endpoints PoB's own account-name import uses. It then runs your installed PoB's Lua code headlessly (`engine/headless.lua` stands in for PoB's window) and uses PoB's own import and calculation code. Because it uses your PoB install rather than a copy, results match your PoB version and follow its updates. Nothing is uploaded anywhere.

## License

MIT, see `LICENSE`. Path of Building Community is a separate project with its own license; this plugin only runs your installed copy of it.
