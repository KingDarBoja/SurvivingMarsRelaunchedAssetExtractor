# Surviving Mars: Relaunched — Asset Extractor

A standalone, pure-Python asset extractor for **Surviving Mars: Relaunched** (`Project Spark`).
It reads official uncompiled Lua presets from `ModTools\Src\`, unpacks Haemimont **`FLPK` v1 (`.fpk`)** archives natively (chunked ZSTD), decodes all **144 compiled Lua 5.3 `MapData/*.lua` bytecode files**, resolves localization across all 9 shipped languages, samples the Mars planetary overlay PNGs, and outputs **24 clean, normalized JSON files**—one per category—plus `manifest.json`.

> **No Java, no `unluac`, no `hpk.exe`, and no need to launch the game.**

## Features

- **Native `FLPK` v1 archive reader** (`src/smr_extractor/core/flpk.py`) supporting uncompressed and chunked ZSTD files (`zstandard` on Python 3.12–3.13, stdlib `compression.zstd` on Python 3.14+).
- **Sandboxed pure-Python Lua preset parser** handling dual `PlaceObj` syntax, inline block comments, `T()` localization calls, `point`/`box`/`range`/`set`/`RGBA`, and verbatim `function ... end` captures with zero `eval`.
- **Pure-Python Lua 5.3 bytecode `MapData` decoder** recovering all 144 map definitions from `Packs\Data.fpk` (keyed by filename stem so duplicate internal IDs are preserved).
- **Scaled-only numeric output** using verified `const.Scale.*` divisors (`Resources = 1000`, `sols = 720000`, `mil = 1,000,000`).
- **2D Relaunched Tech Tree** graph with `prerequisites`, reverse `unlocks_nodes`, separated `breakthroughs`, and cross-links to unlocked buildings & upgrades. Obsolete pre-Relaunched `TechPreset.lua` entries are excluded by default (`--include-obsolete`).
- **Compact `map_coordinates.json` by default** (50,901 Mars landing coordinates at 1° step with exact `PlanetUI.lua` altitude/temperature/quarter ratings, `MarsLocales`, landing spots, and eligible blank maps).
- **Optional `--extract-icons`** converting referenced UI/Textures/DLC `.dds` icons into PNG files under `<out>/icons/` via Pillow (with `ModTools\hgimgcvt.exe` fallback).
- **Optional ChoGGi-style in-game Lua companion dumper** (`lua_dumper/`) + `smr-extract merge-dump` for exact runtime `BlankMap` picks, `BreakthroughOrder`, and active mod overrides.

## Installation

Requires Python 3.12+ and [`uv`](https://docs.astral.sh/uv/):

```powershell
uv sync
```

## Quick Start

```powershell
# Full extraction (all 24 categories, English, all DLCs, compact map_coordinates.json)
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output

# Full extraction + convert referenced UI/DLC icons to PNG
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output --extract-icons

# Selective categories
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output `
  --categories tech_tree,buildings,map_coordinates,landing_spots

# Alternate language (English, Spanish, French, German, Brazilian, Polish, Russian, Schinese, Turkish)
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output --lang Spanish

# Base game only or subset of DLCs (alan=Machine Utopia, norman=Feeding The Future, thomas=Interplanetary Codex)
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output --dlc base
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output --dlc base,alan,norman

# Include legacy pre-Relaunched TechPreset.lua entries
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output --include-obsolete

# Fast run skipping the 50,901-point coordinate grid, or export NDJSON
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output --skip-coordinates
uv run smr-extract --game-dir "D:\Steam\steamapps\common\Project Spark" --out ./output --coord-format ndjson

# Utility subcommands
uv run smr-extract list-categories
uv run smr-extract inspect-fpk "D:\Steam\steamapps\common\Project Spark\Packs\Textures.fpk" --filter Overlays
uv run smr-extract merge-dump "$env:APPDATA\Surviving Mars Relaunched\SMR_AssetDump" --out ./output
```

## Output Categories

| Category | Output File | Contents |
| --- | --- | --- |
| `tech_tree` | `tech_tree.json` | 2D Relaunched tech graph, breakthroughs, fields, groups, map labels |
| `buildings` | `buildings.json` | Building templates, categories, subcategories, scaled costs, upgrades |
| `maps` | `maps.json` | All 144 decoded `MapData` entries + `RandomMapPreset` definitions |
| `landing_spots` | `landing_spots.json` | 40 curated/challenge landing spots enriched with overlay ratings |
| `map_coordinates` | `map_coordinates.json` | Full Mars grid (compact JSON default; 50,901 points at 1° step) |
| `sponsors` | `sponsors.json` | Mission sponsors, sponsor goals, logos, rival colonies |
| `commanders` | `commanders.json` | Commander profiles, bonus techs, difficulty modifiers |
| `laws_and_policies` | `laws_and_policies.json` | Laws, policies, categories, assembly choices, independence, flight policies |
| `factions` | `factions.json` | Martian & sponsor factions with likes, dislikes, polarizations |
| `crops_and_meals` | `crops_and_meals.json` | Crops, meals, recipes, ingredients (*Feeding The Future* DLC) |
| `traits` | `traits.json` | Colonist traits & status effects |
| `colonists` | `colonists.json` | Specializations, age groups, interests, work types, stat impacts, death reasons |
| `cargo` | `cargo.json` | Cargo prefabs, resources, units, resupply presets |
| `resources` | `resources.json` | Resources, resource presets, terraforming params |
| `game_rules` | `game_rules.json` | Optional mission game rules |
| `challenges` | `challenges.json` | Challenges cross-referenced with landing coordinates |
| `milestones` | `milestones.json` | Colony milestones & rewards |
| `disasters` | `disasters.json` | Cold Waves, Dust Devils/Storms, Meteors, Marsquakes, Rains |
| `asteroids_and_pois` | `asteroids_and_pois.json` | Asteroids, asteroid traits, POIs, planetary anomalies, events |
| `animals_and_vegetation` | `animals_and_vegetation.json` | Animals and terraforming vegetation species |
| `story_bits` | `story_bits.json` | StoryBits, categories, popup events, negotiations |
| `encyclopedia` | `encyclopedia.json` | In-game encyclopedia articles |
| `achievements` | `achievements.json` | Achievements & platform IDs |
| `constants` | `constants.json` | Global `DefineConst` entries grouped by category |
| *(auto)* | `manifest.json` | Extraction metadata, DLCs, options, record counts, icon stats |

## Testing

```powershell
uv run pytest -v
```

Integration tests automatically run against `D:\Steam\steamapps\common\Project Spark` when installed and are skipped otherwise.

## Further Reading

- Architecture & verified engine audit: [docs/implementation_plan.md](docs/implementation_plan.md)
- Optional in-game Lua companion dumper: [lua_dumper/README.md](lua_dumper/README.md)
