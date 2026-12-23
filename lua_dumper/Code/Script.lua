-- SMR Asset Dumper - Optional ChoGGi-style in-game runtime companion dumper
-- Usage in Surviving Mars: Relaunched debug console:
--   SMRExtractor_DumpAll()              -- full 1-degree grid + runtime presets
--   SMRExtractor_DumpCoordinates(5)     -- fast 5-degree grid dump
--   SMRExtractor_DumpPresets()          -- live BuildingTemplates + Techs (with mods)

local DUMP_DIR = "AppData/SMR_AssetDump/"

local function json_escape(str)
	str = tostring(str or "")
	str = str:gsub("\\", "\\\\")
	str = str:gsub('"', '\\"')
	str = str:gsub("\b", "\\b")
	str = str:gsub("\f", "\\f")
	str = str:gsub("\n", "\\n")
	str = str:gsub("\r", "\\r")
	str = str:gsub("\t", "\\t")
	return str
end

local function is_array(tbl)
	local count = 0
	local max_i = 0
	for k in pairs(tbl) do
		if type(k) ~= "number" or k < 1 or math.floor(k) ~= k then
			return false
		end
		count = count + 1
		if k > max_i then max_i = k end
	end
	return max_i == count
end

function SMR_ToJSON(val, seen)
	local vt = type(val)
	if val == nil then return "null" end
	if vt == "boolean" then return val and "true" or "false" end
	if vt == "number" then
		if val ~= val or val == math.huge or val == -math.huge then
			return "null"
		end
		return tostring(val)
	end
	if vt == "string" then
		return '"' .. json_escape(val) .. '"'
	end
	if vt == "table" then
		if IsT and IsT(val) then
			return '"' .. json_escape(_InternalTranslate(val)) .. '"'
		end
		seen = seen or {}
		if seen[val] then return "null" end
		seen[val] = true
		local parts = {}
		if is_array(val) then
			for i = 1, #val do
				parts[#parts + 1] = SMR_ToJSON(val[i], seen)
			end
			seen[val] = nil
			return "[" .. table.concat(parts, ",") .. "]"
		else
			local keys = {}
			for k in pairs(val) do
				if type(k) == "string" or type(k) == "number" then
					keys[#keys + 1] = k
				end
			end
			table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
			for _, k in ipairs(keys) do
				local v = val[k]
				local vtype = type(v)
				if vtype ~= "function" and vtype ~= "userdata" and vtype ~= "thread" then
					parts[#parts + 1] = '"' .. json_escape(k) .. '":' .. SMR_ToJSON(v, seen)
				end
			end
			seen[val] = nil
			return "{" .. table.concat(parts, ",") .. "}"
		end
	end
	return "null"
end

local function ensure_dump_dir()
	AsyncCreatePath(DUMP_DIR)
end

local function format_coord_id(lat, lon)
	local lat_dir = lat > 0 and "S" or "N"
	local lon_dir = lon > 0 and "E" or "W"
	return string.format("%d%s%d%s", math.abs(lat), lat_dir, math.abs(lon), lon_dir)
end

local function compute_breakthroughs_for_seed(seed)
	local order = PresetGroupArray("Tech", "Breakthroughs", function(tech)
		return tech.CanBeResearched
	end)
	local rand = BraidRandomCreate(xxhash(seed, "ShuffleBreakThroughTech"))
	StableShuffle(order, rand, 100)
	local ids = {}
	for i = 1, math.min(#order, const.BreakThroughTechsPerGame or 13) do
		ids[i] = order[i].id
	end
	return ids
end

function SMRExtractor_DumpCoordinates(step)
	step = step or 1
	ensure_dump_dir()
	CreateRealTimeThread(function()
		local overlay_grids = {}
		local rows = {}
		local count = 0
		for lat = -70, 70, step do
			for lon = -180, 180, step do
				local params = { map = "" }
				GetOverlayValues(lat * 60, lon * 60, overlay_grids, params)
				local blank_map = FillRandomMapProps(false, params)
				local breakthroughs = compute_breakthroughs_for_seed(params.Seed or 0)
				rows[#rows + 1] = string.format(
					'{"id":"%s","lat":%d,"lon":%d,"seed":%s,"blank_map":%s,"breakthroughs":%s}',
					format_coord_id(lat, lon),
					lat,
					lon,
					SMR_ToJSON(params.Seed),
					SMR_ToJSON(blank_map),
					SMR_ToJSON(breakthroughs)
				)
				count = count + 1
				if count % 500 == 0 then
					Sleep(0)
				end
			end
		end
		local json = '{"step_degrees":' .. tostring(step)
			.. ',"total_coordinates":' .. tostring(count)
			.. ',"coordinates":[' .. table.concat(rows, ",") .. "]}"
		local err = AsyncStringToFile(DUMP_DIR .. "runtime_map_coordinates.json", json)
		print("SMR Asset Dumper: coordinates dumped =", count, "err =", err or "ok")
	end)
end

function SMRExtractor_DumpPresets()
	ensure_dump_dir()
	local out = {
		buildings = {},
		techs = {},
	}
	for id, bld in pairs(BuildingTemplates or empty_table) do
		out.buildings[id] = {
			id = id,
			display_name = bld.display_name,
			build_category = bld.build_category,
			electricity_production = bld.electricity_production,
			electricity_consumption = bld.electricity_consumption,
			water_consumption = bld.water_consumption,
			air_consumption = bld.air_consumption,
			maintenance_resource_type = bld.maintenance_resource_type,
			maintenance_resource_amount = bld.maintenance_resource_amount,
		}
	end
	for id, tech in pairs(Techs or empty_table) do
		out.techs[id] = {
			id = id,
			group = tech.group,
			display_name = tech.DisplayName,
			can_be_researched = tech.CanBeResearched,
		}
	end
	local err = AsyncStringToFile(DUMP_DIR .. "runtime_presets.json", SMR_ToJSON(out))
	print("SMR Asset Dumper: presets dumped, err =", err or "ok")
end

function SMRExtractor_DumpAll(step)
	SMRExtractor_DumpPresets()
	SMRExtractor_DumpCoordinates(step or 1)
end
