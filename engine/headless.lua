local callbackTable = {}
local mainObject
function runCallback(name, ...)
  if callbackTable[name] then return callbackTable[name](...)
  elseif mainObject and mainObject[name] then return mainObject[name](mainObject, ...) end
end
function SetCallback(name, func) callbackTable[name] = func end
function GetCallback(name) return callbackTable[name] end
function SetMainObject(obj) mainObject = obj end
local imageHandleClass = {}
imageHandleClass.__index = imageHandleClass
function NewImageHandle() return setmetatable({}, imageHandleClass) end
function imageHandleClass:Load(...) self.valid = true end
function imageHandleClass:Unload() self.valid = false end
function imageHandleClass:IsValid() return self.valid end
function imageHandleClass:SetLoadingPriority() end
function imageHandleClass:ImageSize() return 1, 1 end
local noop = function() end
for _, n in ipairs({ "RenderInit", "SetClearColor", "SetDrawLayer", "SetViewport", "SetDrawColor", "DrawImage", "DrawImageQuad", "DrawString",
  "SetWindowTitle", "SetCursorPos", "ShowCursor", "Copy", "MakeDir", "RemoveDir", "SetWorkDir", "AbortSubScript", "ConExecute", "ConClear",
  "SpawnProcess", "OpenURL", "SetProfiling", "Restart", "Exit", "TakeScreenshot", "ConPrintTable", "SetForeground", "SetDPIScaleOverridePercent", "ClearGlyphCache", "SetMultiSampling" }) do _G[n] = noop end
function GetScreenSize() return 1920, 1080 end
function GetVirtualScreenSize() return 1920, 1080 end
function GetScreenScale() return 1 end
function GetDPIScaleOverridePercent() return 1 end
function GetDrawColor() return "^7" end
function GetDrawLayer() return 0, 0 end
function DrawStringWidth() return 1 end
function DrawStringCursorIndex() return 0 end
function StripEscapes(t) return (t:gsub("%^%d", ""):gsub("%^x%x%x%x%x%x%x", "")) end
function GetAsyncCount() return 0 end
function NewFileSearch() return nil end
function GetCursorPos() return 0, 0 end
function IsKeyDown() return false end
function Paste() return "" end
function Deflate() return "" end
function Inflate(data) return INFLATE and INFLATE(data) or "" end  -- INFLATE comes from check.py (zlib)
function GetTime() return 0 end
function GetScriptPath() return "." end
function GetRuntimePath() return "." end
function GetUserPath() return USERPATH end
function GetWorkDir() return "." end
function LaunchSubScript() return nil end
function IsSubScriptRunning() return false end
function GetCloudProvider() return nil end
function ConPrintf(fmt, ...) end
function print_(s) LOGF:write(tostring(s) .. "\n") LOGF:flush() end
function LoadModule(fileName, ...)
  if not fileName:match("%.lua") then fileName = fileName .. ".lua" end
  local func, err = loadfile(fileName)
  if func then return func(...) else error("LoadModule() error loading '" .. fileName .. "': " .. tostring(err)) end
end
function PLoadModule(fileName, ...)
  if not fileName:match("%.lua") then fileName = fileName .. ".lua" end
  local func, err = loadfile(fileName)
  if func then return PCall(func, ...) else error("PLoadModule() error loading '" .. fileName .. "': " .. tostring(err)) end
end
function PCall(func, ...)
  local ret = { xpcall(func, function(e) return tostring(e) .. "\n" .. debug.traceback() end, ...) }
  if ret[1] then table.remove(ret, 1) return nil, unpack(ret) else return ret[2] end
end
local l_require = require
function require(name)
  if name == "lcurl.safe" or name == "lcurl" then return { } end
  if name == "Modules.DataJewelFileLoader" then
    -- never write PoB's unpacked timeless jewel cache (Data/TimelessJewelData/*.bin) from here: the desktop app trusts it
    local load = l_require(name)
    return function(jewelTypeName) return load(jewelTypeName, false) end
  end
  return l_require(name)
end
package.path = "./lua/?.lua;./lua/?/init.lua;./?.lua;" .. package.path
package.cpath = "./?.dll;" .. package.cpath
arg = { "" }
dofile("Launch.lua")
mainObject.continuousIntegrationMode = true
runCallback("OnInit")
runCallback("OnFrame")
if mainObject.promptMsg then print_("PROMPT: " .. tostring(mainObject.promptMsg)) end
build = mainObject.main.modes["BUILD"]
function loadBuildFromXML(xmlText, name)
  mainObject.main:SetMode("BUILD", false, name or "", xmlText)
  runCallback("OnFrame")
  if mainObject.promptMsg then print_("PROMPT: " .. tostring(mainObject.promptMsg)) mainObject.promptMsg = nil end
end
mainObj = mainObject
