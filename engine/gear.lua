-- Gear search helper, run after check.lua. Globals from check.py --var: GEAR_MODE ("weights" or "eval"), GEAR_SLOT.
-- weights: for each candidate stat in data/gear_stats.json, whether the slot can roll it and what a good roll is worth.
-- eval: equip each listing in data/gear_candidates.json in the slot and measure it. Results go to data/gear_<mode>.json.
local dkjson = require("dkjson")
local function readf(path) local f = io.open(path, "r") if not f then return nil end local s = f:read("*a") f:close() return s end
local B = snap(build.calcsTab.mainOutput)
local function num(o, k) return o[k] or 0 end
local function score(o) return math.log(math.max(num(o, "CombinedDPS"), 1)) + math.log(math.max(num(o, "TotalEHP"), 1)) end
local function pct(o, k) return (math.max(num(o, k), 1) / math.max(num(B, k), 1) - 1) * 100 end
local slot = GEAR_SLOT
local sl = build.itemsTab.slots[slot]
local cur = sl and build.itemsTab.items[sl.selItemId]
local curRaw = cur and cur.raw:gsub("Unique ID: %x+\n", "") or nil
local out = { slot = slot }

if GEAR_MODE == "weights" then
  local tags = { Helmet = "helmet", ["Body Armour"] = "body_armour", Gloves = "gloves", Boots = "boots", Belt = "belt",
    Amulet = "amulet", ["Ring 1"] = "ring", ["Ring 2"] = "ring", ["Weapon 2"] = "shield" }
  local tag = tags[slot]
  local function norm(t) return (t:gsub("%(%-?%d+%.?%d*%-%-?%d+%.?%d*%)", "#"):gsub("%-?%d+%.?%d*", "#")) end
  -- best roll of each mod text this slot (or an influenced version of it) can have
  local best = {}
  for _, mod in pairs(data.itemMods.Item) do
    local w = 0
    for i, k in ipairs(mod.weightKey or {}) do if (k == tag or k:find("^" .. tag .. "_")) and (mod.weightVal[i] or 0) > 0 then w = 1 end end
    if w > 0 and mod[1] and not mod[2] then
      local n = norm(mod[1])
      local hi = 0 for a, b in mod[1]:gmatch("%((%d+)%-(%d+)%)") do hi = math.max(hi, tonumber(b)) end
      if hi == 0 then hi = tonumber(mod[1]:match("%d+")) or 0 end
      best[n] = math.max(best[n] or 0, hi)
    end
  end
  out.current = curRaw
  out.sockets = cur and #(cur.sockets or {}) or 0
  out.links = 0
  for _, s in ipairs(cur and cur.sockets or {}) do
    local c = 0 for _, t in ipairs(cur.sockets) do if t.group == s.group then c = c + 1 end end
    out.links = math.max(out.links, c)
  end
  out.anoint = nil
  for _, l in ipairs(cur and cur.enchantModLines or {}) do if l.line:find("^Allocates") then out.anoint = l.line end end
  for _, l in ipairs(cur and cur.implicitModLines or {}) do if l.line:find("^Allocates") then out.anoint = l.line end end
  -- What the current item holds up: attributes and capped resistances that fall short without it.
  sl:SetSelItemId(0) build.itemsTab:PopulateSlots()
  local bare = snap(refresh())
  out.needs = {}
  for _, a in ipairs({ "Str", "Dex", "Int" }) do
    local short = num(bare, "Req" .. a) - num(bare, a)
    if short > 0 and num(B, a) >= num(B, "Req" .. a) then out.needs[a] = short end
  end
  for _, e in ipairs({ "Fire", "Cold", "Lightning", "Chaos" }) do
    local short = math.min(num(B, e .. "Resist"), 75) - num(bare, e .. "Resist")
    if short > 0 then out.needs[e] = short end
  end
  equip(slot, curRaw) refresh()
  -- Mods on the current item worth a lot on their own (an eldritch implicit, a socketed-gem support...):
  -- a replacement without them is never better, so the search requires them.
  out.key = {}
  local lines, seen, left = {}, false, 0
  for l in (curRaw .. "\n"):gmatch("([^\n]*)\n") do
    if left > 0 then lines[#lines + 1] = { text = l, implicit = true } left = left - 1
    elseif l:match("^Implicits: %d+") then seen = true left = tonumber(l:match("%d+")) lines[#lines + 1] = { header = true }
    elseif seen then lines[#lines + 1] = { text = l }
    else lines[#lines + 1] = { text = l, head = true } end
  end
  local function without(skip)
    local t, n = {}, 0
    for i, l in ipairs(lines) do if l.implicit and i ~= skip then n = n + 1 end end
    for i, l in ipairs(lines) do
      if l.header then t[#t + 1] = "Implicits: " .. n elseif i ~= skip then t[#t + 1] = l.text end
    end
    return table.concat(t, "\n")
  end
  for i, l in ipairs(lines) do
    -- resistances and attributes are covered by out.needs above
    local plain = l.text and (l.text:find("Resistance") or l.text:find("to Strength") or l.text:find("to Dexterity") or l.text:find("to Intelligence") or l.text:find("all Attributes"))
    if not l.head and not l.header and l.text ~= "" and not plain and not l.text:find("^Allocates") and not l.text:find("^{") then
      equip(slot, without(i))
      local loss = score(B) - score(snap(refresh()))
      if loss > 0.04 then out.key[#out.key + 1] = { line = l.text, implicit = l.implicit or false, loss = loss } end
    end
  end
  equip(slot, curRaw) refresh()
  out.stats = {}
  for _, st in ipairs(dkjson.decode(readf(ENGINE .. "data/gear_stats.json"))) do
    local roll = best[norm(st.line)]
    if roll and roll > 0 then
      local v = math.floor(roll * 0.8 + 0.5)
      equip(slot, curRaw .. "\n" .. st.line:gsub("#", tostring(v)))
      local o = snap(refresh())
      st.roll, st.value, st.gain, st.dps, st.ehp = roll, v, score(o) - score(B), pct(o, "CombinedDPS"), pct(o, "TotalEHP")
      out.stats[#out.stats + 1] = st
    end
  end
  equip(slot, curRaw) refresh()
elseif GEAR_MODE == "eval" then
  out.results = {}
  local function keeps(o)
    for _, a in ipairs({ "Str", "Dex", "Int" }) do if num(o, a) < num(o, "Req" .. a) and num(B, a) >= num(B, "Req" .. a) then return "not enough " .. a end end
    for _, e in ipairs({ "Fire", "Cold", "Lightning", "Chaos" }) do if num(o, e .. "Resist") < math.min(num(B, e .. "Resist"), 75) then return e .. " resistance drops to " .. num(o, e .. "Resist") .. "%" end end
    if num(o, "ManaUnreserved") < num(o, "ManaCost") + 20 and num(B, "ManaUnreserved") >= num(B, "ManaCost") + 20 then return "not enough mana" end
  end
  for _, c in ipairs(dkjson.decode(readf(ENGINE .. "data/gear_candidates.json"))) do
    local s = build.itemsTab.slots[c.slot or slot]  -- a candidate may name its own slot (timeless jewels: "Jewel <socket>")
    local was = s and s.selItemId or 0
    local item = s and equip(c.slot or slot, c.raw)
    if item then
      local o = snap(refresh())
      out.results[#out.results + 1] = { id = c.id, dps = pct(o, "CombinedDPS"), ehp = pct(o, "TotalEHP"), gain = score(o) - score(B), problem = keeps(o) }
    end
    if s then s:SetSelItemId(was) build.itemsTab:PopulateSlots() end
  end
  refresh()
end
local fh = io.open(ENGINE .. "data/gear_" .. GEAR_MODE .. ".json", "w") fh:write(dkjson.encode(out)) fh:close()
print_("GEAR_" .. string.upper(GEAR_MODE) .. "_WRITTEN")
