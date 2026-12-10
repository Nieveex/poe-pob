-- Runs inside headless PoB (see check.py): import the fetched character, apply settings, print a summary.
local dkjson = require("dkjson")
local function readf(path) local f = io.open(path, "r") if not f then return nil end local s = f:read("*a") f:close() return s end
local settings = dkjson.decode(readf(ENGINE .. "settings.json") or "{}") or {}
-- your character (or another one from a profile link, DATAPREFIX "other-"), unless a shared build's XML was given
local own = DATAPREFIX == ""
local items = BUILDXML == "" and dkjson.decode(readf(ENGINE .. "data/" .. DATAPREFIX .. "items.json"))
local passives = BUILDXML == "" and dkjson.decode(readf(ENGINE .. "data/" .. DATAPREFIX .. "passives.json"))

-- helpers, also for --lua scripts
function refresh() build.buildFlag = true runCallback("OnFrame") return build.calcsTab.mainOutput end
function snap(o) local t = {} for k, v in pairs(o or build.calcsTab.mainOutput) do if type(v) == "number" then t[k] = v end end return t end
function equip(slot, raw)
  local item = new("Item"):Item(raw)
  if not item.base then print_("could not parse item for " .. slot) return end
  item:NormaliseQuality() item:BuildModList()
  build.itemsTab:AddItem(item, true) build.itemsTab.slots[slot]:SetSelItemId(item.id) build.itemsTab:PopulateSlots()
  return item
end

if BUILDXML ~= "" then
  loadBuildFromXML(readf(BUILDXML), BUILDNAME ~= "" and BUILDNAME or "Shared build")
  build = mainObj.main.modes["BUILD"]
else
  mainObj.main:SetMode("BUILD", false, "Imported")
  runCallback("OnFrame")
  build = mainObj.main.modes["BUILD"]
  local function char(extra) local t = copyTable(items.character) for k, v in pairs(extra) do t[k] = v end return t end
  build.importTab:ImportPassiveTreeAndJewels(char({ passives = passives, jewels = passives.items }), true)
  build.importTab:ImportItemsAndSkills(char({ equipment = items.items, guardian = items.guardian }), true, true, false)
  runCallback("OnFrame")
end

-- your saved config and Wickerman pieces belong to your character only; a shared build keeps its own config
if own then
  for k, v in pairs(settings.config or {}) do build.configTab.input[k] = v end
  build.configTab:BuildModList()
end

-- Wickerman pieces are not in the public API: paste them (Ctrl+C in game) into wickerman.txt
local notes = {}
local wtxt = own and readf(ENGINE .. "wickerman.txt") or ""
wtxt = wtxt:gsub("\r", ""):gsub("\n#[^\n]*", ""):gsub("^#[^\n]*", "")
local slotOf = { viscera_head = "Head", viscera_body = "Body", viscera_arm = "Arm", viscera_leg = "Leg" }
for block in (wtxt .. "\n=====\n"):gmatch("(.-)\n=====+") do
  local raw = block:gsub("^%s+", ""):gsub("%s+$", "")
  if raw ~= "" then
    local item = new("Item"):Item(raw)
    local slot
    for tag in pairs(item.base and item.base.tags or {}) do slot = slot or slotOf[tag] end
    if slot then equip(slot, raw) notes[#notes + 1] = "Wickerman " .. slot .. ": " .. (item.name or "?")
    else notes[#notes + 1] = "Wickerman item not recognised: " .. raw:sub(1, 60):gsub("\n", " / ") end
  end
end

for i = 1, 5 do local s = build.itemsTab.slots["Flask " .. i] if s then s.active = (FLASKS == "on") end end

-- The account-name import sometimes puts a jewel on a socket id the tree does not have
-- (seen with the socket inside a medium cluster); move it to the allocated empty socket.
local orphans, empties = {}, {}
for nodeId, itemId in pairs(build.spec.jewels) do if itemId and itemId ~= 0 and not build.spec.nodes[nodeId] then orphans[#orphans + 1] = { nodeId, itemId } end end
for id, n in pairs(build.spec.allocNodes) do if n.type == "Socket" and (not build.spec.jewels[id] or build.spec.jewels[id] == 0) then empties[#empties + 1] = id end end
table.sort(empties)
for i, o in ipairs(orphans) do
  local e = empties[i]
  if e then build.spec.jewels[o[1]] = nil build.spec.jewels[e] = o[2] notes[#notes + 1] = "moved " .. build.itemsTab.items[o[2]].name .. " into " .. build.spec.nodes[e].dn
  else notes[#notes + 1] = "jewel " .. build.itemsTab.items[o[2]].name .. " has no socket in PoB (not counted)" end
end
build.spec:BuildAllDependsAndPaths() build.itemsTab:PopulateSlots()

-- Main skill: the one named in the options, else the socket group that deals the most damage.
local mainName
if MAINSKILL ~= "" then
  for i, g in ipairs(build.skillsTab.socketGroupList) do
    for _, gem in ipairs(g.gemList) do if gem.nameSpec == MAINSKILL then build.mainSocketGroup = i mainName = MAINSKILL end end
  end
  if not mainName then notes[#notes + 1] = "main skill " .. MAINSKILL .. " not found; picked the highest-damage skill" end
end
if not mainName and BUILDXML ~= "" then
  local g = build.skillsTab.socketGroupList[build.mainSocketGroup]  -- the author's own choice of main skill
  if g and g.displaySkillList and #g.displaySkillList > 0 then mainName = g.displaySkillList[1].activeEffect.grantedEffect.name end
end
if not mainName then
  local best, bestDps = build.mainSocketGroup, -1
  for i, g in ipairs(build.skillsTab.socketGroupList) do
    if g.enabled and g.displaySkillList and #g.displaySkillList > 0 then
      build.mainSocketGroup = i local dps = refresh().CombinedDPS or 0
      if dps > bestDps then best, bestDps = i, dps end
    end
  end
  build.mainSocketGroup = best
end
local o = snap(refresh())
local mg = build.skillsTab.socketGroupList[build.mainSocketGroup]
mainName = mainName or (mg and mg.displaySkillList and mg.displaySkillList[1] and mg.displaySkillList[1].activeEffect.grantedEffect.name) or "?"

local function f(n) return n >= 1e6 and string.format("%.2fM", n / 1e6) or n >= 1e3 and string.format("%.1fk", n / 1e3) or string.format("%d", n) end
local c = items and items.character or { name = BUILDNAME ~= "" and BUILDNAME or "Shared build", level = build.characterLevel or 0,
  class = build.spec.curAscendClassName ~= "None" and build.spec.curAscendClassName or build.spec.curClassName or "?", league = "-" }
local used = build.spec:CountAllocNodes()
print_(string.format("%s | level %d %s | %s league | %d passive points used", c.name, c.level, c.class, c.league, used))
print_(string.format("Main skill %s: combined DPS %s (ignite %s, hit %s) | flasks %s", mainName, f(o.CombinedDPS or 0), f(o.IgniteDPS or 0), f(o.TotalDPS or 0), FLASKS))
print_(string.format("EHP %s | life %d | ES %d | armour %d (phys reduction %d%%) | block %d%% / spell block %d%%",
  f(o.TotalEHP or 0), o.Life or 0, o.EnergyShield or 0, o.Armour or 0, o.PhysicalDamageReduction or 0, o.EffectiveBlockChance or 0, o.EffectiveSpellBlockChance or 0))
local res = {}
for _, e in ipairs({ "Fire", "Cold", "Lightning", "Chaos" }) do res[#res + 1] = string.format("%s %d%% (%+d)", e, o[e .. "Resist"] or 0, (o[e .. "ResistTotal"] or 0) - (o[e .. "Resist"] or 0)) end
print_("Resistances: " .. table.concat(res, ", "))
print_(string.format("Avoid ailments: freeze %d%%, ignite %d%%, chill %d%%, shock %d%%", o.FreezeAvoidChance or 0, o.IgniteAvoidChance or 0, o.ChillAvoidChance or 0, o.ShockAvoidChance or 0))
print_(string.format("Mana: %d total, %d unreserved, skill cost %d", o.Mana or 0, o.ManaUnreserved or 0, o.ManaCost or 0))
print_(string.format("Attributes: Str %d/%d, Dex %d/%d, Int %d/%d", o.Str or 0, o.ReqStr or 0, o.Dex or 0, o.ReqDex or 0, o.Int or 0, o.ReqInt or 0))
local warn = {}
for _, a in ipairs({ "Str", "Dex", "Int" }) do
  for _, r in ipairs(build.calcsTab.mainEnv.requirementsTable or {}) do
    if (r[a] or 0) > (o[a] or 0) then warn[#warn + 1] = string.format("%s %s needs %s %d", r.source or "?", r.sourceItem and r.sourceItem.name or (r.sourceGem and r.sourceGem.nameSpec) or "?", a, r[a]) end
  end
end
for _, e in ipairs({ "Fire", "Cold", "Lightning" }) do if (o[e .. "Resist"] or 0) < 75 then warn[#warn + 1] = e .. " resistance below 75%" end end
if (o.ManaUnreserved or 0) < (o.ManaCost or 0) + 20 then warn[#warn + 1] = "not enough unreserved mana for the main skill" end
print_("Warnings: " .. (#warn > 0 and table.concat(warn, "; ") or "none"))
for nodeId, itemId in pairs(build.spec.jewels) do
  local it = build.itemsTab.items[itemId]
  if it and build.spec.allocNodes[nodeId] then print_("Jewel: " .. it.name .. " in " .. build.spec.nodes[nodeId].dn) end
end
for _, g in ipairs(build.skillsTab.socketGroupList) do
  local n = {} for _, gem in ipairs(g.gemList) do if (gem.nameSpec or "") ~= "" then n[#n + 1] = string.format("%s %d/%d", gem.nameSpec, gem.level or 0, gem.quality or 0) end end
  if #n > 0 then print_(string.format("Gems [%s]: %s", g.slot or "-", table.concat(n, ", "))) end
end
for _, n in ipairs(notes) do print_("Note: " .. n) end

local xml = build:SaveDB("last")
local saved = ENGINE .. "data/" .. DATAPREFIX .. "last.xml"
if xml then local fh = io.open(saved, "w") fh:write(xml) fh:close() print_("Saved build: " .. saved) end
