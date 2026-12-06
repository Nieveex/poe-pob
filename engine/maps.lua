-- Map modifiers, run after check.lua: apply each map mod Path of Building models (top tier, one at a time)
-- and measure what it does to damage and EHP. Writes data/maps.json for maps.py.
local dkjson = require("dkjson")
local B = snap(build.calcsTab.mainOutput)
local function num(o, k) return o[k] or 0 end
local function pct(o, k) return (math.max(num(o, k), 1) / math.max(num(B, k), 1) - 1) * 100 end
local out = { mods = {} }
for _, kind in ipairs({ { "MapPrefix1", data.mapMods.Prefix }, { "MapSuffix1", data.mapMods.Suffix } }) do
  for _, entry in ipairs(kind[2] or {}) do
    local name = entry.val
    local affix = data.mapMods.AffixData[name]
    if name ~= "NONE" and affix and affix.apply then
      build.configTab.input[kind[1]] = name
      build.configTab:BuildModList()
      local o = snap(refresh())
      out.mods[#out.mods + 1] = { name = name, lines = affix.tooltipLines or {}, dps = pct(o, "CombinedDPS"), ehp = pct(o, "TotalEHP"),
        noMana = num(o, "ManaUnreserved") < num(o, "ManaCost") and num(B, "ManaUnreserved") >= num(B, "ManaCost") }
      build.configTab.input[kind[1]] = nil
    end
  end
end
build.configTab:BuildModList()
local o = snap(refresh())
-- Facts for the mods Path of Building cannot simulate (reflect, no regeneration, curses).
local mg = build.skillsTab.socketGroupList[build.mainSocketGroup]
local curse = false
for _, g in ipairs(build.skillsTab.socketGroupList) do
  for _, s in ipairs(g.displaySkillList or {}) do
    if g.enabled and s.skillTypes and s.skillTypes[SkillType.Hex] then curse = true end
  end
end
out.facts = {
  dps = num(o, "CombinedDPS"), hitDps = num(o, "TotalDPS"), life = num(o, "Life"), es = num(o, "EnergyShield"),
  lifeRegen = num(o, "LifeRegenRecovery"), manaRegen = num(o, "ManaRegenRecovery"), manaCost = num(o, "ManaCost"),
  manaPerSecond = num(o, "ManaPerSecondCost"), unreserved = num(o, "ManaUnreserved"),
  elementalHits = (num(o, "FireHitAverage") + num(o, "ColdHitAverage") + num(o, "LightningHitAverage")),
  physicalHits = num(o, "PhysicalHitAverage"), averageHit = num(o, "AverageHit"), curse = curse,
}
local fh = io.open(ENGINE .. "data/maps.json", "w") fh:write(dkjson.encode(out)) fh:close()
print_("MAPS_JSON_WRITTEN")
