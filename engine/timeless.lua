-- Timeless jewel seed ranking, run after check.lua (see upgrades.py --timeless). Globals from check.py --var:
-- TL_TYPES ("1,4" = PoB's jewel type ids: 1 Glorious Vanity .. 6 Heroic Tragedy), TL_TOP (seeds kept per type).
-- For every seed of each type and every allocated jewel socket, reads what the seed does to each allocated passive in
-- radius (PoB's own lookup tables) and adds up what those changes are worth on this build. Each change is valued once
-- (damage and EHP), so a type takes seconds, not one full calculation per seed. Results go to data/timeless.json.
local dkjson = require("dkjson")
local spec, tree = build.spec, build.spec.tree
local legion, ADD = tree.legion, data.timelessJewelAdditions
local calc = build.calcsTab:GetMiscCalculator()
local function logs(o) return math.log(math.max(o.CombinedDPS or 0, 1)), math.log(math.max(o.TotalEHP or 0, 1)) end
local cd, ce = logs(calc({}))
local function delta(o) local d, e = logs(o) return { d - cd, e - ce } end

-- Test lines ride on a copy of one allocated small passive that stands in for it in the calculation.
local carrier
for id, n in pairs(spec.allocNodes) do if n.type == "Normal" and tree.nodes[id] then carrier = n break end end
local function with_lines(lines)
  local n = setmetatable(copyTable(carrier, true), getmetatable(carrier))  -- spec nodes inherit fields (id...) from the tree
  for _, l in ipairs(lines) do spec:NodeAdditionOrReplacementFromString(n, l) end
  return delta(calc({ addNodes = { [n] = true }, removeNodes = { [carrier] = true } }))
end
local function top(line) return (line:gsub("%((%-?[%d%.]+)%-(%-?[%d%.]+)%)", "%2")) end  -- "(10-20)%" -> "20%"
local weights = {}
local function weight(key, lines)
  if not weights[key] then
    local t = {} for i, l in ipairs(lines) do t[i] = top(l) end
    weights[key] = with_lines(t)
  end
  return weights[key]
end
local losses = {}
local function loss(X)
  losses[X] = losses[X] or delta(calc({ removeNodes = { [X] = true } }))
  return losses[X]
end
local function scaled(w, roll, st)  -- a rolled stat is worth its top roll's value times roll / top
  local f = (roll and st and st.max and st.max ~= 0) and roll / st.max or 1
  return w[1] * f, w[2] * f
end

-- Militant Faith is worth mostly its two random "per 10 Devotion" mods, so devotion is valued with the best of them
-- for this build (the trade search then asks for that mod).
local perDevotion, devotionLine = { 0, 0 }, nil
if (TL_TYPES or "4"):find("4") then
  for _, raw in ipairs(data.uniques.jewel or {}) do
    if raw:match("^Militant Faith") then
      for line in raw:gmatch("}([^\n{]-per 10 Devotion)") do
        local w = with_lines({ line, "+100 to Devotion" })
        if w[1] + w[2] > (perDevotion[1] + perDevotion[2]) * 100 then perDevotion, devotionLine = { w[1] / 100, w[2] / 100 }, line end
      end
    end
  end
end
local function devotion(lines)
  local n = tonumber(table.concat(lines, " "):match("%+(%d+) to Devotion")) or 0
  return n * perDevotion[1], n * perDevotion[2]
end

-- What one seed does to one allocated passive X: { damage log change, EHP log change, description }.
local function change(t, X, r)
  if t == 1 and (#r == 2 or #r == 3) then  -- Glorious Vanity: replaced by a Vaal passive with rolled stats
    local idx = r[1] + 1 - ADD
    local L = legion.nodes[idx]
    if not L then return end
    local v = { loss(X)[1], loss(X)[2], X.dn .. " -> " .. L.dn }
    for i, line in ipairs(L.sd) do
      local st = L.stats and L.sortedStats and L.stats[L.sortedStats[i]]
      local d, e = scaled(weight("N" .. idx .. "." .. i, { line }), X.type == "Normal" and r[2] or (st and r[st.index + 1]), st)
      v[1], v[2] = v[1] + d, v[2] + e
    end
    return v
  elseif t == 1 then  -- Might / Legacy of the Vaal: the notable is replaced by a few rolled additions
    local v = { loss(X)[1], loss(X)[2], X.dn .. " -> Vaal additions" }
    for i = 1, #r / 2 do
      local A = legion.additions[r[i] + 1]
      if A then
        local _, st = next(A.stats or {})
        local d, e = scaled(weight("A" .. (r[i] + 1), A.sd), r[i + #r / 2], st)
        v[1], v[2] = v[1] + d, v[2] + e
      end
    end
    return v
  elseif r[1] >= ADD then  -- the notable becomes another one
    local L = legion.nodes[r[1] + 1 - ADD]
    if not L then return end
    local w = weight("N" .. (r[1] + 1 - ADD), L.sd)
    return { loss(X)[1] + w[1], loss(X)[2] + w[2], X.dn .. " -> " .. L.dn .. " (" .. table.concat(L.sd, " / ") .. ")" }
  else  -- the notable keeps its stats and gains one
    local A = legion.additions[r[1] + 1]
    if not A then return end
    local w = weight("A" .. (r[1] + 1), A.sd)
    local dd, de = devotion(A.sd)
    return { w[1] + dd, w[2] + de, X.dn .. " + " .. table.concat(A.sd, " / ") }
  end
end

-- Allocated sockets on the main tree, and what losing the jewel already in each one costs.
local sockets, info = {}, {}
for id, n in pairs(spec.allocNodes) do
  if n.isJewelSocket and tree.nodes[id] and n.name ~= "Charm Socket" then sockets[#sockets + 1] = id end
end
table.sort(sockets)
local base = snap(refresh())
local bd, be = logs(base)
for _, id in ipairs(sockets) do
  local slot = build.itemsTab.slots["Jewel " .. id]
  local was = slot and slot.selItemId or 0
  local item = build.itemsTab.items[was]
  local lost = { 0, 0 }
  if item then
    slot:SetSelItemId(0) build.itemsTab:PopulateSlots()
    local d, e = logs(snap(refresh()))
    lost = { d - bd, e - be }
    slot:SetSelItemId(was) build.itemsTab:PopulateSlots() refresh()
  end
  local near, dist = tostring(id), math.huge  -- an empty socket is named after its closest keystone, as PoB does
  for _, k in pairs(tree.nodes[id].nodesInRadius[3]) do
    local dd = k.isKeystone and (k.x - tree.nodes[id].x) ^ 2 + (k.y - tree.nodes[id].y) ^ 2
    if dd and dd < dist then near, dist = "near " .. k.dn, dd end
  end
  info[#info + 1] = { id = id, jewel = item and item.name or "", lost = lost,
    label = item and ("your " .. item.name:gsub(",.*", "") .. " socket") or ("the empty socket " .. near) }
end

local out = { sockets = info, types = {} }
local keep = tonumber(TL_TOP) or 40
for t in (TL_TYPES or "1,2,3,4,5,6"):gmatch("%d+") do
  t = tonumber(t)
  local mult = t == 5 and 20 or 1  -- Elegant Hubris seeds go up in steps of 20
  local all = {}
  for _, s in ipairs(info) do
    local targets, d0, e0 = {}, s.lost[1], s.lost[2]
    for nid in pairs(tree.nodes[s.id].nodesInRadius[3]) do
      local X = spec.allocNodes[nid]
      if X and data.nodeIDList[nid] and (X.type == "Notable" or (t == 1 and X.type == "Normal")) then targets[#targets + 1] = X end
      -- whatever the seed: Elegant Hubris blanks every small passive in radius, Militant Faith gives each devotion
      if X and t == 5 and X.type == "Normal" then d0, e0 = d0 + loss(X)[1], e0 + loss(X)[2] end
      if X and t == 4 and X.type == "Normal" then
        local dd, de = devotion({ (X.dn == "Strength" or X.dn == "Dexterity" or X.dn == "Intelligence") and "+10 to Devotion" or "+5 to Devotion" })
        d0, e0 = d0 + dd, e0 + de
      end
    end
    for seed = data.timelessJewelSeedMin[t] * mult, data.timelessJewelSeedMax[t] * mult, mult do
      local d, e = d0, e0
      for _, X in ipairs(targets) do
        local r = data.readLUT(seed, X.id, t)
        local v = r[1] and change(t, X, r)
        if v then d, e = d + v[1], e + v[2] end
      end
      all[#all + 1] = { seed, s, d, e, targets }
    end
  end
  table.sort(all, function(a, b) return a[3] + a[4] > b[3] + b[4] end)
  local best, seen = {}, {}
  for _, a in ipairs(all) do
    if #best >= keep then break end
    if not seen[a[1]] then  -- a seed counts once, in its best socket
      seen[a[1]] = true
      local changes = {}
      for _, X in ipairs(a[5]) do
        local r = data.readLUT(a[1], X.id, t)
        local v = r[1] and change(t, X, r)
        if v and v[1] + v[2] > 0.001 then changes[#changes + 1] = v end
      end
      table.sort(changes, function(x, y) return x[1] + x[2] > y[1] + y[2] end)
      local text = {}
      for i = 1, math.min(3, #changes) do
        text[i] = string.format("%s (damage %+.1f%%, EHP %+.1f%%)", changes[i][3], (math.exp(changes[i][1]) - 1) * 100, (math.exp(changes[i][2]) - 1) * 100)
      end
      best[#best + 1] = { seed = a[1], socket = a[2].id, gain = a[3] + a[4], dps = (math.exp(a[3]) - 1) * 100,
        ehp = (math.exp(a[4]) - 1) * 100, changes = text }
    end
  end
  out.types[#out.types + 1] = { id = t, name = data.timelessJewelTypes[t], trade = data.timelessJewelTradeIDs[t].keystone, seeds = best,
    require = t == 4 and perDevotion[1] + perDevotion[2] > 0 and devotionLine or nil }
end
local fh = io.open(ENGINE .. "data/timeless.json", "w") fh:write(dkjson.encode(out)) fh:close()
print_("TIMELESS_WRITTEN")
