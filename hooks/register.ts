import type { Hook, PluginOptions, Register } from 'claude-code'

type Api = Parameters<Hook<'session.start'>>[0]
type CheckInput = { character?: string; account?: string; flasks?: string; lua?: string }

// Runs engine/check.py (headless Path of Building) and returns its summary text.
async function check($: Api, options: PluginOptions, input: CheckInput): Promise<string> {
  const argv = ['python', '-I', `${$.plugin.root}/engine/check.py`]
  const pick = (key: string, given?: string) => given || (typeof options[key] === 'string' ? (options[key] as string) : '')
  const flags: [string, string][] = [
    ['--account', pick('account', input.account)],
    ['--character', pick('character', input.character)],
    ['--main', pick('mainSkill')],
    ['--pob', pick('pobPath')],
  ]
  for (const [flag, value] of flags) if (value) argv.push(flag, value)
  if (input.flasks === 'on' || input.flasks === 'off') argv.push('--flasks', input.flasks)
  if (input.lua) argv.push('--lua', input.lua)
  const { exitCode, stdout, stderr } = await $.process.run(argv, { timeoutMs: 600_000 })

  return exitCode === 0 ? stdout.trim() : `pob_check failed (exit ${exitCode}):\n${stdout}\n${stderr}`.trim()
}

const SLOTS = ['Helmet', 'Body Armour', 'Gloves', 'Boots', 'Belt', 'Amulet', 'Ring 1', 'Ring 2', 'Weapon 2']
type UpgradeInput = CheckInput & { slot?: string; budget?: number }

// Runs engine/upgrades.py: free upgrades without a slot, a priced trade search for one slot with it.
async function upgrades($: Api, options: PluginOptions, input: UpgradeInput): Promise<string> {
  const argv = ['python', '-I', `${$.plugin.root}/engine/upgrades.py`]
  const pick = (key: string, given?: string) => given || (typeof options[key] === 'string' ? (options[key] as string) : '')
  const flags: [string, string][] = [
    ['--account', pick('account', input.account)],
    ['--character', pick('character', input.character)],
    ['--main', pick('mainSkill')],
    ['--pob', pick('pobPath')],
    ['--slot', input.slot ?? ''],
    ['--budget', input.budget ? String(input.budget) : ''],
  ]
  for (const [flag, value] of flags) if (value) argv.push(flag, value)
  if (input.flasks === 'on' || input.flasks === 'off') argv.push('--flasks', input.flasks)
  const { exitCode, stdout, stderr } = await $.process.run(argv, { timeoutMs: 600_000 })

  return exitCode === 0 ? stdout.trim() : `pob_upgrades failed (exit ${exitCode}):\n${stdout}\n${stderr}`.trim()
}

// Runs engine/maps.py: map mods this character should avoid, and a search regex for them.
async function maps($: Api, options: PluginOptions, input: CheckInput & { min?: number }): Promise<string> {
  const argv = ['python', '-I', `${$.plugin.root}/engine/maps.py`]
  const pick = (key: string, given?: string) => given || (typeof options[key] === 'string' ? (options[key] as string) : '')
  const flags: [string, string][] = [
    ['--account', pick('account', input.account)],
    ['--character', pick('character', input.character)],
    ['--main', pick('mainSkill')],
    ['--pob', pick('pobPath')],
    ['--min', input.min ? String(input.min) : ''],
  ]
  for (const [flag, value] of flags) if (value) argv.push(flag, value)
  const { exitCode, stdout, stderr } = await $.process.run(argv, { timeoutMs: 300_000 })

  return exitCode === 0 ? stdout.trim() : `pob_maps failed (exit ${exitCode}):\n${stdout}\n${stderr}`.trim()
}

// "/poe-upgrades body armour 3" -> slot "Body Armour", budget 3 divines; no slot -> free upgrades.
function parseUpgradeArgs(args: string): UpgradeInput {
  const words = args.trim().split(/\s+/).filter(Boolean)
  const last = words[words.length - 1]
  const budget = last && !Number.isNaN(Number(last)) ? Number(words.pop()) : undefined
  const asked = words.join(' ').toLowerCase().replace(/^ring$/, 'ring 1').replace(/^(shield|offhand)$/, 'weapon 2')
  const slot = SLOTS.find(s => s.toLowerCase() === asked || s.toLowerCase().replace(' ', '') === asked.replace(' ', ''))

  return { slot, budget }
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
        'Saves the build to engine/data/last.xml. Optional: character, account, flasks ("on"/"off"), and lua = ' +
        'absolute path of a Lua file run afterwards with the build loaded (globals build, refresh, snap, equip, print_).',
      inputSchema: {
        type: 'object',
        properties: {
          character: { type: 'string', description: 'Character name; defaults to settings.json' },
          account: { type: 'string', description: 'Account name with #1234; defaults to settings.json' },
          flasks: { type: 'string', enum: ['on', 'off'], description: 'Count flasks as active (default on)' },
          lua: { type: 'string', description: 'Absolute path of an extra Lua file to run on the imported build' },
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
        'pathofexile.com trade (instant buyout) within budget divines, tests every listing on the character and ranks ' +
        'them with a buy link each. Takes 30-120 s. Prices are live and listings sell.',
      inputSchema: {
        type: 'object',
        properties: {
          slot: { type: 'string', enum: SLOTS, description: 'Gear slot to shop for; omit for free upgrades' },
          budget: { type: 'number', description: 'Budget in divines for a slot search (default 5)' },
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
        'of damage or EHP a mod must cost to be flagged (default 25).',
      inputSchema: {
        type: 'object',
        properties: {
          min: { type: 'number', description: 'Flag mods costing at least this % of damage or EHP (default 25)' },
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
      description: 'Free upgrades for your PoE character, or "/poe-upgrades amulet 5" to shop a slot with 5 divines',
    })
    await $.command.register({
      name: 'poe-check',
      description: 'Import your PoE character into Path of Building and show DPS/EHP (add "off" to count flasks as off)',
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
    result: await maps($, options, e as CheckInput & { min?: number }),
  })).catch(() => ({ deny: 'poe-pob: the map check failed to run.' }))

  on('command.run', { command: 'poe-maps' }, async ($, e) => {
    const min = Number(e.args.trim())

    return { text: await maps($, options, { min: min > 0 ? min : undefined }) }
  })

  on('command.run', { command: 'poe-upgrades' }, async ($, e) => ({
    text: await upgrades($, options, parseUpgradeArgs(e.args)),
  }))

  on('command.run', { command: 'poe-check' }, async ($, e) => ({
    text: await check($, options, { flasks: e.args.trim() === 'off' ? 'off' : 'on' }),
  }))
}
