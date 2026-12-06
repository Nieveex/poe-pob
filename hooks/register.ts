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
    await $.command.register({
      name: 'poe-check',
      description: 'Import your PoE character into Path of Building and show DPS/EHP (add "off" to count flasks as off)',
    })

    return started
  })

  on('tool.run', { tool: 'mcp__poe-pob__pob_check' }, async ($, e) => ({
    result: await check($, options, e as CheckInput),
  })).catch(() => ({ deny: 'poe-pob: the Path of Building check failed to run.' }))

  on('command.run', { command: 'poe-check' }, async ($, e) => ({
    text: await check($, options, { flasks: e.args.trim() === 'off' ? 'off' : 'on' }),
  }))
}
