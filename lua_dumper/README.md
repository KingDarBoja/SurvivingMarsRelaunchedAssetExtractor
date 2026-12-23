# SMR Asset Dumper (Optional In-Game Lua Companion)

This lightweight ChoGGi-style companion mod exports engine-runtime-only data from *Surviving Mars: Relaunched*:

- Exact native `xxhash(lat*60, lon*60)` seed per Mars coordinate
- Exact `BlankMap` selected by `FillRandomMapProps` (using the C++ `BraidRandom` weighted roll)
- Simulated `BreakthroughOrder` tech list per coordinate
- Live runtime `BuildingTemplates` and `Techs` (including active community mods & inherited defaults)

## Installation

Copy the `lua_dumper/` folder into:

```text
%AppData%\Surviving Mars Relaunched\Mods\SMRAssetDumper\
```

Enable **SMR Asset Dumper** in the in-game Mod Manager.

## Usage (In-Game Console)

Open the debug console and run one of:

```lua
SMRExtractor_DumpAll()           -- full 1-degree coordinate grid + runtime presets
SMRExtractor_DumpCoordinates(5)  -- faster 5-degree sample dump
SMRExtractor_DumpPresets()       -- presets only
```

Files are written to:

```text
%AppData%\Surviving Mars Relaunched\SMR_AssetDump\
```

## Merging Into Offline JSON Output

```powershell
uv run smr-extract merge-dump "$env:APPDATA\Surviving Mars Relaunched\SMR_AssetDump" --out ./output
```

This enriches `output/map_coordinates.json` (or `.ndjson`) with `runtime_blank_map`, `runtime_breakthroughs`, and `runtime_seed`, copies `runtime_presets.json`, and records the merge inside `manifest.json`.
