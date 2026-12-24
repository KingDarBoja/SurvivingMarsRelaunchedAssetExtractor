# Surviving Mars: Relaunched — Asset Extractor Implementation Plan

> **Status:** Approved — In Implementation (all design decisions confirmed)  
> **Target Game Directory:** `D:\Steam\steamapps\common\Project Spark`  
> **Workspace:** `d:\Surviving_Mars_Modding\SurvivingMarsRelaunchedAssetExtractor`  
> **Audit Date:** 2026-12-23

---

## 1. Overview & Vision

This document outlines the architecture and implementation plan for a **standalone, community-grade asset extractor** for **Surviving Mars: Relaunched** (Haemimont Games / Paradox Interactive Sol Engine).

The project outputs **clean, normalized, schema-documented JSON files**—one file per asset category (e.g., `tech_tree.json`, `buildings.json`, `map_coordinates.json`, `laws_and_policies.json`, `crops_and_meals.json`, etc.)—for wiki builders, spreadsheet planners, companion web apps, balance analyzers, and fellow modders.

### Design Philosophy (ChoGGi & `nickelc/hpk` Inspired)

Following the patterns established by community veterans like **ChoGGi** (*Expanded Cheat Menu*, *MapLocations*, *SurvivingMars_Mods*) and `nickelc/hpk`, the extractor uses a **dual-tier design**:

1. **Primary Offline Engine (Pure Python CLI, managed with `uv`)**
   - Extracts every major game asset category directly from `D:\Steam\steamapps\common\Project Spark` **without launching the game**, and **without Java, `unluac`, or external native binaries**.
   - Reads official uncompiled Lua presets shipped in `ModTools\Src\`, parses `FLPK` v1 `.fpk` archives natively (chunked ZSTD), decodes compiled Lua 5.3 `MapData` bytecode from `Packs\Data.fpk`, resolves localization strings from `Local\<Language>.fpk`, and samples planetary overlay PNGs from `Packs\Textures.fpk`.
2. **Optional In-Game Lua Companion Dumper (`lua_dumper/`)**
   - A lightweight ChoGGi-style mod script (`metadata.lua` + `Code/Script.lua`) that runs inside *Surviving Mars: Relaunched* to export **engine-runtime-only state**: exact C-engine `xxhash`/`BraidRandom` per-coordinate `BlankMap` picks, live `BreakthroughOrder` lists, inherited `ClassDef` property defaults, and any user-installed mods.
   - Paired with a Python `smr-extract merge-dump` subcommand to enrich the offline JSON outputs seamlessly.

---

## 2. Surviving Mars: Relaunched File & Engine Audit

A full inspection of `D:\Steam\steamapps\common\Project Spark` revealed **major architectural shifts** compared to the original 2018 *Surviving Mars*:

### Critical Differences from Original *Surviving Mars*

| Area | Original *Surviving Mars* (2018) | *Surviving Mars: Relaunched* (`Project Spark`) |
| --- | --- | --- |
| **Archive Format** | Legacy `.hpk` (`BPUL`) unpacked with `hpk.exe` | **`FLPK` v1 (`.fpk`)** with chunked **`ZSTD`** compression (256 KiB / `0x40000` chunk size) or uncompressed storage |
| **Uncompiled Source** | Separate GitHub repo (`surviving-mars/SurvivingMars`), sometimes lagging behind patches | **Shipped locally in `ModTools\Src\`** — timestamps (`2026-12-18 18:33`) match `Mars.exe`, `Packs\Data.fpk`, and `DLC\*.fpk`, proving patch parity |
| **Tech Tree** | Linear 5-field columns (`Biotech`, `Engineering`, `Physics`, `Robotics`, `Social`) in `TechPreset.lua` | **2D graph-based Tech Tree** in `Data\Tech.lua` (`PlaceObj('Tech', ...)` with `MapPos = point(x, y)` and `RequireTech` edges). Old 5-field entries in `TechFieldPreset.lua` are flagged `Obsolete = true` |
| **New Gameplay Systems** | Sponsors, Commanders, Breakthroughs, Domes | **Factions** (`FactionDef/`, `FactionPolarizationDef.lua`), **Laws & Policies** (`LawDef/`, `PolicyDef.lua`, `AssemblyChoiceDef.lua`, `IndependenceProgressDef.lua`), **Meals & Recipes** (`Meal`, `ResourceProductionRecipe`, `ResourceIngredient`), and revamped `BuildingTemplate/` with nested `ConstructionCostResList` & `BuildingUpgrade` objects |
| **DLC Packaging** | Separate DLC folders with `.hpk` | `DLC\{alan,norman,thomas}.fpk` + uncompiled presets in `ModTools\Src\DLC\{alan,norman,thomas}\Presets\` |
| **Localization** | `Local\English.hpk` → `Game.csv` | `Local\<Language>.fpk` (9 languages) → `CurrentLanguage/Game.csv` (33,021 rows for English vs 2.85 MB `ModTools\game.csv`) |
| **MapData** | Unpacked plain Lua or inside `Maps.hpk` | **145 compiled Lua 5.3 bytecode files** (`MapData/*.lua`) inside `Packs\Data.fpk`; `ModTools\Src\Data\MapData\` contains only `__load.lua` |

### Verified Source Inventory (`D:\Steam\steamapps\common\Project Spark`)

| Source Path | Format | Verified Contents & Notes |
| --- | --- | --- |
| `ModTools\Src\Data\` | Plain-text Lua | 120+ preset files & 16 subdirectories: 295 base `BuildingTemplate/*.lua`, `Tech.lua` (415 KB), `TechGroup.lua`, `TechFieldPreset.lua`, `TechPreset.lua` (obsolete), `LandingSpot.lua`, `RandomMapPreset.lua`, `Cargo.lua`, `MissionSponsorPreset.lua`, `LawDef/`, `FactionDef/`, `StoryBit/`, etc. |
| `ModTools\Src\DLC\alan\Presets\` | Plain-text Lua | **Machine Utopia** DLC (`PostWorkCollective` sponsor, `Machine_Utopia` & `SelfOptimization` tech groups, `ArcSmelter`, `AsteroidDome`, `BlastMining`, `CrystalFoundry`, `InDomeDatacenter`, `MachineDomeMicro`, `OutsideDatacenter`, robots, strip mining, asteroid traits) |
| `ModTools\Src\DLC\norman\Presets\` | Plain-text Lua | **Feeding The Future** DLC (`Feeding_The_Future` tech group, expanded `CropPreset`, `Meal`, `ResourceIngredient`, `ResourceProductionRecipe`, `Animal`, `Vegetation`, bakeries, insect farms, replicators, food laws & events) |
| `ModTools\Src\DLC\thomas\Presets\` | Plain-text Lua | **Interplanetary Codex** DLC (`AssemblyOfPlanets` sponsor & faction, `LawOffice` building, assembly choices, sponsor goals) |
| `ModTools\Src\Lua\__const.lua` (+ DLC `Code\__const.lua`) | Plain-text Lua | Global engine constants via `DefineConst{...}` |
| `ModTools\Src\Lua\MarsLocales.lua` | Plain-text Lua | 27 named Mars region IDs (e.g., `2 -> "South Cap"`, `27 -> "Valles Marineris"`, `32 -> "Olympus Mons"`) |
| `ModTools\Src\Lua\UI\PlanetUI.lua` & `PreGameMenus.lua` | Plain-text Lua | Canonical formulas for planetary overlay sampling, altitude/temperature conversion, quarter ratings, difficulty labels, and blank-map filtering |
| `Packs\Textures.fpk` | `FLPK` v1 (`.fpk`) | 390 files including all 13 `Misc/Overlays/Mars*.png` (512×512 PNGs). `MarsTopography.png` is stored uncompressed (`0x10`); the other 12 use chunked ZSTD (`0x30`) |
| `Packs\Data.fpk` | `FLPK` v1 (`.fpk`) | 2,812 files including 145 `MapData/*.lua` entries (compiled Haemimont Lua 5.3 bytecode calling `DefineMapData({...})`) |
| `Packs\Maps\*.fpk` | `FLPK` v1 (`.fpk`) | 144 map packs (e.g., `BlankBig_01.fpk` containing `mapdata.lua`, `objects.lua`, `height.grid`, `colorize.grid`, `water.grid`, `type.grid`) |
| `Local\<Language>.fpk` | `FLPK` v1 (`.fpk`) | 9 languages: `English`, `Spanish`, `French`, `German`, `Brazilian`, `Polish`, `Russian`, `Schinese`, `Turkish`. English `CurrentLanguage/Game.csv` is 5,281,264 bytes (33,021 lines) |
| `ModTools\game.csv` | CSV (fallback) | 2,855,834 bytes — incomplete subset used only if `Local\<Language>.fpk` is unavailable |

---

## 3. System Architecture

```mermaid
flowchart TD
    subgraph Inputs["Game Files (Project Spark)"]
        SRC["ModTools/Src/Data & DLC/*/Presets"]
        LUA_REF["ModTools/Src/Lua (__const, MarsLocales)"]
        TEX["Packs/Textures.fpk (Mars*.png Overlays)"]
        DATA_FPK["Packs/Data.fpk (MapData/*.lua Bytecode)"]
        LOC_FPK["Local/<Language>.fpk (Game.csv)"]
        DUMP["Optional: AppData/SMR_AssetDump (Lua Companion)"]
    end

    subgraph Core["Core Engine (src/smr_extractor/core/)"]
        FLPK["FLPKReader (Binary Dir + Chunked ZSTD)"]
        LOC["LocalizationResolver (Game.csv + Sol Markup)"]
        PARSER["LuaPresetParser (Sandboxed Recursive-Descent)"]
        LUAC["LuacMapDataDecoder (Lua 5.3 Table Evaluator)"]
        SAMPLER["OverlaySampler (Pillow 512x512 Grid Math)"]
    end

    subgraph Extractors["Category Extractors (src/smr_extractor/extractors/)"]
        REG["Extractor Registry (DLC Tagging, Scaling, Cross-Refs)"]
        FLAG["Flagship: tech_tree, buildings, map_coordinates, landing_spots, maps"]
        GAME["Gameplay: sponsors, laws_and_policies, factions, crops_and_meals, etc."]
    end

    subgraph Outputs["Formatted JSON Outputs"]
        JSON["<category>.json (23+ Category Files)"]
        NDJSON["Optional: map_coordinates.ndjson"]
        MAN["manifest.json (Metadata, DLCs, Counts, Timestamps)"]
    end

    TEX --> FLPK --> SAMPLER
    DATA_FPK --> FLPK --> LUAC
    LOC_FPK --> FLPK --> LOC
    SRC --> PARSER
    LUA_REF --> PARSER
    PARSER --> REG
    LUAC --> REG
    SAMPLER --> REG
    LOC --> REG
    DUMP -. "smr-extract merge-dump" .-> REG
    REG --> FLAG --> JSON
    REG --> GAME --> JSON
    FLAG -. "--coord-format ndjson" .-> NDJSON
    REG --> MAN
```

### Pipeline Stages

1. **Discovery & Initialization**: Locate `ModTools\Src`, `Packs\`, and `Local\`; detect installed DLC folders (`alan`, `norman`, `thomas`); select target language.
2. **Archive & Localization Loading**: Open `Local\<Lang>.fpk` via `FLPKReader`, decompress `CurrentLanguage/Game.csv`, and build the ID → localized text lookup dictionary.
3. **Parsing & Decoding**: Parse plain-text Lua presets with `LuaPresetParser` and decode compiled `MapData/*.lua` bytecode from `Packs\Data.fpk` via `LuacMapDataDecoder`.
4. **Normalization & Cross-Referencing**: Tag every record with `source_dlc` (`"base"`, `"alan"`, `"norman"`, `"thomas"`), resolve `T()` strings, apply game scale divisors (scaled values only), and build cross-references (e.g., `tech.unlocked_buildings` ↔ `building.unlocked_by_tech`, `challenge` ↔ `landing_spot`, `coordinate` ↔ `eligible_maps`).
5. **Serialization**: Emit formatted UTF-8 JSON files per category (`map_coordinates.json` compact by default) plus `manifest.json`. Optionally unpack referenced icons (`--extract-icons`) and merge runtime data exported by the Lua Companion Dumper.

---

## 4. Technical Specifications of Core Modules

### 4.1 Native `FLPK` v1 Archive Reader (`src/smr_extractor/core/flpk.py`)

Verified binary specification from `Local\English.fpk`, `Packs\Data.fpk`, `Packs\Textures.fpk`, and `Packs\Maps\BlankBig_01.fpk`:

- **File Header (32 bytes, struct `<4sIIQIII`)**:
  - `magic`: `4s` — must equal `b"FLPK"`
  - `header_size`: `u32` — `32`
  - `version`: `u32` — `1`
  - `dir_offset`: `u64` — byte offset of directory buffer (`32`)
  - `dir_size`: `u32` — total size of directory buffer
  - `root_dir_size`: `u32` — byte length of root directory table inside buffer
  - `reserved`: `u32` — `4`
- **Directory Entry Layout (recursive walk starting at `offset=0, size=root_dir_size`)**:
  - `[0:6]` — 6-byte unsigned little-endian `offset_or_suboff` (sub-directory offset inside directory buffer when directory; absolute file offset when file)
  - `[6]` — 1-byte `flags`:
    - `0x01` = directory
    - `0x10` = uncompressed file (e.g., `MarsTopography.png`)
    - `0x30` = ZSTD-chunked compressed file (`flags & 0x20`)
  - `[7]` — 1-byte `name_len`
  - `[8:12]` — `u32` LE `size` (subdirectory byte span or compressed payload size)
  - `[12:12+name_len]` — UTF-8 entry name
  - `[12+name_len:16+name_len]` — 4-byte trailing metadata/padding field
- **Chunked ZSTD Payload (`flags & 0x20`)**:
  - `cmagic`: `4s` — `b"ZSTD"`
  - `uncompressed_size`: `u32` LE
  - `chunk_size`: `u32` LE (`0x40000` = 256 KiB)
  - `offsets`: `ceil(uncompressed_size / chunk_size)` × `u32` LE relative offsets from start of payload
  - Each chunk `i` spans `raw[offsets[i]:offsets[i+1]]` (last chunk ends at `len(raw)`). If the chunk begins with ZSTD frame magic `28 B5 2F FD`, decompress it; otherwise append raw bytes as an uncompressed chunk fallback.
- **ZSTD Backend Selection**:
  - Python 3.14+: stdlib `compression.zstd` (zero extra binary dependency).
  - Python 3.12–3.13: automatic fallback to `zstandard` PyPI package.

### 4.2 Sandboxed Lua Preset Parser (`src/smr_extractor/core/lua_parser.py`)

A pure-Python tokenizer and recursive-descent parser (**no `eval`**, no external Lua executable) supporting every construct verified across the entire `ModTools\Src\Data\` and `ModTools\Src\DLC\*\Presets\` corpus:

- **Top-Level Forms**:
  - `PlaceObj('ClassName', { ... })`
  - `DefineConst{ ... }`
  - Table assignments (e.g., `MarsLocales = { [2] = T(1082, "South Cap"), ... }`)
- **Dual Sol Table Syntax**:
  - Named fields: `id = "ArtificialSun"`, `electricity_production = 600000`
  - Bracketed keys: `[2] = ...`, `[-1] = 0`
  - Paired positional key-value items used inside nested `PlaceObj` calls:
    ```lua
    PlaceObj('PresetParamNumber', {
        'Name', "param1",
        'Value', 2,
        'Comment', "min deposits",
    })
    ```
  - Array elements (including nested `PlaceObj('Effect_ModifyLabel', { ... })` items inside `Tech`)
- **Engine Value Constructors** (converted to typed JSON-friendly structures or normalized dicts):
  - `T(id, "text")`, `T{id, "text", k = v}` → localized text descriptor (resolved by `LocalizationResolver`)
  - `Untranslated("text")` → literal string
  - `point(x, y)` / `point(x, y, z)` → `{"x": x, "y": y}` / `{"x": x, "y": y, "z": z}`
  - `box(x1, y1, x2, y2)` → `{"min_x": x1, "min_y": y1, "max_x": x2, "max_y": y2}`
  - `range(from, to)` → `{"from": from, "to": to}`
  - `set("a", "b")` → `["a", "b"]`
  - `RGB(r, g, b)` / `RGBA(r, g, b, a)` / `RGBRM(...)` → structured color objects with hex string
- **Embedded Lua Functions**:
  - Captured verbatim as `{"$type": "lua_function", "source": "function (self, ...) ... end"}` using keyword-depth tracking (`function`/`if`/`for`/`while`/`do`/`repeat` paired with `end`/`until`) while properly skipping string literals and `--` / `--[[...]]` comments.
- **Literals & Simple Expressions**:
  - Unary minus/plus, basic arithmetic (`*`, `/`, `+`, `-`), string concatenation (`..`), boolean/nil, and symbolic constants (`const.ResourceScale`, `guim`).

### 4.3 Pure-Python Lua 5.3 Bytecode `MapData` Decoder (`src/smr_extractor/core/luac_mapdata.py`)

Because the 145 `MapData/*.lua` files inside `Packs\Data.fpk` are compiled Lua 5.3 bytecode (`1b 4c 75 61 53 00 19 93 0d 0a 1a 0a 04 04 08 78 56 ...`) calling `DefineMapData({...})`, this module provides a minimal, read-only Lua 5.3 chunk loader + safe table-construction VM:

- Parses the standard Lua 5.3 binary header (endianness, int/size_t/instruction/lua_Integer/lua_Number sizes), prototype constants (nil, bool, float, int, short/long strings), upvalues, and 32-bit instructions.
- Evaluates only data-definition opcodes (`GETTABUP`, `MOVE`, `LOADK`, `LOADKX`, `LOADBOOL`, `LOADNIL`, `NEWTABLE`, `GETTABLE`, `SETTABLE`, `SETTABUP`, `SETLIST`, `CALL`, `RETURN`).
- Supplies safe mocked globals (`DefineMapData`, `point`, `box`, `range`, `set`) to capture every map's exact property dictionary in milliseconds—**zero dependency on Java or `unluac`**.

### 4.4 Localization & Sol Markup Engine (`src/smr_extractor/core/localization.py`)

- Loads `CurrentLanguage/Game.csv` directly from `Local\<Language>.fpk` (fallback: `ModTools\game.csv`).
- Resolves `T(id, inline_fallback)` using the priority order:
  1. `Translation` column in `Game.csv` (if non-empty)
  2. `Text` column in `Game.csv` (if non-empty)
  3. Inline fallback string from the Lua preset file
- Supports `--text-mode clean|both|raw`:
  - `clean` (default): Interpolates known parameters (e.g., `<param1>`, `<percent(capacity)>`, `<power(upgrade1_add_value_1)>`) using the record's `Parameters`/properties and strips Sol formatting tags (`<em>`, `<grey>`, `<red>`, `<right>`, `<left>`, `<bullet>`, `<newline>`, `<res_icon('...')>`).
  - `raw`: Keeps original localized template string untouched with markup & tag placeholders.
  - `both`: Emits `{ "text": "...", "raw": "...", "loc_id": 5012 }`.

### 4.5 Planetary Map Coordinates Engine (`src/smr_extractor/extractors/map_coordinates.py`)

Exact Python port of `ModTools\Src\Lua\UI\PlanetUI.lua` (`LoadOverlayGrids`, `GetOverlaysValue`, `MapAltitudeValue`, `CalcValueInQuarters`, `MapChallengeRatingToDifficulty`) and `PreGameMenus.lua` (`GetRandomMapName`):

- **Coordinate Grid**:
  - Latitude: `-70` to `+70` (141 values; positive = **S**, negative = **N**)
  - Longitude: `-180` to `+180` (361 values; positive = **E**, negative = **W**)
  - Total at default `--coord-step 1`: **50,901 coordinates**
  - Formatted ID mirrors `PlanetFormatCoordsToPrompt`: e.g., `(-41, -111)` → `"41N111W"`, `(10, 76)` → `"10S76E"`.
- **Overlay Sampling (512×512 PNGs from `Packs\Textures.fpk`, red channel `r ∈ [0, 255]`)**:
  - `y = int((lat * 60 + 90 * 60) * 255 // (180 * 60))`
  - `x = int((lon * 60 + 180 * 60) * 511 // (360 * 60))`
  - Exact `PlanetUI.lua` grid mappings:
    - `TerrainType` ← `MarsTerrainType.png`
    - `Altitude` ← `MarsTopography.png` → `MulDivRound(r, 29429, 255) - 8200` (meters)
    - `Metals` & `PreciousMetals` ← `MarsIron.png`
    - `Concrete` ← `MarsRegolith.png`
    - `Water` ← `MarsWater.png`
    - `Temperature` ← `MarsTemperature.png` → `-(100 - MulDivRound(r, 99, 255))` (°C)
    - `ColdWave` ← `MarsTemperature.png` → `255 - r`
    - `DustDevils` ← `MarsTopography.png`
    - `DustStorm` ← `MarsDust.png`
    - `Meteor` ← `MarsMeteors.png`
    - `Locales` ← `MarsLocales.png` → mapped via `MarsLocales.lua`
  - Note: `Textures.fpk` also ships standalone `MarsMetals.png`, `MarsDustStorms.png`, `MarsColdWave.png`, and `MarsDustDevil.png`; the extractor will follow `PlanetUI.lua` definitions as the source of truth and optionally log if any extra overlay differs.
- **Quarter Ratings (1–4 Bars)**:
  - Thresholds from `PreGameMenus.lua`: `{60, 95, 140, 256}` → `1` (Very Low), `2` (Low), `3` (High), `4` (Very High).
- **Topography Difficulty Bands**:
  - `challenge_rating <= 59`: `"Relatively Flat"`
  - `60..99`: `"Rough"`
  - `100..139`: `"Steep"`
  - `>= 140`: `"Mountainous"`
- **Cross-References**:
  - Tags coordinates that match curated/challenge entries in `LandingSpot.lua`.
  - Lists eligible blank map IDs from `MapData` using `IsRandomMap`, `map_altitude`, `map_latitude`, `map_longitude`, and `map_location`.
- **Runtime Seed & Breakthrough Caveat**:
  - In-game `Seed = xxhash(lat * 60, lon * 60)` feeds `BraidRandom` / `table.weighted_rand` to pick the single final `BlankMap` and shuffle `BreakthroughOrder`. Offline extraction computes exact overlay ratings and the *eligible blank map pool*. Exact per-coordinate `blank_map` and `breakthroughs` can be added either after validating a pure-Python `xxhash`/`BraidRandom` parity port against in-game output, or directly via the optional Lua Companion Dumper (`smr-extract merge-dump`).

---

## 5. Output Categories & JSON File Catalog

Every run writes `manifest.json` plus one formatted JSON file per requested category:

| Output File | Primary Source Preset(s) (Base + DLC) | Approx. Verified Records | Key Enrichments |
| --- | --- | --- | --- |
| `manifest.json` | Generated | 1 | Game path, extraction timestamp, language, detected DLCs, schema version, per-file counts & SHA/size |
| `tech_tree.json` | `Tech.lua` (base+alan+norman), `TechFieldPreset.lua`, `TechGroup.lua`, `XPresetMapLabel.lua` (optional `TechPreset.lua` behind `--include-obsolete`) | **503** techs, 26 fields, 50 groups, 48 map labels | 2D `map_pos`, `prerequisites` & reverse `unlocks_nodes`, `parameters`, `effects`, `unlocked_buildings`, `unlocked_upgrades`, `breakthroughs` separated, `source_dlc` |
| `buildings.json` | `BuildingTemplate/*.lua` (base+alan+norman+thomas), `BuildCategory.lua`, `BuildMenuSubcategory.lua` | **348** buildings (295 base + DLC), 17 categories, 65 subcategories | **Scaled-only** construction/maintenance costs, power/water/air production & consumption, nested `upgrades` with modifiers, dome rules, `unlocked_by_tech`, `source_dlc` |
| `map_coordinates.json` | `Packs/Textures.fpk` overlays + `MarsLocales.lua` + `LandingSpot.lua` + `MapData` | **50,901** coords at 1° step | **Compact JSON by default**; formatted ID (`41N111W`), altitude (m), temp (°C), locale name, raw & 1–4 ratings for resources/threats, eligible blank maps, landing spot refs (`--coord-format json\|ndjson`) |
| `landing_spots.json` | `LandingSpot.lua` | **40** spots | Enriched with computed overlay ratings, altitude, temperature, locale, and linked challenge |
| `maps.json` | `Packs/Data.fpk` (`MapData/*.lua`) + `RandomMapPreset.lua` | **144** maps, **34** random map presets | `challenge_rating`, `topography_difficulty`, `altitude`/`lat`/`lon` ranges, `weight`, `type_info`, environment, `ResPreset`/threat overrides |
| `sponsors.json` | `MissionSponsorPreset.lua`, `SponsorGoals.lua`, `MissionLogoPreset.lua`, `DumbAIDef.lua` | **18** sponsors, 54 goals, 30 logos, 17 rival AIs | Starting funding, cargo, rockets, bonus techs, unlocked buildings, linked goals & DLC tags |
| `commanders.json` | `CommanderProfilePreset.lua` | **21** profiles | Bonus techs, effects, difficulty modifier, starting perks |
| `laws_and_policies.json` | `LawDef/`, `PolicyDef.lua`, `PolicyCategoryDef.lua`, `AssemblyChoiceDef.lua`, `IndependenceProgressDef.lua`, `FlightPolicyDef.lua` | **226** laws, 97 policies, 8 cats, 16 assembly choices, 7 independence defs, 6 flight policies | Grouped by category, faction effects, prerequisites, DLC tags |
| `factions.json` | `FactionDef/`, `FactionPolarizationDef.lua` | **30** factions, 10 polarizations | Founding criteria, liked/disliked laws, polarization tags, DLC tags |
| `crops_and_meals.json` | `CropPreset.lua`, `Meal`, `ResourceProductionRecipe.lua`, `ResourceIngredient.lua` | **79** crops, 32 meals, 13 recipes, 8 ingredients | Growth time, water/O₂/food yields, soil quality, recipe inputs/outputs (*Feeding The Future* DLC) |
| `traits.json` | `TraitPreset.lua`, `StatusEffectPreset.lua` | **64** traits, 18 status effects | Group, rarity, incompatibilities, stat modifiers |
| `colonists.json` | `Lua/Specialization.lua`, `Lua/_GameConst.lua`, `Lua/Interests.lua`, `Data/StatsImpact.lua` (+ DLCs), `TraitPreset.lua`, `BuildingTemplate` | **8** specializations, **5** age groups, **13** interests, **7** work types, **43** stat impacts, **20** death reasons | Portrait icons, default interests, cross-linked workplaces, applicant weights, scaled stat modifiers |
| `cargo.json` | `Cargo.lua`, `ResupplyPreset.lua` | **141** prefabs, 15 resources, 12 units, 2 cargo, 6 resupply | Price, weight (kg), pack size, DLC availability |
| `resources.json` | `Resource.lua`, `ResourcePreset.lua`, `TerraformingParam.lua` | **49** resources, 64 resource presets, 4 terraforming params | Icons, display names, deposit scales, terraforming thresholds |
| `game_rules.json` | `GameRuleDef.lua` | **34** rules | Challenge modifier %, description, incompatibilities, effects |
| `challenges.json` | `Challenge.lua` | **33** challenges | Cross-referenced with `LandingSpot` coordinates, sponsor, commander, time targets |
| `milestones.json` | `Milestone.lua` | **27** milestones | Score, completion rewards, conditions |
| `disasters.json` | `MapSettings-*.lua` | **40** presets across 7 types | Strength tiers (1–4) for ColdWave, DustDevils, DustStorm, Meteor, Marsquake, RainsDisaster, UndergroundMarsquake |
| `asteroids_and_pois.json` | `DiscoveryAsteroidPreset.lua`, `AsteroidTraitPreset.lua`, `POI.lua`, `PlanetaryAnomalyDescription.lua`, `DiscoveryEventPreset.lua`, `DiscoveryGenericPreset.lua` | **13** asteroids, 5 traits, 13 POIs, 29 anomalies, 22 discovery presets | Resource yields, durations, rocket/cargo requirements |
| `animals_and_vegetation.json` | `Animal.lua`, `Vegetation.lua` | **27** animals, 14 vegetation types | Terraforming requirements, comfort/growth parameters |
| `story_bits.json` | `StoryBit/`, `StoryBitCategory.lua`, `PopupEvent`, `Negotiation/` | **526** story bits, 21 cats, 21 popups, 89 negotiations | Triggers, prerequisites, choices, effects |
| `encyclopedia.json` | `EncyclopediaArticle.lua` | **80** articles | Category, title, cleaned body text, image paths |
| `achievements.json` | `Achievement.lua` | **71** achievements | Display name, description, Steam/platform metadata |
| `constants.json` | `Lua/__const.lua` + DLC `Code/__const.lua` | All `DefineConst` entries | Grouped by const group with default values & help text |

### Concrete JSON Schema Examples

#### `tech_tree.json` (excerpt)

```json
{
  "schema_version": "1.0.0",
  "fields": [
    {
      "id": "Hi-Tech",
      "display_name": "Hi-Tech",
      "display_name_caps": "HI-TECH",
      "discoverable": true,
      "obsolete": false,
      "source_dlc": "base"
    }
  ],
  "groups": [
    {
      "id": "Hi_tech_3",
      "field": "Hi-Tech",
      "display_name": "Hi-Tech III",
      "cluster_label": "HiTech_3",
      "source_dlc": "base"
    }
  ],
  "nodes": [
    {
      "id": "BatteryCapacity",
      "group": "Hi_tech_3",
      "field": "Hi-Tech",
      "display_name": "High-Density Cell Architecture",
      "description": "Increases the total capacity of all Batteries by 30%.",
      "flavor": "Every joule stored is a crisis deferred. The history of this colony is written in reserve capacity.",
      "icon": "UI/Icons/Research/high_density_cell_architecture.png",
      "is_breakthrough": false,
      "map_pos": { "x": 7102, "y": 1920 },
      "prerequisites": ["CableDurability", "ResearchAmplification"],
      "unlocks_nodes": [],
      "parameters": [
        { "name": "capacity", "type": "percent", "value": 30 }
      ],
      "effects": [
        {
          "class": "Effect_ModifyLabel",
          "label": "BatteryStorage",
          "prop": "capacity",
          "percent": 30
        }
      ],
      "unlocked_buildings": [],
      "unlocked_upgrades": [],
      "source_dlc": "base"
    }
  ],
  "breakthroughs": [
    {
      "id": "CoreWater",
      "group": "Breakthroughs",
      "display_name": "Core Water",
      "short_description": "Uncover extremely rich Underground Water deposits",
      "description": "Uncover extremely rich Underground Water deposits",
      "icon": "UI/Icons/Research/core_water.png",
      "is_breakthrough": true,
      "unknown": true,
      "breakthrough_appear_in": ["Underground"],
      "map_pos": { "x": 14650, "y": 2944 },
      "parameters": [
        { "name": "param1", "type": "number", "value": 2, "comment": "min deposits" },
        { "name": "param2", "type": "number", "value": 4, "comment": "max deposits" },
        { "name": "param3", "type": "number", "value": 500000, "comment": "quantity" }
      ],
      "on_researched": {
        "$type": "lua_function",
        "source": "function (self, research, first_time)\n\tSpawnResourceOrAnomaly(self, \"Water\", \"Surface\")\nend"
      },
      "source_dlc": "base"
    }
  ]
}
```

#### `buildings.json` (excerpt)

```json
{
  "schema_version": "1.0.0",
  "categories": [
    { "id": "Wonders", "display_name": "Wonders", "source_dlc": "base" }
  ],
  "subcategories": [],
  "buildings": [
    {
      "id": "ArtificialSun",
      "display_name": "Artificial Sun",
      "display_name_pl": "Artificial Suns",
      "description": "This marvel of Martian engineering produces colossal amounts of Power. It provides light for nearby solar panels during the night in addition to heating the surrounding area. Consumes vast amounts of Water on startup.",
      "category": "Wonders",
      "group": "Wonders",
      "object_class": "ArtificialSunBase",
      "entity": "ArtificialSun",
      "icon": "UI/IconsRemaster/Buildings/artificial_sun.png",
      "wonder": true,
      "build_once": true,
      "dome_forbidden": true,
      "can_refab": false,
      "build_points": 120,
      "construction_cost": {
        "Concrete": 200,
        "Metals": 600,
        "Polymers": 500
      },
      "maintenance": {
        "resource": "Polymers",
        "amount": 5
      },
      "production": {
        "electricity": 600
      },
      "consumption": {
        "air": 0,
        "water": 0,
        "max_water_charge": 150
      },
      "custom_labels": ["OutsideBuildings", "WonderBuildings"],
      "unlocked_by_tech": [],
      "upgrades": [
        {
          "id": "ArtificialSun_AmplifiedFusionCore",
          "display_name": "Amplified Fusion Core",
          "description": "+400 Power Production. Applying an upgrade restarts the Artificial Sun, requiring it to be filled with Water again.",
          "icon": "UI/IconsRemaster/Upgrades/eternal_fusion_01.png",
          "can_disable": false,
          "cost": {
            "Polymers": 100,
            "PreciousMetals": 150
          },
          "modifiers": [
            { "prop": "electricity_production", "add_value": 400 }
          ]
        }
      ],
      "source_dlc": "base"
    }
  ]
}
```

#### `map_coordinates.json` (excerpt)

```json
{
  "schema_version": "1.0.0",
  "step_degrees": 1,
  "total_coordinates": 50901,
  "coordinates": [
    {
      "id": "10S76E",
      "lat": 10,
      "lon": 76,
      "altitude_m": -1234,
      "temperature_c": -34,
      "locale_id": 55,
      "locale_name": "Colony Site",
      "terrain_type_raw": 12,
      "resources": {
        "metals": { "raw": 118, "rating": 3 },
        "concrete": { "raw": 84, "rating": 2 },
        "water": { "raw": 145, "rating": 4 }
      },
      "threats": {
        "dust_devils": { "raw": 42, "rating": 1 },
        "dust_storms": { "raw": 96, "rating": 3 },
        "meteors": { "raw": 51, "rating": 1 },
        "cold_waves": { "raw": 77, "rating": 2 }
      },
      "landing_spots": ["ChinaSevenWonders"],
      "eligible_blank_maps": ["BlankBig_01"],
      "runtime_blank_map": null,
      "runtime_breakthroughs": null
    }
  ]
}
```

*(Note: illustrative numeric values in the coordinate excerpt above; actual values will be computed directly from `Packs\Textures.fpk`.)*

---

## 6. Optional ChoGGi-Inspired In-Game Lua Companion Dumper (`lua_dumper/`)

Some data in *Surviving Mars: Relaunched* is only finalized inside the live C++ Sol engine:
- Exact per-coordinate `BlankMap` selected by native `xxhash(lat*60, lon*60)` + `BraidRandom` weighted roll.
- Exact per-coordinate `BreakthroughOrder` list (affected by DLCs & active game rules).
- Fully inherited `ClassDef` runtime defaults and properties injected by **user-installed mods**.

### Companion Mod Structure

```text
lua_dumper/
├── metadata.lua       # Minimal Surviving Mars: Relaunched mod descriptor
└── Code/
    └── Script.lua     # Exposes SMRExtractor_DumpAll() console / cheat helper
```

- When triggered in-game (e.g., via debug console `SMRExtractor_DumpAll()` or optional menu entry), `Script.lua` iterates live `Presets`, `BuildingTemplates`, `Techs`, calls `GetOverlayValues` + `FillRandomMapProps` across the Mars coordinate grid, simulates `BreakthroughOrder`, and writes JSON files to `%AppData%/Surviving Mars Relaunched/SMR_AssetDump/` (using safe chunked file writes so the game thread does not stall).
- Running `uv run smr-extract merge-dump "<AppData>/SMR_AssetDump" --out ./output` reconciles the live snapshot into `map_coordinates.json` (populating `runtime_blank_map` and `runtime_breakthroughs`) and flags any mod-added overrides.

---

## 7. Proposed Repository Structure & Tech Stack

### Tech Stack
- **Python**: `3.12+` (managed via **`uv`**, pinned in `pyproject.toml` + `uv.lock`). Note: local environment has `uv 0.11.7` with CPython `3.13.13` and `3.14.4` installed.
- **Runtime Dependencies** (minimal, zero bloat):
  - `Pillow` — sampling 512×512 PNG planetary overlay images
  - `zstandard` — fallback ZSTD decoder for Python 3.12–3.13 (`compression.zstd` stdlib used automatically on Python 3.14+)
- **CLI**: Python stdlib `argparse` (clean subcommands, zero unnecessary framework weight)
- **Dev Dependencies**: `pytest` (unit + integration verification)

### Repository Layout

```text
SurvivingMarsRelaunchedAssetExtractor/
├── pyproject.toml
├── uv.lock
├── README.md
├── docs/
│   └── implementation_plan.md
├── src/
│   └── smr_extractor/
│       ├── __init__.py
│       ├── cli.py                   # Entry point: smr-extract
│       ├── config.py                # Paths, DLC list, CLI options
│       ├── core/
│       │   ├── __init__.py
│       │   ├── flpk.py              # Native FLPK v1 reader + chunked ZSTD
│       │   ├── localization.py      # Game.csv loader + T() & Sol markup engine
│       │   ├── lua_parser.py        # Sandboxed recursive-descent Lua preset parser
│       │   ├── luac_mapdata.py      # Minimal Lua 5.3 bytecode table evaluator
│       │   ├── overlay.py           # Pillow-based Mars overlay grid sampler
│       │   └── json_writer.py       # Pretty/compact JSON & NDJSON writers + manifest
│       ├── extractors/
│       │   ├── __init__.py
│       │   ├── base.py              # BaseExtractor interface & registry
│       │   ├── tech_tree.py
│       │   ├── buildings.py
│       │   ├── map_coordinates.py
│       │   ├── landing_spots.py
│       │   ├── maps.py
│       │   ├── sponsors.py
│       │   ├── commanders.py
│       │   ├── laws_and_policies.py
│       │   ├── factions.py
│       │   ├── crops_and_meals.py
│       │   ├── traits.py
│       │   ├── cargo.py
│       │   ├── resources.py
│       │   ├── game_rules.py
│       │   ├── challenges.py
│       │   ├── milestones.py
│       │   ├── disasters.py
│       │   ├── asteroids_and_pois.py
│       │   ├── animals_and_vegetation.py
│       │   ├── story_bits.py
│       │   ├── encyclopedia.py
│       │   ├── achievements.py
│       │   └── constants.py
│       └── merge_dump.py            # Merges optional Lua Companion Dumper snapshots
├── lua_dumper/
│   ├── metadata.lua
│   └── Code/
│       └── Script.lua
└── tests/
    ├── test_flpk.py
    ├── test_localization.py
    ├── test_lua_parser.py
    ├── test_luac_mapdata.py
    ├── test_overlay.py
    └── test_integration_game_dir.py
```

---

## 8. CLI Specification

```powershell
# Full extraction (all categories, English, all DLCs, pretty JSON)
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output

# Selective categories
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output `
  --categories tech_tree,buildings,map_coordinates,landing_spots

# Alternate language (any shipped Local/<Language>.fpk)
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output --lang Spanish

# Filter DLCs (base only or specific subset)
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output --dlc base
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output --dlc base,alan,norman

# Coordinate grid options & formatting
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output `
  --coord-step 1 --coord-format ndjson --text-mode both --compact
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output --skip-coordinates

# Utility subcommands
uv run smr-extract list-categories
uv run smr-extract inspect-fpk "D:\Steam\steamapps\common\Project Spark\Packs\Textures.fpk"
uv run smr-extract merge-dump "$env:APPDATA\Surviving Mars Relaunched\SMR_AssetDump" --out ./output
```

### Supported Flags

| Flag | Default | Description |
| --- | --- | --- |
| `--game-dir` | Auto-detect or required | Path to `Project Spark` installation folder |
| `--out` | `./output` | Output directory for JSON files |
| `--categories` | `all` | Comma-separated subset of categories |
| `--lang` | `English` | Language pack name from `Local\<Lang>.fpk` |
| `--dlc` | `all` | `all`, `base`, or comma-separated DLC IDs (`alan`, `norman`, `thomas`) |
| `--text-mode` | `clean` | `clean`, `both`, or `raw` |
| `--coord-step` | `1` | Degree spacing for Mars coordinate grid (`1` = 50,901 pts) |
| `--coord-format` | `json` | `json` or `ndjson` for `map_coordinates` |
| `--skip-coordinates` | `false` | Skip full planet grid generation for fast runs |
| `--include-obsolete` | `false` | Include legacy pre-Relaunched `TechPreset.lua` entries |
| `--extract-icons` | `false` | Extract referenced UI/DLC icons to `icons/` as PNG (Pillow + `hgimgcvt.exe` fallback) |
| `--indent` / `--compact` | `--indent 2` (compact default for `map_coordinates.json`) | Pretty-printed indentation or minified single-line JSON |

---

## 9. Phased Implementation Roadmap

### Phase 1 — Project Scaffolding, `FLPK` Reader & Localization
- Initialize `pyproject.toml` and `uv` environment (`Pillow`, `zstandard`, `pytest`).
- Implement `config.py`, `core/flpk.py`, and `core/localization.py`.
- Unit-test archive listing & ZSTD chunk extraction on live `Local\English.fpk` and `Packs\Textures.fpk`, verifying `Game.csv` row count and valid PNG headers.

### Phase 2 — Lua Preset Parser & Bytecode `MapData` Decoder
- Implement `core/lua_parser.py` and `core/luac_mapdata.py`.
- Run a full-corpus parse verification across **100%** of `ModTools\Src\Data\`, `ModTools\Src\DLC\*\Presets\`, and all 145 `MapData/*.lua` files in `Packs\Data.fpk` with **zero unhandled parse errors**.

### Phase 3 — Flagship Extractors & Output Infrastructure
- Implement `core/overlay.py`, `core/json_writer.py`, `extractors/base.py`.
- Implement `tech_tree.py`, `buildings.py`, `map_coordinates.py`, `landing_spots.py`, `maps.py`, and `manifest.json` generation.
- Cross-link tech ↔ buildings/upgrades, challenges ↔ landing spots, and coordinates ↔ eligible blank maps.

### Phase 4 — Complete Gameplay Category Extractors
- Implement the remaining extractors: `sponsors`, `commanders`, `laws_and_policies`, `factions`, `crops_and_meals`, `traits`, `cargo`, `resources`, `game_rules`, `challenges`, `milestones`, `disasters`, `asteroids_and_pois`, `animals_and_vegetation`, `story_bits`, `encyclopedia`, `achievements`, and `constants`.

### Phase 5 — Optional In-Game Lua Companion Dumper, CLI Polish & Docs
- Create `lua_dumper/` (`metadata.lua` + `Code/Script.lua`) and `merge_dump.py`.
- Finalize `cli.py` subcommands (`list-categories`, `inspect-fpk`, `merge-dump`).
- Complete integration tests, benchmark full extraction time, and write `README.md` with community modding examples.

---

## 10. Verification & Quality Assurance Plan

### Automated Unit Tests (`pytest`)
- **`test_flpk.py`**: Header parsing, nested directory traversal, uncompressed (`0x10`) vs ZSTD-chunked (`0x30`) extraction, raw chunk fallback.
- **`test_localization.py`**: `T(id, fallback)` resolution, `Translation` vs `Text` precedence, Sol parameter interpolation (`<percent(x)>`, `<power(x)>`), markup stripping.
- **`test_lua_parser.py`**: Named vs positional key-value pairs, nested `PlaceObj`, `point`/`box`/`range`/`set`/`RGBA`, balanced Lua `function ... end` blocks with strings & comments, negative numbers & expressions.
- **`test_luac_mapdata.py`**: Bytecode header validation, opcode evaluation, `DefineMapData` output schema.
- **`test_overlay.py`**: `MulDivRound` rounding parity with Lua, pixel coordinate math bounds (`-70..+70`, `-180..+180`), altitude/temperature/ColdWave conversions, quarter rating thresholds `{60, 95, 140, 256}`.

### Integration Test Suite (`test_integration_game_dir.py`)
Runs against `D:\Steam\steamapps\common\Project Spark` (skippable via pytest marker if game dir is absent):
- Zero unhandled parse errors across all base & DLC preset files.
- Expected record count checks (`348` buildings, `503` techs, `144` maps, `40` landing spots, `226` laws, `30` factions, `79` crops, `32` meals, `526` story bits, etc.).
- Spot-check assertions on known game records:
  - `ArtificialSun`: Concrete `200000` (`200.0`), Metals `600000` (`600.0`), Polymers `500000` (`500.0`), Power `600000` (`600.0`), 3 upgrades.
  - `BatteryCapacity`: `map_pos = (7102, 1920)`, prerequisites `["CableDurability", "ResearchAmplification"]`, `capacity = 30`.
  - `CoreWater`: breakthrough, `breakthrough_appear_in = ["Underground"]`, 3 parameters.
  - DLC tagging: `PostWorkCollective` → `alan`, `Feeding_The_Future` → `norman`, `AssemblyOfPlanets` → `thomas`.
  - Known `LandingSpot` coordinates (`BlueSunAccumulatedMoney`, `ChinaSevenWonders`, etc.) match expected overlay lookup values.
- Strict UTF-8 JSON validity check on every generated output file.

---

## 11. Known Pitfalls, Edge Cases & Open Decisions

### Pitfalls to Handle Upfront
- **Coordinate file size**: 50,901 coordinate entries pretty-printed (`--indent 2`) produce roughly **25–35 MB** of JSON. Supporting `--coord-format ndjson`, `--compact`, `--coord-step`, and `--skip-coordinates` keeps outputs practical for both web apps and quick inspection.
- **Duplicate/override IDs across DLCs**: Some presets appear in both base `Data/` and DLC `Presets/` (e.g., modified buildings or tech fields). The loader must apply deterministic merge ordering (`base` → `alan` → `norman` → `thomas`) and record `source_dlc` + `overridden_by` where relevant.
- **Trailing whitespace in IDs**: Real game data contains minor typos (e.g., `id = "FarmAutomation "` in `TechPreset.lua`). IDs should be preserved faithfully for cross-references while flagging whitespace anomalies during validation.
- **Python PATH quirk**: On Windows, `python` may invoke the Microsoft Store stub; always run via `uv run` with managed CPython (`3.13` / `3.14`).
- **Haemimont Lua 5.3 bytecode minor differences**: If any `MapData/*.lua` file uses an unexpected Lua opcode, `luac_mapdata.py` should emit a clear diagnostic with the opcode & file name rather than silently dropping data.

### Confirmed Design Decisions
1. **Default coordinate output format:** **Compact JSON** by default for `map_coordinates.json` (single-line minified JSON; `--coord-format ndjson` also supported). Other categories default to `--indent 2` unless `--compact` is passed.
2. **Obsolete `TechPreset.lua` entries:** **Excluded by default**, gated behind `--include-obsolete`.
3. **Numeric scaling format:** **Scaled values only** (clean `int` / `float` numbers using verified `const.Scale.*` divisors: `Resources=1000`, `sols=720000`, `h=30000`, `mil=1000000`, `SoilQuality=100`, `Stat=1000`).
4. **Icon/image extraction:** Optional `--extract-icons` flag extracting referenced icons from `Packs\UI.fpk` (strips leading `UI/`), `Packs\Textures.fpk` (strips leading `Textures/`), and `DLC\{alan,norman,thomas}.fpk` (keeps full path), converting `.dds` → `.png` via Pillow with `ModTools\hgimgcvt.exe` fallback.
5. **In-game Lua Companion Dumper:** **Included** — both `lua_dumper/` (`metadata.lua` + `Code/Script.lua`) and `smr-extract merge-dump`.
