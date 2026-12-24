"""Localization resolver (Local/<Language>.fpk Game.csv) and Sol markup formatter."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from smr_extractor.config import SCALE_RESOURCES, SCALE_STAT, TextMode, scale_number
from smr_extractor.core.flpk import FLPKArchive

# Matches Sol <tag> expressions for parameter substitution and cleanup
_RE_PERCENT_ABS = re.compile(r"<percent\(\s*abs\(\s*([A-Za-z0-9_]+)\s*\)\s*\)>")
_RE_PERCENT_SIGN = re.compile(r"<percentWithSign\(\s*([A-Za-z0-9_]+)\s*\)>")
_RE_PERCENT = re.compile(r"<percent\(\s*([A-Za-z0-9_]+)\s*\)>")
_RE_ABS = re.compile(r"<abs\(\s*([A-Za-z0-9_]+)\s*\)>")
_RE_STAT = re.compile(r"<Stat\(\s*([A-Za-z0-9_]+)\s*,\s*['\"]([^'\"]+)['\"]\s*\)>")
_RE_RESOURCE_LITERAL = re.compile(r"<resource\(\s*(-?\d+(?:\.\d+)?)\s*,\s*['\"]([^'\"]+)['\"]\s*\)>")
_RE_RESOURCE_PARAM = re.compile(r"<resource\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*['\"]([^'\"]+)['\"]\s*\)>")
_RE_RES_FN = re.compile(r"<(power|water|air|funding|resource|research|recon)\(\s*([A-Za-z0-9_]+)\s*\)>")
_RE_NAME_TAG = re.compile(r"<name\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]([^'\"]+)['\"]\s*\)>")
_RE_BUILDINGINFO_PARENS = re.compile(r"\s*\(\s*<buildinginfo\([^)]*\)>\s*\)")
_RE_BUILDINGINFO_TAG = re.compile(r"<buildinginfo\(\s*['\"]([^'\"]+)['\"]\s*\)>")
_RE_RES_ICON = re.compile(r"<res_icon\(\s*['\"]([^'\"]+)['\"]\s*\)>")
_RE_IF_TAG = re.compile(r"</?if(?:\([^>]*\))?>")
_RE_SIMPLE_PARAM = re.compile(r"<([A-Za-z_][A-Za-z0-9_]*)>")
_RE_TAG_STRIP = re.compile(
    r"</?(?:em|grey|red|green|blue|yellow|orange|white|right|left|center|b|i|u|shadow|outcome_text|color[^>]*|style[^>]*|image[^>]*|scale[^>]*|h\d)>",
    re.IGNORECASE,
)
_RE_MULTI_SPACE = re.compile(r"[ \t]{2,}")

# Human-readable labels for terraforming icon/resource tags
_TP_LABELS: dict[str, str] = {
    "VegetationTP": "Vegetation",
    "AtmosphereTP": "Atmosphere",
    "TemperatureTP": "Temperature",
    "WaterTP": "Water",
}
_ICON_ALT_LABELS: dict[str, str] = {
    "icon_TemperatureTP_alt": "Temperature",
    "icon_AtmosphereTP_alt": "Atmosphere",
    "icon_WaterTP_alt": "Water",
    "icon_VegetationTP_alt": "Vegetation",
}

# Tags that represent literal UI formatting/control tokens rather than parameters
_FORMATTING_TOKENS = frozenset(
    {
        "newline",
        "bullet",
        "em",
        "grey",
        "red",
        "green",
        "blue",
        "yellow",
        "orange",
        "white",
        "right",
        "left",
        "center",
        "left_click",
        "right_click",
        "ls",
        "rs",
    }
)


@dataclass(frozen=True, slots=True)
class LocalizedText:
    """Represents a parsed Lua T(id, text, ...) or Untranslated(text) call."""

    loc_id: int | None
    text: str
    args: dict[str, Any] | None = None
    untranslated: bool = False


def extract_buildinginfo_refs(raw_text: str | None) -> list[str]:
    """Return deduplicated building IDs referenced via <buildinginfo('Id')> tags."""
    if not raw_text:
        return []
    seen: list[str] = []
    for match in _RE_BUILDINGINFO_TAG.finditer(raw_text):
        bid = match.group(1)
        if bid not in seen:
            seen.append(bid)
    return seen


def clean_sol_markup(
    text: str,
    params: dict[str, Any] | None = None,
    preset_names: dict[tuple[str, str], str] | None = None,
) -> str:
    """Interpolate Sol template tags and strip visual markup for readable plain text."""
    if not text:
        return ""

    out = text

    if params:
        def _sub_percent_abs(m: re.Match[str]) -> str:
            key = m.group(1)
            if key in params and isinstance(params[key], (int, float)):
                return f"{abs(params[key])}%"
            return m.group(0)

        def _sub_percent_sign(m: re.Match[str]) -> str:
            key = m.group(1)
            if key in params and isinstance(params[key], (int, float)):
                val = params[key]
                return f"+{val}%" if val > 0 else f"{val}%"
            return m.group(0)

        def _sub_percent(m: re.Match[str]) -> str:
            key = m.group(1)
            if key in params and isinstance(params[key], (int, float)):
                return f"{params[key]}%"
            return m.group(0)

        def _sub_abs(m: re.Match[str]) -> str:
            key = m.group(1)
            if key in params and isinstance(params[key], (int, float)):
                return str(abs(params[key]))
            return m.group(0)

        def _sub_stat(m: re.Match[str]) -> str:
            key, stat_name = m.group(1), m.group(2)
            if key in params and isinstance(params[key], (int, float)):
                scaled = scale_number(params[key], SCALE_STAT)
                return f"{scaled} {stat_name}"
            return m.group(0)

        def _sub_res_param(m: re.Match[str]) -> str:
            key, res_name = m.group(1), m.group(2)
            if key in params and isinstance(params[key], (int, float)):
                scaled = scale_number(params[key], SCALE_RESOURCES)
                label = _TP_LABELS.get(res_name, res_name)
                return f"{scaled} {label}"
            return m.group(0)

        def _sub_res_fn(m: re.Match[str]) -> str:
            fn_name, key = m.group(1), m.group(2)
            if key in params and isinstance(params[key], (int, float)):
                val = params[key]
                if fn_name in ("power", "water", "air", "resource", "research", "recon"):
                    # Upgrade/building values are scaled by 1000
                    scaled = scale_number(val, SCALE_RESOURCES)
                    return str(scaled)
                return str(val)
            return m.group(0)

        out = _RE_PERCENT_ABS.sub(_sub_percent_abs, out)
        out = _RE_PERCENT_SIGN.sub(_sub_percent_sign, out)
        out = _RE_PERCENT.sub(_sub_percent, out)
        out = _RE_ABS.sub(_sub_abs, out)
        out = _RE_STAT.sub(_sub_stat, out)
        out = _RE_RESOURCE_PARAM.sub(_sub_res_param, out)
        out = _RE_RES_FN.sub(_sub_res_fn, out)

        def _sub_param(m: re.Match[str]) -> str:
            key = m.group(1)
            if key.lower() in _FORMATTING_TOKENS:
                return m.group(0)
            if key in params:
                val = params[key]
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    return str(val)
                if isinstance(val, str):
                    return val
            return m.group(0)

        out = _RE_SIMPLE_PARAM.sub(_sub_param, out)

    def _sub_res_literal(m: re.Match[str]) -> str:
        raw_num, res_name = m.group(1), m.group(2)
        num: int | float = float(raw_num) if "." in raw_num else int(raw_num)
        scaled = scale_number(num, SCALE_RESOURCES)
        label = _TP_LABELS.get(res_name, res_name)
        return f"{scaled} {label}"

    out = _RE_RESOURCE_LITERAL.sub(_sub_res_literal, out)

    if preset_names:
        def _sub_name(m: re.Match[str]) -> str:
            cls, obj_id = m.group(1), m.group(2)
            return preset_names.get((cls, obj_id), obj_id)

        out = _RE_NAME_TAG.sub(_sub_name, out)
    else:
        out = _RE_NAME_TAG.sub(lambda m: m.group(2), out)

    out = _RE_BUILDINGINFO_PARENS.sub("", out)
    out = _RE_BUILDINGINFO_TAG.sub("", out)
    out = _RE_IF_TAG.sub("", out)
    out = _RE_RES_ICON.sub(lambda m: m.group(1), out)
    out = out.replace("<newline>", "\n").replace("<bullet>", "• ")
    out = _RE_TAG_STRIP.sub("", out)
    # Substitute <icon_*TP_alt> after stripping <em> etc., collapsing duplicate adjacent labels
    for icon_tag, label in _ICON_ALT_LABELS.items():
        out = re.sub(
            rf"(?:\b{label}\s+)?<{icon_tag}>(?:\s+{label}\b)?",
            label,
            out,
            flags=re.IGNORECASE,
        )
    # Normalize multiple spaces and trailing whitespace per line while preserving paragraphs
    lines = [_RE_MULTI_SPACE.sub(" ", line).strip() for line in out.splitlines()]
    return "\n".join(lines).strip()


class LocalizationTable:
    """In-memory lookup table loaded from Local/<Language>.fpk CurrentLanguage/Game.csv."""

    def __init__(
        self,
        strings: dict[int, str] | None = None,
        language: str = "English",
        source_path: str = "",
    ) -> None:
        self.strings: dict[int, str] = strings or {}
        self.language = language
        self.source_path = source_path

    def __len__(self) -> int:
        return len(self.strings)

    @classmethod
    def from_csv_text(
        cls, csv_text: str, language: str = "English", source_path: str = ""
    ) -> LocalizationTable:
        """Parse a Haemimont Game.csv localization table into ID -> string."""
        strings: dict[int, str] = {}
        reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
        for row in reader:
            raw_id = (row.get("ID") or "").strip()
            if not raw_id:
                continue
            try:
                loc_id = int(raw_id)
            except ValueError:
                continue
            translation = row.get("Translation") or ""
            text = row.get("Text") or ""
            chosen = translation if translation else text
            strings[loc_id] = chosen
        return cls(strings=strings, language=language, source_path=source_path)

    @classmethod
    def load_for_game(
        cls,
        local_dir: Path,
        language: str = "English",
        fallback_csv: Path | None = None,
    ) -> LocalizationTable:
        """Load localization from Local/<Language>.fpk, falling back to ModTools/game.csv."""
        fpk_path = local_dir / f"{language}.fpk"
        if fpk_path.is_file():
            with FLPKArchive(fpk_path) as arc:
                csv_text = arc.read_text("CurrentLanguage/Game.csv", encoding="utf-8-sig")
                return cls.from_csv_text(
                    csv_text, language=language, source_path=str(fpk_path)
                )
        if fallback_csv is not None and fallback_csv.is_file():
            csv_text = fallback_csv.read_text(encoding="utf-8-sig", errors="replace")
            return cls.from_csv_text(
                csv_text, language=f"{language} (fallback)", source_path=str(fallback_csv)
            )
        return cls(strings={}, language=language, source_path="")

    def lookup(self, loc_id: int | None, fallback: str = "") -> str:
        if loc_id is not None and loc_id in self.strings:
            return self.strings[loc_id]
        return fallback

    def resolve(
        self,
        value: Any,
        params: dict[str, Any] | None = None,
        text_mode: TextMode = "clean",
        preset_names: dict[tuple[str, str], str] | None = None,
    ) -> Any:
        """Resolve a LocalizedText or raw string according to text_mode."""
        if value is None:
            return None
        if isinstance(value, LocalizedText):
            if value.untranslated:
                raw = value.text
                loc_id = None
            else:
                loc_id = value.loc_id
                raw = self.lookup(loc_id, value.text)
            merged_params: dict[str, Any] = {}
            if value.args:
                merged_params.update(value.args)
            if params:
                merged_params.update(params)
        elif isinstance(value, str):
            loc_id = None
            raw = value
            merged_params = params or {}
        else:
            return value

        if text_mode == "raw":
            return raw
        cleaned = clean_sol_markup(raw, params=merged_params or None, preset_names=preset_names)
        if text_mode == "both":
            return {"loc_id": loc_id, "text": cleaned, "raw": raw}
        return cleaned
