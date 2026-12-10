-- Free upgrades, run after check.lua (globals build, refresh, snap): passive swaps, unspent points,
-- mastery choices, gem quality/levels and support swaps for the main skill. Writes data/upgrades.json.
local dkjson = require("dkjson")
local B = snap(build.calcsTab.mainOutput)
local function num(o, k) return o[k] or 0 end
local function pct(o, k) return (math.max(num(o, k), 1) / math.max(num(B, k), 1) - 1) * 100 end
local function score(o) return math.log(math.max(num(o, "CombinedDPS"), 1)) + math.log(math.max(num(o, "TotalEHP"), 1)) end
local base = score(B)
-- A change is only offered if it keeps what already works: attribute requirements, capped resistances, mana for the main skill.
local function keeps(o)
  for _, a in ipairs({ "Str", "Dex", "Int" }) do if num(o, a) < num(o, "Req" .. a) and num(B, a) >= num(B, "Req" .. a) then return false end end
  for _, e in ipairs({ "Fire", "Cold", "Lightning", "Chaos" }) do if num(o, e .. "Resist") < math.min(num(B, e .. "Resist"), 75) then return false end end
  if num(o, "ManaUnreserved") < num(o, "ManaCost") + 20 and num(B, "ManaUnreserved") >= num(B, "ManaCost") + 20 then return false end
  return true
end
local function row(kind, text, o, extra)
  local r = { kind = kind, text = text, dps = pct(o, "CombinedDPS"), ehp = pct(o, "TotalEHP"), gain = score(o) - base }
  for k, v in pairs(extra or {}) do r[k] = v end
  return r
end
local out = { base = { dps = num(B, "CombinedDPS"), ehp = num(B, "TotalEHP") }, tree = {}, unspent = {}, mastery = {}, quality = {}, levels = {}, supports = {} }

-- Passive tree: best paths of up to 3 points, paid for by the cheapest leaf points.
local calc = build.calcsTab:GetMiscCalculator()
local function pathName(n) local t = {} for i = #n.path, 1, -1 do t[#t + 1] = n.path[i].dn end return table.concat(t, " > ") end
local gains, leaves = {}, {}
for _, n in pairs(build.spec.nodes) do
  if not n.alloc and not n.ascendancyName and n.path and #n.path >= 1 and #n.path <= 3 and (n.type == "Normal" or n.type == "Notable") then
    local add = {} for _, p in ipairs(n.path) do add[p] = true end
    local ok, r = pcall(calc, { addNodes = add })
    if ok and r and score(r) > base then gains[#gains + 1] = { n = n, add = add, cost = #n.path, per = (score(r) - base) / #n.path, o = r } end
  end
end
table.sort(gains, function(a, b) return a.per > b.per end)
for id, n in pairs(build.spec.allocNodes) do
  if not n.ascendancyName and n.type ~= "ClassStart" and n.type ~= "AscendClassStart" and n.type ~= "Socket" and id < 65536 and n.depends and #n.depends == 1 then
    local ok, r = pcall(calc, { removeNodes = { [n] = true } })
    if ok and r and keeps(r) then leaves[#leaves + 1] = { n = n, loss = base - score(r) } end
  end
end
table.sort(leaves, function(a, b) return a.loss < b.loss end)
local used = build.spec:CountAllocNodes()
local available = build.characterLevel - 1 + 23 + num(B, "ExtraPoints")
if used < available then
  for i = 1, math.min(5, #gains) do local g = gains[i] if g.cost <= available - used then
    out.unspent[#out.unspent + 1] = row("unspent", "Take " .. pathName(g.n), snap(g.o), { points = g.cost }) end end
end
for i = 1, math.min(12, #gains) do
  local g = gains[i]
  local onPath = {} for _, p in ipairs(g.n.path) do onPath[p.id] = true end
  local rem, names = {}, {}
  for _, l in ipairs(leaves) do
    if #names >= g.cost then break end
    local touches = false for _, x in ipairs(l.n.linked or {}) do if onPath[x.id] then touches = true end end
    if not touches then
      rem[l.n] = true
      local eff = l.n.type == "Mastery" and build.spec.masterySelections[l.n.id] and build.spec.tree.masteryEffects[build.spec.masterySelections[l.n.id]]
      local what = eff and table.concat(eff.sd, " / ")
      names[#names + 1] = what and (l.n.dn .. " (" .. (#what > 45 and what:sub(1, 42) .. "..." or what) .. ")") or l.n.dn
    end
  end
  if #names == g.cost then
    local ok, r = pcall(calc, { addNodes = g.add, removeNodes = rem })
    if ok and r and keeps(r) and score(r) - base > 0.005 then
      out.tree[#out.tree + 1] = row("tree", "Take " .. pathName(g.n) .. " | refund " .. table.concat(names, ", "), snap(r), { points = g.cost })
    end
  end
end
table.sort(out.tree, function(a, b) return a.gain > b.gain end)
while #out.tree > 5 do table.remove(out.tree) end

-- Masteries: the best other effect for each allocated mastery (an effect can only be taken once).
local function setMastery(n, eff) local e = build.spec.tree.masteryEffects[eff] n.sd = e.sd n.allMasteryOptions = false build.spec.tree:ProcessStats(n) build.spec.masterySelections[n.id] = eff build.spec:BuildAllDependsAndPaths() end
for id, n in pairs(build.spec.allocNodes) do
  if n.type == "Mastery" and n.masteryEffects and build.spec.masterySelections[id] then
    local cur = build.spec.masterySelections[id]
    local taken = {} for mid, e in pairs(build.spec.masterySelections) do if mid ~= id then taken[e] = true end end
    local best, bo
    for _, me in ipairs(n.masteryEffects) do
      if me.effect ~= cur and not taken[me.effect] then
        setMastery(n, me.effect) local o = snap(refresh())
        if keeps(o) and (not bo or score(o) > score(bo)) then best, bo = me.effect, o end
      end
    end
    setMastery(n, cur) refresh()
    if bo and score(bo) - base > 0.005 then
      out.mastery[#out.mastery + 1] = row("mastery", n.dn .. ": change \"" .. table.concat(build.spec.tree.masteryEffects[cur].sd, " / ") .. "\" to \"" .. table.concat(build.spec.tree.masteryEffects[best].sd, " / ") .. "\"", bo)
    end
  end
end

-- Gems: 20% quality, level 20, and support swaps in the main skill's group.
-- the fast calculator reads the socket groups on every call: same numbers as refresh() for gem changes, ~18x faster
local function regroup(g) build.skillsTab:ProcessSocketGroup(g) return calc({}) end
for _, g in ipairs(build.skillsTab.socketGroupList) do
  local triggered = false
  for _, gem in ipairs(g.gemList) do if (gem.nameSpec or ""):find("^Cast ") then triggered = true end end
  for _, gem in ipairs(g.gemList) do
    if gem.gemData and (gem.nameSpec or "") ~= "" then
      local q, lv = gem.quality or 0, gem.level or 1
      if q < 20 then
        gem.quality = 20 local o = regroup(g) gem.quality = q
        if keeps(o) and score(o) - base > 0.002 then out.quality[#out.quality + 1] = row("quality", gem.nameSpec, o, { gem = gem.nameSpec, level = lv, from = q, support = gem.gemData.grantedEffect.support == true }) end
      end
      local max = gem.gemData.naturalMaxLevel or 20
      if lv < max and not triggered then
        gem.level = max local o = regroup(g) gem.level = lv
        if score(o) - base > 0.002 then out.levels[#out.levels + 1] = row("level", gem.nameSpec .. " " .. lv .. " -> " .. max, o, { gem = gem.nameSpec, level = max, breaks = not keeps(o) }) end
      end
    end
  end
  regroup(g)
end
local mg = build.skillsTab.socketGroupList[build.mainSocketGroup]
local active = mg and mg.displaySkillList and mg.displaySkillList[1]
if active then
  local have = {} for _, gem in ipairs(mg.gemList) do have[gem.nameSpec or ""] = true end
  local cands = {}
  for _, gd in pairs(data.gems) do
    local ge = gd.grantedEffect
    if ge and ge.support and not gd.name:find("Vaal") and not have[gd.name] and calcLib.canGrantedEffectSupportActiveSkill(ge, active) then cands[#cands + 1] = gd end
  end
  for _, gem in ipairs(mg.gemList) do
    if gem.gemData and gem.gemData.grantedEffect and gem.gemData.grantedEffect.support then
      local orig, lv, q = gem.nameSpec, gem.level, gem.quality
      for _, gd in ipairs(cands) do
        local name = gd.name
        gem.nameSpec, gem.gemId, gem.skillId, gem.gemData = name, nil, nil, nil
        gem.level, gem.quality = gd.naturalMaxLevel or 20, 20
        local ok, o = pcall(regroup, mg)
        if ok and o and keeps(o) and score(o) - base > 0.01 then
          out.supports[#out.supports + 1] = row("support", orig .. " -> " .. name, o, { gem = name, level = gem.level, replaces = orig })
        end
      end
      gem.nameSpec, gem.gemId, gem.skillId, gem.gemData, gem.level, gem.quality = orig, nil, nil, nil, lv, q
      regroup(mg)
    end
  end
end
for _, k in ipairs({ "mastery", "quality", "levels", "supports" }) do
  table.sort(out[k], function(a, b) return a.gain > b.gain end)
  while #out[k] > 6 do table.remove(out[k]) end
end
local fh = io.open(ENGINE .. "data/upgrades.json", "w") fh:write(dkjson.encode(out)) fh:close()
print_("UPGRADES_JSON_WRITTEN")
