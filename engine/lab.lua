-- Experiment helpers for --lua / --code scripts, loaded after check.lua (globals build, refresh, snap, equip, print_).
-- try(label, fn) runs fn, measures the build against the imported one, prints a row and undoes every change
-- the helpers below made inside it. Outside try, helper changes stay for the rest of the script (to stack tests).
local base = snap(refresh())
local undo, tree, printedBase

local function later(f) if undo then undo[#undo + 1] = f end end
local function low(s) return (s or ""):lower() end
local function fail(msg) error(msg, 0) end  -- level 0: the message alone, without a lab.lua line number

local function find_gem(name)
  local want = low(name):gsub(" support$", "")
  for _, g in ipairs(build.skillsTab.socketGroupList) do
    for _, gem in ipairs(g.gemList) do if low(gem.nameSpec) == want then return gem, g end end
  end
  fail("no gem named \"" .. name .. "\" in the build (see the Gems lines of the summary)")
end

local function gem_data(name)
  local want, near = low(name):gsub(" support$", ""), {}
  for _, gd in pairs(data.gems) do
    if low(gd.name) == want then return gd end
    if #near < 6 and low(gd.name):find(want:match("^%S+") or want, 1, true) then near[#near + 1] = gd.name end
  end
  fail("Path of Building has no gem named \"" .. name .. "\"" .. (#near > 0 and "; close: " .. table.concat(near, ", ") or ""))
end

-- Turn a gem in the build off (false) or on (true), e.g. to test dropping an aura or herald.
function set_gem(name, on)
  local gem, g = find_gem(name)
  local was = gem.enabled
  gem.enabled = on and true or false
  build.skillsTab:ProcessSocketGroup(g)
  later(function() gem.enabled = was build.skillsTab:ProcessSocketGroup(g) end)
end

-- Replace a gem with another in the same socket. Also changes level/quality: swap_gem("X", "X", 21, 20).
-- level defaults to the new gem's normal max level (20, or 5 for awakened), quality to 0.
function swap_gem(old, new, level, quality)
  local gem, g = find_gem(old)
  local gd = gem_data(new)
  local was = { gem.nameSpec, gem.level, gem.quality }
  gem.nameSpec, gem.gemId, gem.skillId, gem.gemData = gd.name, nil, nil, nil
  gem.level, gem.quality = level or gd.naturalMaxLevel or 20, quality or 0
  build.skillsTab:ProcessSocketGroup(g)
  later(function()
    gem.nameSpec, gem.gemId, gem.skillId, gem.gemData, gem.level, gem.quality = was[1], nil, nil, nil, was[2], was[3]
    build.skillsTab:ProcessSocketGroup(g)
  end)
end

-- Set a Configuration-tab option by its PoB variable name (find_config lists them), e.g. config("enemyIsShocked", true)
-- or a map mod: config("MapPrefix1", "Burning").
function config(key, value)
  local was = build.configTab.input[key]
  build.configTab.input[key] = value
  build.configTab:BuildModList()
  later(function() build.configTab.input[key] = was build.configTab:BuildModList() end)
end

function find_config(text)
  for _, opt in ipairs(LoadModule("Modules/ConfigOptions")) do
    if opt.var and (low(opt.label):find(low(text), 1, true) or low(opt.var):find(low(text), 1, true)) then
      print_(string.format("config %-32s %s (now %s)", opt.var, (opt.label or ""):gsub("%^x%x%x%x%x%x%x", ""):gsub("%^%d", ""), tostring(build.configTab.input[opt.var])))
    end
  end
end

-- equip(slot, itemText) from check.lua, made undoable. Item text as copied in game (Ctrl+C) or PoB item text.
local plainEquip = equip
function equip(slot, raw)
  local s = build.itemsTab.slots[slot]
  if not s then fail("no item slot \"" .. slot .. "\" (Helmet, Body Armour, Gloves, Boots, Belt, Amulet, Ring 1, Ring 2, Weapon 1, Weapon 2, Flask 1-5)") end
  local was = s.selItemId
  local item = plainEquip(slot, raw)
  later(function() s:SetSelItemId(was or 0) build.itemsTab:PopulateSlots() end)
  return item
end

-- Print the item in a slot, to read its mods or edit them into a test item.
function show(slot)
  local s = build.itemsTab.slots[slot]
  local it = s and build.itemsTab.items[s.selItemId]
  print_(it and ("[" .. slot .. "]\n" .. it.raw:gsub("Unique ID: %x+\n", "")) or ("[" .. slot .. "] empty"))
end

-- Passive tree, inside try only: alloc takes a node by name (or id) plus the path to it; refund removes an
-- allocated node and everything that hangs off it. Masteries are not chosen here.
local function nodes_named(name)
  local out = {}
  for id, n in pairs(build.spec.nodes) do if id == name or low(n.dn) == low(name) then out[#out + 1] = n end end
  if #out == 0 then fail("no passive named \"" .. tostring(name) .. "\"") end
  return out
end
function alloc(name)
  if not tree then fail("alloc only works inside try()") end
  local best
  for _, n in ipairs(nodes_named(name)) do
    if not n.alloc and n.path and (not best or #n.path < #best.path) then best = n end
  end
  if not best then fail("\"" .. tostring(name) .. "\" is already allocated or can't be reached") end
  for _, p in ipairs(best.path) do if not tree.add[p] then tree.add[p] = true tree.points = tree.points + 1 end end
end
function refund(name)
  if not tree then fail("refund only works inside try()") end
  for _, n in ipairs(nodes_named(name)) do
    if n.alloc then
      for _, d in ipairs(n.depends or { n }) do if not tree.remove[d] then tree.remove[d] = true tree.points = tree.points - 1 end end
      return
    end
  end
  fail("\"" .. tostring(name) .. "\" is not allocated")
end

local function pct(o, k) return ((o[k] or 0) / math.max(base[k] or 0, 1) - 1) * 100 end
local function problems(o)
  local p = {}
  for _, a in ipairs({ "Str", "Dex", "Int" }) do
    if (o[a] or 0) < (o["Req" .. a] or 0) and (base[a] or 0) >= (base["Req" .. a] or 0) then p[#p + 1] = a .. " too low for gear/gems" end
  end
  for _, e in ipairs({ "Fire", "Cold", "Lightning", "Chaos" }) do
    if (o[e .. "Resist"] or 0) < math.min(base[e .. "Resist"] or 0, 75) then p[#p + 1] = e .. " res " .. (o[e .. "Resist"] or 0) .. "%" end
  end
  if (o.ManaUnreserved or 0) < (o.ManaCost or 0) then p[#p + 1] = "can't afford the main skill's mana cost" end
  return p
end
local function row(label, o)
  print_(string.format("%-34s damage %+6.1f%% | EHP %+6.1f%% | life %d ES %d | res %d/%d/%d/%d | mana free %d, cost %d%s",
    label, pct(o, "CombinedDPS"), pct(o, "TotalEHP"), o.Life or 0, o.EnergyShield or 0, o.FireResist or 0, o.ColdResist or 0,
    o.LightningResist or 0, o.ChaosResist or 0, o.ManaUnreserved or 0, o.ManaCost or 0,
    #problems(o) > 0 and " | BREAKS: " .. table.concat(problems(o), ", ") or ""))
end

-- Measure fn's changes, print one row, undo them, and return the measured output (all PoB stats, e.g. o.IgniteDPS).
function try(label, fn)
  if not printedBase then printedBase = true row("(current build)", base) end
  undo, tree = {}, { add = {}, remove = {}, points = 0 }
  local ok, err = pcall(fn)
  local o
  if ok then
    o = snap(refresh())
    if next(tree.add) or next(tree.remove) then
      ok, err = pcall(function() o = snap(build.calcsTab:GetMiscCalculator()({ addNodes = tree.add, removeNodes = tree.remove })) end)
      label = label .. string.format(" (%+d pts)", tree.points)
    end
  end
  if ok then row(label, o) else print_(label .. ": could not test: " .. tostring(err)) end
  for i = #undo, 1, -1 do undo[i]() end
  undo, tree = nil, nil
  refresh()
  return o
end
