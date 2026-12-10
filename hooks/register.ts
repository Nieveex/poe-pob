import type { Hook, PluginOptions, Register } from 'claude-code'

type Api = Parameters<Hook<'session.start'>>[0]

// Windows' "Python was not found" Store alias can come first on PATH as python; the py launcher isn't affected.
let pythonExe: Promise<string> | undefined
const python = ($: Api) =>
  (pythonExe ??= $.process.run(['py', '-V'], { timeoutMs: 15_000 }).then(r => (r.exitCode === 0 ? 'py' : 'python'), () => 'python'))

type CheckInput = { character?: string; account?: string; flasks?: string; lua?: string; code?: string; offline?: boolean; build?: string; game?: string }

const gameOf = (options: PluginOptions, input: { game?: string }) => (input.game ?? options.game) === 'poe2' ? 'poe2' : 'poe1'
// shortcut: upgrades and maps search PoE1 trade and PoE1 map mods; PoE2 needs trade2 stat ids and waystone mods first
const POE1_ONLY = 'This works for PoE1 characters only for now. For PoE2, pob_check (/poe-check poe2) checks the build and tests changes.'

// Runs engine/check.py (headless Path of Building) and returns its summary text.
async function check($: Api, options: PluginOptions, input: CheckInput): Promise<string> {
  const argv = [await python($), '-I', `${$.plugin.root}/engine/check.py`]
  const pick = (key: string, given?: string) => given || (typeof options[key] === 'string' ? (options[key] as string) : '')
  const flags: [string, string][] = [
    ['--account', pick('account', input.account)],
    ['--character', pick('character', input.character)],
    ['--main', pick('mainSkill')],
    ['--pob', pick('pobPath')],
    ['--game', gameOf(options, input)],
    ['--pob2', pick('pob2Path')],
  ]
  for (const [flag, value] of flags) if (value) argv.push(flag, value)
  if (input.flasks === 'on' || input.flasks === 'off') argv.push('--flasks', input.flasks)
  if (input.lua) argv.push('--lua', input.lua)
  // $.process.run refuses arguments containing newlines, so the code travels URL-encoded
  if (input.code) argv.push('--code', encodeURIComponent(input.code))
  if (input.offline) argv.push('--offline')
  if (input.build) argv.push('--build', input.build.trim().replace(/[\r\n]+/g, ''))
  const { exitCode, stdout, stderr } = await $.process.run(argv, { timeoutMs: 600_000 })

  return exitCode === 0 ? stdout.trim() : `pob_check failed (exit ${exitCode}):\n${stdout}\n${stderr}`.trim()
}

const SLOTS = ['Helmet', 'Body Armour', 'Gloves', 'Boots', 'Belt', 'Amulet', 'Ring 1', 'Ring 2', 'Weapon 2']
type UpgradeInput = CheckInput & { slot?: string; budget?: number; chaos?: number; query?: object; plan?: string[]; timeless?: string }

// Runs engine/upgrades.py: free upgrades without a slot, a priced trade search for one slot with it.
async function upgrades($: Api, options: PluginOptions, input: UpgradeInput): Promise<string> {
  if (gameOf(options, input) === 'poe2') return POE1_ONLY
  const argv = [await python($), '-I', `${$.plugin.root}/engine/upgrades.py`]
  const pick = (key: string, given?: string) => given || (typeof options[key] === 'string' ? (options[key] as string) : '')
  const flags: [string, string][] = [
    ['--account', pick('account', input.account)],
    ['--character', pick('character', input.character)],
    ['--main', pick('mainSkill')],
    ['--pob', pick('pobPath')],
    ['--slot', input.slot ?? ''],
    ['--budget', input.chaos ? `${input.chaos}c` : input.budget ? String(input.budget) : ''],
    ['--query', input.query ? JSON.stringify(input.query) : ''],
    ['--plan', (input.plan ?? []).join(',')],
    ['--timeless', input.timeless ?? ''],
  ]
  for (const [flag, value] of flags) if (value) argv.push(flag, value)
  if (input.flasks === 'on' || input.flasks === 'off') argv.push('--flasks', input.flasks)
  const { exitCode, stdout, stderr } = await $.process.run(argv, { timeoutMs: 600_000 })

  return exitCode === 0 ? stdout.trim() : `pob_upgrades failed (exit ${exitCode}):\n${stdout}\n${stderr}`.trim()
}

// Runs engine/maps.py: map mods this character should avoid, and a search regex for them.
async function maps($: Api, options: PluginOptions, input: CheckInput & { min?: number; avoid?: string }): Promise<string> {
  if (gameOf(options, input) === 'poe2') return POE1_ONLY
  const argv = [await python($), '-I', `${$.plugin.root}/engine/maps.py`]
  const pick = (key: string, given?: string) => given || (typeof options[key] === 'string' ? (options[key] as string) : '')
  const flags: [string, string][] = [
    ['--account', pick('account', input.account)],
    ['--character', pick('character', input.character)],
    ['--main', pick('mainSkill')],
    ['--pob', pick('pobPath')],
    ['--min', input.min ? String(input.min) : ''],
    ['--avoid', input.avoid ?? ''],
  ]
  for (const [flag, value] of flags) if (value) argv.push(flag, value)
  const { exitCode, stdout, stderr } = await $.process.run(argv, { timeoutMs: 300_000 })

  return exitCode === 0 ? stdout.trim() : `pob_maps failed (exit ${exitCode}):\n${stdout}\n${stderr}`.trim()
}

// "/poe-upgrades body armour 3" -> slot "Body Armour", budget 3 divines ("150c" = 150 chaos); no slot -> free upgrades.
// "/poe-upgrades plan helmet, boots 10" -> the best set for those slots within 10 divines.
function parseUpgradeArgs(args: string): UpgradeInput {
  const words = args.trim().split(/\s+/).filter(Boolean)
  const money = words[words.length - 1]?.match(/^(\d+(?:\.\d+)?)(c)?$/i)
  if (money) words.pop()
  const budget = money ? (money[2] ? { chaos: Number(money[1]) } : { budget: Number(money[1]) }) : {}
  const slotOf = (text: string) => {
    const asked = text.trim().toLowerCase().replace(/^ring$/, 'ring 1').replace(/^(shield|offhand)$/, 'weapon 2')
    return SLOTS.find(s => s.toLowerCase() === asked || s.toLowerCase().replace(' ', '') === asked.replace(' ', ''))
  }
  if (words[0]?.toLowerCase() === 'plan') {
    return { plan: words.slice(1).join(' ').split(',').map(slotOf).filter((s): s is string => !!s), ...budget }
  }
  if (words[0]?.toLowerCase() === 'timeless') {
    return { timeless: words.slice(1).join(' ') || 'all', ...budget }
  }

  return { slot: slotOf(words.join(' ')), ...budget }
}

export const register: Register = (on, options) => {
  on('session.start', async ($, e, next) => {
    const started = await next(e)
    await $.tool.register({
      name: 'pob_check',
      title: 'Path of Building check',
      description:
        'Imports the PoE1 character (set in the plugin options) from pathofexile.com into a headless Path of Building ' +
        '(the desktop install), applies the saved config and any Wickerman pieces pasted in engine/wickerman.txt, ' +
        'and returns DPS, EHP, life/ES, block, resistances, ailment avoidance, mana, attribute warnings, jewels and gems. ' +
        'Saves the build to engine/data/last.xml. To test changes, pass code: Lua run on the imported build with ' +
        'helpers try(label, fn) (measures and undoes), swap_gem, set_gem, config, find_config, equip, show, alloc, ' +
        'refund; the poe-build-lab skill explains them and how to turn a goal into tests. offline: true reuses the ' +
        'last download (faster for repeated tests). build: check another build instead (a pobb.in, poe.ninja, ' +
        'pastebin or other build-site link, a PoB export code, a pathofexile.com profile or poe.ninja character link, or ' +
        'a file holding one); code tests run on it too, and the user\'s own config and Wickerman pieces are not applied. ' +
        'game: "poe2" (or the plugin option) checks a PoE2 character instead: the newest build saved in Path of Building ' +
        '(PoE2), which imports the character with the player\'s own sign-in; the output says how old it is and, when ' +
        'there is none, how to import it there. Optional: character, account, flasks ("on"/"off"), lua (a file instead of code).',
      inputSchema: {
        type: 'object',
        properties: {
          character: { type: 'string', description: 'Character name; defaults to settings.json' },
          account: { type: 'string', description: 'Account name with #1234; defaults to settings.json' },
          flasks: { type: 'string', enum: ['on', 'off'], description: 'Count flasks as active (default on)' },
          code: { type: 'string', description: 'Lua run on the imported build, e.g. try("drop X", function() set_gem("X", false) end)' },
          build: { type: 'string', description: 'Another build to check: build-site link, PoB export code, profile link, or file path' },
          offline: { type: 'boolean', description: 'Reuse the last downloaded character instead of fetching it again' },
          lua: { type: 'string', description: 'Absolute path of an extra Lua file to run on the imported build' },
          game: { type: 'string', enum: ['poe1', 'poe2'], description: 'Which game\'s character to check; defaults to the plugin option' },
        },
      },
      isDeferred: false,
      runsCode: true,
      searchHint: 'path of building pob poe character dps ehp import',
    })
    await $.tool.register({
      name: 'pob_upgrades',
      title: 'Path of Building upgrades',
      description:
        'Finds upgrades for the PoE1 character (set in the plugin options), tested in a headless Path of Building. ' +
        'Without slot: free upgrades (passive point swaps that keep resistances, attributes and mana; mastery changes; ' +
        'gem quality and levels; support gem swaps for the main skill) with trade prices and buy links for gems. ' +
        'With slot: works out which stats matter for that slot and what the current item is holding up, searches ' +
        'pathofexile.com trade (instant buyout) within budget (divines, or chaos), tests every listing on the character and ranks ' +
        'them with a buy link each. With query (a pathofexile.com trade API query object; stat filters may use ' +
        '{"text": "+# to maximum Life", "kind": "explicit"} instead of an id): runs that search instead, testing each ' +
        'listing on the character when slot is given, else listing the cheapest with buy links (gems, uniques, flasks). ' +
        'With plan (up to 4 slots): searches each slot, picks the best set of listings within budget in total, ' +
        'tests them together on the character and links each. With timeless ("all" or a jewel name): ranks every seed ' +
        'of the timeless jewels for the allocated jewel sockets from Path of Building\'s own tables, shows what the best ' +
        'seeds change, searches trade for them within budget and tests each listing in its socket with a buy link. ' +
        'Takes 30-120 s per slot (timeless all: a few minutes). Prices are live and listings sell.',
      inputSchema: {
        type: 'object',
        properties: {
          slot: { type: 'string', enum: [...SLOTS, 'Weapon 1', 'Flask 1', 'Flask 2', 'Flask 3', 'Flask 4', 'Flask 5'], description: 'Gear slot to shop for or test listings in; omit for free upgrades' },
          query: { type: 'object', description: 'Trade API query ({type, name, stats, filters}); price filters go in filters.trade_filters' },
          plan: { type: 'array', items: { type: 'string', enum: SLOTS }, maxItems: 4, description: 'Slots to shop for together within budget' },
          timeless: { type: 'string', description: '"all" or one of Glorious Vanity, Lethal Pride, Brutal Restraint, Militant Faith, Elegant Hubris, Heroic Tragedy' },
          budget: { type: 'number', description: 'Budget in divines for a slot search (default 5)' },
          chaos: { type: 'number', description: 'Budget in chaos instead of divines, e.g. early in a league' },
          character: { type: 'string', description: 'Character name; defaults to the plugin options' },
          account: { type: 'string', description: 'Account name with #1234; defaults to the plugin options' },
          flasks: { type: 'string', enum: ['on', 'off'], description: 'Count flasks as active (default on)' },
        },
      },
      isDeferred: false,
      runsCode: true,
      searchHint: 'path of exile upgrades trade prices gear passive tree gems',
    })
    await $.tool.register({
      name: 'pob_maps',
      title: 'Path of Building map mods',
      description:
        'Finds the map modifiers the PoE1 character (set in the plugin options) should avoid: applies every map mod ' +
        'Path of Building models at top tier and measures the damage and EHP lost, adds rules for what PoB cannot ' +
        'simulate (elemental/physical reflect from the build\'s hit size, no regeneration vs mana), and returns an ' +
        'in-game search regex (50 characters) that highlights safe maps or maps to skip. Optional min = percent ' +
        'of damage or EHP a mod must cost to be flagged (default 25). avoid = map mods the player wants skipped ' +
        'whatever PoB says, by PoB\'s name ("of Flames" for burning ground), comma-separated; they go first in the regex ' +
        '(settings.json "mapsAvoid" keeps a permanent list).',
      inputSchema: {
        type: 'object',
        properties: {
          min: { type: 'number', description: 'Flag mods costing at least this % of damage or EHP (default 25)' },
          avoid: { type: 'string', description: 'Map mods to always avoid, by name, comma-separated, e.g. "of Flames, of Stasis"' },
          character: { type: 'string', description: 'Character name; defaults to the plugin options' },
          account: { type: 'string', description: 'Account name with #1234; defaults to the plugin options' },
        },
      },
      isDeferred: false,
      runsCode: true,
      searchHint: 'path of exile map mods regex avoid reflect',
    })
    await $.command.register({
      name: 'poe-maps',
      description: 'Map modifiers your PoE character should avoid, with a search regex to paste in game',
    })
    await $.command.register({
      name: 'poe-upgrades',
      description: 'Free upgrades, "/poe-upgrades amulet 5" to shop a slot with 5 divines (or "150c" for chaos), "/poe-upgrades plan helmet, boots 10", or "/poe-upgrades timeless 10"',
    })
    await $.command.register({
      name: 'poe-check',
      description: 'Import your PoE character into Path of Building and show DPS/EHP ("poe2" for your PoB2 build, "off" for flasks off)',
    })

    return started
  })

  on('tool.run', { tool: 'mcp__poe-pob__pob_check' }, async ($, e) => ({
    result: await check($, options, e as CheckInput),
  })).catch(() => ({ deny: 'poe-pob: the Path of Building check failed to run.' }))

  on('tool.run', { tool: 'mcp__poe-pob__pob_upgrades' }, async ($, e) => ({
    result: await upgrades($, options, e as UpgradeInput),
  })).catch(() => ({ deny: 'poe-pob: the upgrade search failed to run.' }))

  on('tool.run', { tool: 'mcp__poe-pob__pob_maps' }, async ($, e) => ({
    result: await maps($, options, e as CheckInput & { min?: number; avoid?: string }),
  })).catch(() => ({ deny: 'poe-pob: the map check failed to run.' }))

  on('command.run', { command: 'poe-maps' }, async ($, e) => {
    const min = Number(e.args.trim())

    return { text: await maps($, options, { min: min > 0 ? min : undefined }) }
  })

  on('command.run', { command: 'poe-upgrades' }, async ($, e) => ({
    text: await upgrades($, options, parseUpgradeArgs(e.args)),
  }))

  // "/poe-check", "/poe-check off", "/poe-check poe2 off": words in any order
  on('command.run', { command: 'poe-check' }, async ($, e) => {
    const words = e.args.toLowerCase().split(/\s+/)
    const game = words.find(w => w === 'poe1' || w === 'poe2')

    return { text: await check($, options, { flasks: words.includes('off') ? 'off' : 'on', game }) }
  })
}
