"""Sandboxed pure-Python lexer and recursive-descent parser for Haemimont Lua presets."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from smr_extractor.config import (
    SCALE_HOURS,
    SCALE_MIL,
    SCALE_RESOURCES,
    SCALE_SOIL,
    SCALE_SOLS,
    SCALE_STAT,
    SCALE_TERRAFORMING,
)
from smr_extractor.core.localization import LocalizedText

# Symbolic constants commonly referenced inside preset Lua files
_SYMBOLIC_CONSTANTS: dict[str, int | float] = {
    "guim": 100,
    "guic": 1,
    "const.ResourceScale": SCALE_RESOURCES,
    "const.SoilQualityScale": SCALE_SOIL,
    "const.TerraformingScale": SCALE_TERRAFORMING,
    "const.ResearchPointsScale": 1000,
    "const.ReconPointsScale": 1000,
    "const.DayDuration": SCALE_SOLS,
    "const.HourDuration": SCALE_HOURS,
    "const.HoursPerDay": SCALE_SOLS // SCALE_HOURS,
    "const.MinuteDuration": SCALE_HOURS // 60,
    "const.Scale.Resources": SCALE_RESOURCES,
    "const.Scale.SoilQuality": SCALE_SOIL,
    "const.Scale.Stat": SCALE_STAT,
    "const.Scale.Terraforming": SCALE_TERRAFORMING,
    "const.Scale.h": SCALE_HOURS,
    "const.Scale.sols": SCALE_SOLS,
    "const.Scale.mil": SCALE_MIL,
    "const.Scale.meters": 100,
    "const.Scale.m": 100,
    "const.Scale.km": 100000,
    "const.Scale.cm": 1,
}


class LuaParseError(RuntimeError):
    """Raised when a Lua preset file cannot be tokenized or parsed."""


@dataclass(slots=True)
class PlaceObjNode:
    """Represents a Haemimont PlaceObj('ClassName', { ... }) definition."""

    class_name: str
    fields: dict[str, Any] = field(default_factory=dict)
    children: list[Any] = field(default_factory=list)


@dataclass(slots=True)
class DefineConstNode:
    """Represents a Haemimont DefineConst{ ... } definition."""

    fields: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class LuaFunction:
    """Verbatim source capture of an embedded Lua function expression."""

    source: str


@dataclass(frozen=True, slots=True)
class LuaPoint:
    x: int | float
    y: int | float
    z: int | float | None = None


@dataclass(frozen=True, slots=True)
class LuaBox:
    min_x: int | float
    min_y: int | float
    max_x: int | float
    max_y: int | float


@dataclass(frozen=True, slots=True)
class LuaRange:
    from_: int | float
    to: int | float


@dataclass(frozen=True, slots=True)
class LuaSet:
    items: list[str]


@dataclass(frozen=True, slots=True)
class LuaColor:
    r: int
    g: int
    b: int
    a: int = 255
    roughness: int | None = None
    metallic: int | None = None


@dataclass(frozen=True, slots=True)
class LuaExpr:
    """Fallback wrapper for symbolic expressions that cannot be statically evaluated."""

    expr: str


@dataclass(frozen=True, slots=True)
class Token:
    kind: str  # "IDENT", "STRING", "NUMBER", "SYM", "EOF"
    value: Any
    start: int
    end: int
    quote: str = ""  # "'", '"', or "[" for long strings


_RE_ESC_DEC = re.compile(r"\\(\d{1,3})")
_TWO_CHAR_SYMS = ("..", "==", "~=", "<=", ">=", "//", "<<", ">>")
_THREE_CHAR_SYMS = ("...",)
_SINGLE_CHAR_SYMS = set("=,:;(){}[]+-*/%^#&|~<>.")


def _unescape_lua_string(raw: str) -> str:
    """Unescape a Lua single- or double-quoted string body."""
    if "\\" not in raw:
        return raw
    out: list[str] = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        i += 1
        if i >= n:
            break
        esc = raw[i]
        if esc == "n":
            out.append("\n")
            i += 1
        elif esc == "r":
            out.append("\r")
            i += 1
        elif esc == "t":
            out.append("\t")
            i += 1
        elif esc == "a":
            out.append("\a")
            i += 1
        elif esc == "b":
            out.append("\b")
            i += 1
        elif esc == "f":
            out.append("\f")
            i += 1
        elif esc == "v":
            out.append("\v")
            i += 1
        elif esc == "\\":
            out.append("\\")
            i += 1
        elif esc == '"':
            out.append('"')
            i += 1
        elif esc == "'":
            out.append("'")
            i += 1
        elif esc == "\n":
            out.append("\n")
            i += 1
        elif esc == "\r":
            if i + 1 < n and raw[i + 1] == "\n":
                i += 2
            else:
                i += 1
            out.append("\n")
        elif esc == "z":
            i += 1
            while i < n and raw[i] in " \t\r\n\f\v":
                i += 1
        elif esc == "x" and i + 2 < n:
            try:
                out.append(chr(int(raw[i + 1 : i + 3], 16)))
                i += 3
            except ValueError:
                out.append(esc)
                i += 1
        elif esc == "u" and i + 1 < n and raw[i + 1] == "{":
            close = raw.find("}", i + 2)
            if close != -1:
                try:
                    out.append(chr(int(raw[i + 2 : close], 16)))
                    i = close + 1
                except ValueError:
                    out.append(esc)
                    i += 1
            else:
                out.append(esc)
                i += 1
        elif esc.isdigit():
            j = i
            while j < n and j < i + 3 and raw[j].isdigit():
                j += 1
            val = int(raw[i:j])
            out.append(chr(val % 256))
            i = j
        else:
            out.append(esc)
            i += 1
    return "".join(out)


def _match_long_bracket(src: str, pos: int) -> int | None:
    """If src[pos:] starts with [=[... , return the number of '=' chars, else None."""
    if pos >= len(src) or src[pos] != "[":
        return None
    j = pos + 1
    while j < len(src) and src[j] == "=":
        j += 1
    if j < len(src) and src[j] == "[":
        return j - pos - 1
    return None


def _read_long_bracket_content(src: str, pos: int, eq_count: int) -> tuple[str, int]:
    """Read content of a Lua long string/comment starting at '['; return (text, end_pos)."""
    start_content = pos + eq_count + 2
    if start_content < len(src) and src[start_content] == "\r":
        start_content += 1
        if start_content < len(src) and src[start_content] == "\n":
            start_content += 1
    elif start_content < len(src) and src[start_content] == "\n":
        start_content += 1
    closer = "]" + ("=" * eq_count) + "]"
    close_pos = src.find(closer, start_content)
    if close_pos == -1:
        raise LuaParseError(f"Unterminated Lua long bracket starting at offset {pos}")
    return src[start_content:close_pos], close_pos + len(closer)


def tokenize_lua(src: str) -> list[Token]:
    """Tokenize Lua source code, skipping whitespace and all line/block comments."""
    tokens: list[Token] = []
    n = len(src)
    i = 0

    while i < n:
        ch = src[i]

        # Fast whitespace skip
        if ch in " \t\r\n\f\v":
            i += 1
            continue

        # Comments (-- line comment or --[=[ block comment ]=])
        if ch == "-" and i + 1 < n and src[i + 1] == "-":
            eq = _match_long_bracket(src, i + 2)
            if eq is not None:
                _, i = _read_long_bracket_content(src, i + 2, eq)
            else:
                nl = src.find("\n", i + 2)
                i = n if nl == -1 else nl + 1
            continue

        # Long string literal [[...]] or [=[...]=]
        if ch == "[":
            eq = _match_long_bracket(src, i)
            if eq is not None:
                text, end_pos = _read_long_bracket_content(src, i, eq)
                tokens.append(Token("STRING", text, i, end_pos, quote="["))
                i = end_pos
                continue

        # Quoted string literal
        if ch in ("'", '"'):
            quote = ch
            start = i
            i += 1
            body_start = i
            while i < n:
                c = src[i]
                if c == "\\":
                    i += 2
                    continue
                if c == quote:
                    raw = src[body_start:i]
                    i += 1
                    tokens.append(Token("STRING", _unescape_lua_string(raw), start, i, quote=quote))
                    break
                i += 1
            else:
                raise LuaParseError(f"Unterminated string literal starting at offset {start}")
            continue

        # Number literal (decimal, hex, float, scientific)
        if ch.isdigit() or (ch == "." and i + 1 < n and src[i + 1].isdigit()):
            start = i
            if ch == "0" and i + 1 < n and src[i + 1] in ("x", "X"):
                i += 2
                while i < n and (src[i] in "0123456789abcdefABCDEF."):
                    i += 1
                if i < n and src[i] in ("p", "P"):
                    i += 1
                    if i < n and src[i] in ("+", "-"):
                        i += 1
                    while i < n and src[i].isdigit():
                        i += 1
                raw = src[start:i]
                try:
                    val: int | float = int(raw, 16)
                except ValueError:
                    val = float.fromhex(raw)
                tokens.append(Token("NUMBER", val, start, i))
            else:
                is_float = False
                while i < n and src[i].isdigit():
                    i += 1
                if i < n and src[i] == "." and not (i + 1 < n and src[i + 1] == "."):
                    is_float = True
                    i += 1
                    while i < n and src[i].isdigit():
                        i += 1
                if i < n and src[i] in ("e", "E"):
                    is_float = True
                    i += 1
                    if i < n and src[i] in ("+", "-"):
                        i += 1
                    while i < n and src[i].isdigit():
                        i += 1
                raw = src[start:i]
                if is_float:
                    fval = float(raw)
                    val = fval
                else:
                    val = int(raw)
                tokens.append(Token("NUMBER", val, start, i))
            continue

        # Identifier / keyword
        if ch.isalpha() or ch == "_":
            start = i
            i += 1
            while i < n and (src[i].isalnum() or src[i] == "_"):
                i += 1
            tokens.append(Token("IDENT", src[start:i], start, i))
            continue

        # Multi-character symbols
        if i + 3 <= n and src[i : i + 3] in _THREE_CHAR_SYMS:
            tokens.append(Token("SYM", src[i : i + 3], i, i + 3))
            i += 3
            continue
        if i + 2 <= n and src[i : i + 2] in _TWO_CHAR_SYMS:
            tokens.append(Token("SYM", src[i : i + 2], i, i + 2))
            i += 2
            continue
        if ch in _SINGLE_CHAR_SYMS:
            tokens.append(Token("SYM", ch, i, i + 1))
            i += 1
            continue

        # Skip UTF-8 BOM or stray control characters cleanly
        if ch == "\ufeff":
            i += 1
            continue
        raise LuaParseError(f"Unexpected character {ch!r} at offset {i}")

    tokens.append(Token("EOF", None, n, n))
    return tokens


def _as_number(val: Any) -> int | float | None:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return val
    return None


def _build_helper_call(name: str, args: list[Any]) -> Any:
    """Convert known Haemimont helper constructor calls into structured values."""
    if name == "T":
        if len(args) == 1:
            arg = args[0]
            if isinstance(arg, dict):
                # T{id, "text", k = v}
                items = arg.get("_items")
                loc_id: int | None = None
                text = ""
                ctx: dict[str, Any] = {}
                if isinstance(items, list):
                    if len(items) >= 1 and isinstance(items[0], int):
                        loc_id = items[0]
                        if len(items) >= 2 and isinstance(items[1], str):
                            text = items[1]
                    elif len(items) >= 1 and isinstance(items[0], str):
                        text = items[0]
                    for k, v in arg.items():
                        if k != "_items":
                            ctx[str(k)] = v
                else:
                    # Positional keys 1, 2, ...
                    if 1 in arg and isinstance(arg[1], int):
                        loc_id = arg[1]
                        if 2 in arg and isinstance(arg[2], str):
                            text = arg[2]
                    elif 1 in arg and isinstance(arg[1], str):
                        text = arg[1]
                    for k, v in arg.items():
                        if k not in (1, 2):
                            ctx[str(k)] = v
                return LocalizedText(loc_id=loc_id, text=text, args=ctx or None)
            if isinstance(arg, list):
                if len(arg) >= 2 and isinstance(arg[0], int) and isinstance(arg[1], str):
                    return LocalizedText(loc_id=arg[0], text=arg[1])
                if len(arg) >= 1 and isinstance(arg[0], str):
                    return LocalizedText(loc_id=None, text=arg[0])
            if isinstance(arg, str):
                return LocalizedText(loc_id=None, text=arg)
            if isinstance(arg, int):
                return LocalizedText(loc_id=arg, text="")
        elif len(args) >= 2:
            loc_id = args[0] if isinstance(args[0], int) else None
            text = args[1] if isinstance(args[1], str) else str(args[1])
            return LocalizedText(loc_id=loc_id, text=text)
        return LocalizedText(loc_id=None, text="")

    if name == "Untranslated":
        if not args:
            return LocalizedText(loc_id=None, text="", untranslated=True)
        arg = args[0]
        if isinstance(arg, str):
            return LocalizedText(loc_id=None, text=arg, untranslated=True)
        if isinstance(arg, dict):
            text = str(arg.get(1, arg.get("_items", [""])[0] if arg.get("_items") else ""))
            ctx = {str(k): v for k, v in arg.items() if k not in (1, "_items")}
            return LocalizedText(loc_id=None, text=text, args=ctx or None, untranslated=True)
        if isinstance(arg, list) and arg:
            return LocalizedText(loc_id=None, text=str(arg[0]), untranslated=True)
        return LocalizedText(loc_id=None, text=str(arg), untranslated=True)

    if name == "point":
        if len(args) >= 3:
            return LuaPoint(args[0], args[1], args[2])
        if len(args) == 2:
            return LuaPoint(args[0], args[1])
        if len(args) == 1:
            return LuaPoint(args[0], args[0])
        return LuaPoint(0, 0)

    if name == "box":
        if len(args) >= 4:
            return LuaBox(args[0], args[1], args[2], args[3])
        return LuaBox(0, 0, 0, 0)

    if name == "range":
        if len(args) >= 2:
            return LuaRange(args[0], args[1])
        if len(args) == 1:
            return LuaRange(args[0], args[0])
        return LuaRange(0, 0)

    if name == "set":
        items: list[str] = []
        for a in args:
            if isinstance(a, dict):
                for k, v in a.items():
                    if v is True:
                        items.append(str(k))
            else:
                items.append(str(a))
        return LuaSet(items=items)

    if name == "RGB":
        r = int(args[0]) if len(args) > 0 and isinstance(args[0], (int, float)) else 0
        g = int(args[1]) if len(args) > 1 and isinstance(args[1], (int, float)) else 0
        b = int(args[2]) if len(args) > 2 and isinstance(args[2], (int, float)) else 0
        return LuaColor(r, g, b, 255)

    if name == "RGBA":
        r = int(args[0]) if len(args) > 0 and isinstance(args[0], (int, float)) else 0
        g = int(args[1]) if len(args) > 1 and isinstance(args[1], (int, float)) else 0
        b = int(args[2]) if len(args) > 2 and isinstance(args[2], (int, float)) else 0
        a = int(args[3]) if len(args) > 3 and isinstance(args[3], (int, float)) else 255
        return LuaColor(r, g, b, a)

    if name == "RGBRM":
        r = int(args[0]) if len(args) > 0 and isinstance(args[0], (int, float)) else 0
        g = int(args[1]) if len(args) > 1 and isinstance(args[1], (int, float)) else 0
        b = int(args[2]) if len(args) > 2 and isinstance(args[2], (int, float)) else 0
        rough = int(args[3]) if len(args) > 3 and isinstance(args[3], (int, float)) else None
        metal = int(args[4]) if len(args) > 4 and isinstance(args[4], (int, float)) else None
        return LuaColor(r, g, b, 255, roughness=rough, metallic=metal)

    if name == "PlaceObj":
        cls_name = str(args[0]) if args else "Unknown"
        if len(args) < 2 or args[1] is None:
            return PlaceObjNode(class_name=cls_name)
        second = args[1]
        if isinstance(second, PlaceObjNode):
            return second
        if isinstance(second, tuple) and len(second) == 2:
            # Internal sentinel from _parse_place_obj_table
            fields_d, children_l = second
            return PlaceObjNode(class_name=cls_name, fields=fields_d, children=children_l)
        if isinstance(second, dict):
            return PlaceObjNode(class_name=cls_name, fields=second)
        if isinstance(second, list):
            return PlaceObjNode(class_name=cls_name, children=second)
        return PlaceObjNode(class_name=cls_name)

    if name == "DefineConst":
        if args and isinstance(args[0], dict):
            return DefineConstNode(fields=args[0])
        return DefineConstNode(fields={})

    # Unknown helper function call: preserve as readable expression
    return LuaExpr(f"{name}({', '.join(_repr_val(a) for a in args)})")


def _repr_val(val: Any) -> str:
    if isinstance(val, str):
        return repr(val)
    if val is None:
        return "nil"
    if isinstance(val, bool):
        return "true" if val else "false"
    return str(val)


class _LuaParser:
    def __init__(self, src: str, tokens: list[Token]) -> None:
        self.src = src
        self.tokens = tokens
        self.pos = 0

    def cur(self) -> Token:
        return self.tokens[self.pos]

    def peek(self, offset: int = 1) -> Token:
        idx = self.pos + offset
        if idx >= len(self.tokens):
            return self.tokens[-1]
        return self.tokens[idx]

    def advance(self) -> Token:
        tok = self.tokens[self.pos]
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return tok

    def match_sym(self, sym: str) -> bool:
        tok = self.cur()
        if tok.kind == "SYM" and tok.value == sym:
            self.advance()
            return True
        return False

    def expect_sym(self, sym: str) -> Token:
        tok = self.cur()
        if tok.kind == "SYM" and tok.value == sym:
            return self.advance()
        raise LuaParseError(f"Expected symbol {sym!r}, got {tok.kind}={tok.value!r} at offset {tok.start}")

    def parse_top_level(self) -> list[PlaceObjNode | DefineConstNode]:
        items: list[PlaceObjNode | DefineConstNode] = []
        while self.cur().kind != "EOF":
            tok = self.cur()
            if tok.kind == "SYM" and tok.value == ";":
                self.advance()
                continue
            if tok.kind == "IDENT" and tok.value == "PlaceObj":
                node = self._parse_call_or_primary()
                if isinstance(node, PlaceObjNode):
                    items.append(node)
                continue
            if tok.kind == "IDENT" and tok.value == "DefineConst":
                node = self._parse_call_or_primary()
                if isinstance(node, DefineConstNode):
                    items.append(node)
                continue
            if tok.kind == "IDENT" and tok.value == "local":
                self._skip_statement_line_or_block()
                continue
            if tok.kind == "IDENT" and tok.value in ("if", "for", "while", "repeat", "function"):
                self._skip_balanced_block()
                continue
            if tok.kind == "IDENT" and self.peek().kind == "SYM" and self.peek().value == "=":
                # Top-level assignment (e.g., variable = value)
                self.advance()  # ident
                self.advance()  # '='
                self._parse_expr()
                continue
            # Fallback: parse expression (e.g., LoadAllMapData(), ReturnData(), etc.)
            self._parse_expr()
        return items

    def parse_named_table(self, var_name: str) -> dict[Any, Any] | list[Any] | None:
        parts = [p for p in var_name.split(".") if p]
        if not parts:
            return None
        while self.cur().kind != "EOF":
            matched = True
            offset = 0
            for idx, part in enumerate(parts):
                tok = self.peek(offset)
                if tok.kind != "IDENT" or tok.value != part:
                    matched = False
                    break
                offset += 1
                if idx < len(parts) - 1:
                    dot = self.peek(offset)
                    if dot.kind != "SYM" or dot.value != ".":
                        matched = False
                        break
                    offset += 1
            if matched:
                eq = self.peek(offset)
                if eq.kind == "SYM" and eq.value == "=":
                    self.pos = min(self.pos + offset + 1, len(self.tokens) - 1)
                    val = self._parse_expr()
                    if isinstance(val, (dict, list)):
                        return val
                    return None
            self.advance()
        return None

    def _skip_statement_line_or_block(self) -> None:
        # Advance through `local ...` skipping any balanced block expressions inside
        self.advance()  # 'local'
        if self.cur().kind == "IDENT" and self.cur().value == "function":
            self._skip_balanced_block()
            return
        while self.cur().kind != "EOF":
            tok = self.cur()
            if tok.kind == "SYM" and tok.value == ";":
                self.advance()
                return
            if tok.kind == "IDENT" and tok.value in ("PlaceObj", "DefineConst", "local", "if", "for", "while", "repeat"):
                return
            if tok.kind == "IDENT" and tok.value == "function":
                self._capture_lua_function()
                continue
            if tok.kind == "SYM" and tok.value == "{":
                self._parse_table()
                continue
            self.advance()

    def _skip_balanced_block(self) -> None:
        tok = self.cur()
        if tok.value == "function":
            self._capture_lua_function()
            return
        depth = 0
        expect_loop_do = False
        while self.cur().kind != "EOF":
            t = self.cur()
            if t.kind == "IDENT":
                kw = t.value
                if kw == "function":
                    depth += 1
                elif kw == "if":
                    depth += 1
                elif kw in ("for", "while"):
                    depth += 1
                    expect_loop_do = True
                elif kw == "do":
                    if expect_loop_do:
                        expect_loop_do = False
                    else:
                        depth += 1
                elif kw == "repeat":
                    depth += 1
                elif kw in ("end", "until"):
                    depth -= 1
                    self.advance()
                    if depth <= 0:
                        return
                    continue
            self.advance()

    def _capture_lua_function(self) -> LuaFunction:
        start_tok = self.advance()  # consume 'function'
        start_off = start_tok.start
        depth = 1
        expect_loop_do = False
        while self.cur().kind != "EOF":
            t = self.cur()
            if t.kind == "IDENT":
                kw = t.value
                if kw == "function":
                    depth += 1
                elif kw == "if":
                    depth += 1
                elif kw in ("for", "while"):
                    depth += 1
                    expect_loop_do = True
                elif kw == "do":
                    if expect_loop_do:
                        expect_loop_do = False
                    else:
                        depth += 1
                elif kw == "repeat":
                    depth += 1
                elif kw == "end":
                    depth -= 1
                    if depth == 0:
                        end_tok = self.advance()
                        return LuaFunction(source=self.src[start_off : end_tok.end])
                elif kw == "until":
                    depth -= 1
                    if depth == 0:
                        end_tok = self.advance()
                        return LuaFunction(source=self.src[start_off : end_tok.end])
            self.advance()
        raise LuaParseError(f"Unterminated Lua function starting at offset {start_off}")

    def _parse_expr(self) -> Any:
        return self._parse_or()

    def _parse_or(self) -> Any:
        left = self._parse_and()
        while self.cur().kind == "IDENT" and self.cur().value == "or":
            self.advance()
            right = self._parse_and()
            if isinstance(left, LuaExpr) or isinstance(right, LuaExpr):
                left = LuaExpr(f"{_repr_val(left)} or {_repr_val(right)}")
            else:
                left = left if left not in (None, False) else right
        return left

    def _parse_and(self) -> Any:
        left = self._parse_cmp()
        while self.cur().kind == "IDENT" and self.cur().value == "and":
            self.advance()
            right = self._parse_cmp()
            if isinstance(left, LuaExpr) or isinstance(right, LuaExpr):
                left = LuaExpr(f"{_repr_val(left)} and {_repr_val(right)}")
            else:
                left = right if left not in (None, False) else left
        return left

    def _parse_cmp(self) -> Any:
        left = self._parse_bitor()
        while self.cur().kind == "SYM" and self.cur().value in ("==", "~=", "<", "<=", ">", ">="):
            op = self.advance().value
            right = self._parse_bitor()
            if isinstance(left, (int, float)) and isinstance(right, (int, float)):
                if op == "==":
                    left = left == right
                elif op == "~=":
                    left = left != right
                elif op == "<":
                    left = left < right
                elif op == "<=":
                    left = left <= right
                elif op == ">":
                    left = left > right
                elif op == ">=":
                    left = left >= right
            else:
                left = LuaExpr(f"{_repr_val(left)} {op} {_repr_val(right)}")
        return left

    def _parse_bitor(self) -> Any:
        left = self._parse_bitand()
        while self.cur().kind == "SYM" and self.cur().value in ("|", "~"):
            op = self.advance().value
            right = self._parse_bitand()
            if isinstance(left, int) and isinstance(right, int):
                left = (left | right) if op == "|" else (left ^ right)
            else:
                left = LuaExpr(f"{_repr_val(left)} {op} {_repr_val(right)}")
        return left

    def _parse_bitand(self) -> Any:
        left = self._parse_shift()
        while self.cur().kind == "SYM" and self.cur().value == "&":
            self.advance()
            right = self._parse_shift()
            if isinstance(left, int) and isinstance(right, int):
                left = left & right
            else:
                left = LuaExpr(f"{_repr_val(left)} & {_repr_val(right)}")
        return left

    def _parse_shift(self) -> Any:
        left = self._parse_concat()
        while self.cur().kind == "SYM" and self.cur().value in ("<<", ">>"):
            op = self.advance().value
            right = self._parse_concat()
            if isinstance(left, int) and isinstance(right, int):
                left = (left << right) if op == "<<" else (left >> right)
            else:
                left = LuaExpr(f"{_repr_val(left)} {op} {_repr_val(right)}")
        return left

    def _parse_concat(self) -> Any:
        left = self._parse_add()
        if self.cur().kind == "SYM" and self.cur().value == "..":
            self.advance()
            right = self._parse_concat()
            if isinstance(left, (str, int, float)) and isinstance(right, (str, int, float)):
                return f"{left}{right}"
            return LuaExpr(f"{_repr_val(left)} .. {_repr_val(right)}")
        return left

    def _parse_add(self) -> Any:
        left = self._parse_mul()
        while self.cur().kind == "SYM" and self.cur().value in ("+", "-"):
            op = self.advance().value
            right = self._parse_mul()
            ln, rn = _as_number(left), _as_number(right)
            if ln is not None and rn is not None:
                left = (ln + rn) if op == "+" else (ln - rn)
            else:
                left = LuaExpr(f"{_repr_val(left)} {op} {_repr_val(right)}")
        return left

    def _parse_mul(self) -> Any:
        left = self._parse_unary()
        while self.cur().kind == "SYM" and self.cur().value in ("*", "/", "//", "%"):
            op = self.advance().value
            right = self._parse_unary()
            ln, rn = _as_number(left), _as_number(right)
            if ln is not None and rn is not None and not (op in ("/", "//", "%") and rn == 0):
                if op == "*":
                    left = ln * rn
                elif op == "/":
                    if isinstance(ln, int) and isinstance(rn, int) and ln % rn == 0:
                        left = ln // rn
                    else:
                        left = ln / rn
                elif op == "//":
                    left = ln // rn
                elif op == "%":
                    left = ln % rn
            else:
                left = LuaExpr(f"{_repr_val(left)} {op} {_repr_val(right)}")
        return left

    def _parse_unary(self) -> Any:
        tok = self.cur()
        if tok.kind == "SYM" and tok.value == "-":
            self.advance()
            val = self._parse_unary()
            num = _as_number(val)
            if num is not None:
                return -num
            return LuaExpr(f"-{_repr_val(val)}")
        if tok.kind == "SYM" and tok.value == "+":
            self.advance()
            return self._parse_unary()
        if tok.kind == "SYM" and tok.value == "~":
            self.advance()
            val = self._parse_unary()
            return ~val if isinstance(val, int) else LuaExpr(f"~{_repr_val(val)}")
        if tok.kind == "SYM" and tok.value == "#":
            self.advance()
            val = self._parse_unary()
            return len(val) if isinstance(val, (list, dict, str)) else LuaExpr(f"#{_repr_val(val)}")
        if tok.kind == "IDENT" and tok.value == "not":
            self.advance()
            val = self._parse_unary()
            return val in (None, False)
        return self._parse_pow()

    def _parse_pow(self) -> Any:
        base = self._parse_call_or_primary()
        if self.cur().kind == "SYM" and self.cur().value == "^":
            self.advance()
            exp = self._parse_unary()
            bn, en = _as_number(base), _as_number(exp)
            if bn is not None and en is not None:
                return bn**en
            return LuaExpr(f"{_repr_val(base)} ^ {_repr_val(exp)}")
        return base

    def _parse_call_or_primary(self) -> Any:
        tok = self.cur()

        if tok.kind == "NUMBER":
            return self.advance().value
        if tok.kind == "STRING":
            return self.advance().value
        if tok.kind == "SYM" and tok.value == "{":
            return self._parse_table()
        if tok.kind == "SYM" and tok.value == "(":
            self.advance()
            val = self._parse_expr()
            self.expect_sym(")")
            return self._parse_postfix(val)
        if tok.kind == "SYM" and tok.value == "...":
            self.advance()
            return LuaExpr("...")
        if tok.kind == "IDENT":
            if tok.value == "nil":
                self.advance()
                return None
            if tok.value == "true":
                self.advance()
                return True
            if tok.value == "false":
                self.advance()
                return False
            if tok.value == "function":
                return self._capture_lua_function()
            if tok.value == "empty_table":
                self.advance()
                return {}
            if tok.value == "point20":
                self.advance()
                return LuaPoint(0, 0)

            name_parts = [self.advance().value]
            while self.cur().kind == "SYM" and self.cur().value == ".":
                self.advance()
                if self.cur().kind == "IDENT":
                    name_parts.append(self.advance().value)
                else:
                    break
            full_name = ".".join(name_parts)

            # Method call obj:method(...)
            if self.cur().kind == "SYM" and self.cur().value == ":":
                self.advance()
                method = self.advance().value if self.cur().kind == "IDENT" else ""
                args = self._parse_call_args()
                return LuaExpr(f"{full_name}:{method}({', '.join(_repr_val(a) for a in args)})")

            # Function call foo(...) or foo{...} or foo"..."
            if self.cur().kind == "SYM" and self.cur().value in ("(", "{"):
                if full_name == "PlaceObj":
                    return self._parse_place_obj()
                args = self._parse_call_args()
                val = _build_helper_call(full_name, args)
                return self._parse_postfix(val)
            if self.cur().kind == "STRING":
                str_arg = self.advance().value
                val = _build_helper_call(full_name, [str_arg])
                return self._parse_postfix(val)

            # Symbolic constant or table lookup
            if full_name in _SYMBOLIC_CONSTANTS:
                return _SYMBOLIC_CONSTANTS[full_name]
            val = LuaExpr(full_name)
            return self._parse_postfix(val)

        raise LuaParseError(f"Unexpected token {tok.kind}={tok.value!r} at offset {tok.start}")

    def _parse_postfix(self, val: Any) -> Any:
        while True:
            tok = self.cur()
            if tok.kind == "SYM" and tok.value == "[":
                self.advance()
                idx = self._parse_expr()
                self.expect_sym("]")
                val = LuaExpr(f"{_repr_val(val)}[{_repr_val(idx)}]")
                continue
            if tok.kind == "SYM" and tok.value == ".":
                self.advance()
                field_name = self.advance().value if self.cur().kind == "IDENT" else ""
                val = LuaExpr(f"{_repr_val(val)}.{field_name}")
                continue
            if tok.kind == "SYM" and tok.value == "(":
                args = self._parse_call_args()
                val = LuaExpr(f"{_repr_val(val)}({', '.join(_repr_val(a) for a in args)})")
                continue
            if tok.kind == "SYM" and tok.value == ":":
                self.advance()
                method = self.advance().value if self.cur().kind == "IDENT" else ""
                args = self._parse_call_args()
                val = LuaExpr(f"{_repr_val(val)}:{method}({', '.join(_repr_val(a) for a in args)})")
                continue
            break
        return val

    def _parse_call_args(self) -> list[Any]:
        if self.cur().kind == "SYM" and self.cur().value == "{":
            return [self._parse_table()]
        if self.cur().kind == "STRING":
            return [self.advance().value]
        self.expect_sym("(")
        args: list[Any] = []
        while not (self.cur().kind == "SYM" and self.cur().value == ")"):
            args.append(self._parse_expr())
            if not self.match_sym(","):
                break
        self.expect_sym(")")
        return args

    def _parse_place_obj(self) -> PlaceObjNode:
        """Parse PlaceObj('ClassName', { fields }[, { children }]) with dual table syntax."""
        self.expect_sym("(")
        cls_name = str(self._parse_expr())
        fields: dict[str, Any] = {}
        children: list[Any] = []
        if self.match_sym(","):
            tok = self.cur()
            if tok.kind == "SYM" and tok.value == "{":
                fields, children = self._parse_place_obj_table()
            else:
                other = self._parse_expr()
                if isinstance(other, dict):
                    fields = other
                elif isinstance(other, list):
                    children = other
            # Optional 3rd+ positional arguments (e.g., nested child node list in XDef/AmbientLife)
            while self.match_sym(","):
                if self.cur().kind == "SYM" and self.cur().value == ")":
                    break
                extra = self._parse_expr()
                if isinstance(extra, list):
                    children.extend(extra)
                elif extra is not None:
                    children.append(extra)
        self.expect_sym(")")
        return PlaceObjNode(class_name=cls_name, fields=fields, children=children)

    def _parse_place_obj_table(self) -> tuple[dict[str, Any], list[Any]]:
        self.expect_sym("{")
        fields: dict[str, Any] = {}
        children: list[Any] = []

        while not (self.cur().kind == "SYM" and self.cur().value == "}"):
            tok = self.cur()
            if tok.kind == "SYM" and tok.value in (",", ";"):
                self.advance()
                continue

            # [key] = value
            if tok.kind == "SYM" and tok.value == "[":
                self.advance()
                key = self._parse_expr()
                self.expect_sym("]")
                self.expect_sym("=")
                val = self._parse_expr()
                fields[str(key)] = val
                continue

            # ident = value
            if (
                tok.kind == "IDENT"
                and self.peek().kind == "SYM"
                and self.peek().value == "="
            ):
                key = self.advance().value
                self.advance()  # '='
                val = self._parse_expr()
                fields[key] = val
                continue

            # Haemimont ObjPropertyList paired syntax: 'Key', value
            if (
                tok.kind == "STRING"
                and tok.quote == "'"
                and self.peek().kind == "SYM"
                and self.peek().value == ","
                and self.peek(2).kind != "EOF"
                and not (self.peek(2).kind == "SYM" and self.peek(2).value == "}")
            ):
                key = self.advance().value
                self.advance()  # ','
                val = self._parse_expr()
                fields[key] = val
                continue

            # Positional child (e.g., nested PlaceObj('Effect_ModifyLabel', {...}))
            children.append(self._parse_expr())

        self.expect_sym("}")
        return fields, children

    def _parse_table(self) -> dict[Any, Any] | list[Any]:
        self.expect_sym("{")
        seq: list[Any] = []
        mapping: dict[Any, Any] = {}

        while not (self.cur().kind == "SYM" and self.cur().value == "}"):
            tok = self.cur()
            if tok.kind == "SYM" and tok.value in (",", ";"):
                self.advance()
                continue

            if tok.kind == "SYM" and tok.value == "[":
                self.advance()
                key = self._parse_expr()
                self.expect_sym("]")
                self.expect_sym("=")
                val = self._parse_expr()
                mapping[key] = val
                continue

            if (
                tok.kind == "IDENT"
                and self.peek().kind == "SYM"
                and self.peek().value == "="
            ):
                key = self.advance().value
                self.advance()  # '='
                val = self._parse_expr()
                mapping[key] = val
                continue

            seq.append(self._parse_expr())

        self.expect_sym("}")
        if mapping and seq:
            mapping["_items"] = seq
            return mapping
        if mapping:
            return mapping
        return seq


def parse_lua_file(source: str) -> list[PlaceObjNode | DefineConstNode]:
    """Parse a Haemimont Lua preset file into PlaceObj / DefineConst nodes."""
    tokens = tokenize_lua(source)
    return _LuaParser(source, tokens).parse_top_level()


def parse_lua_table_assignment(source: str, var_name: str) -> dict[Any, Any] | list[Any] | None:
    """Extract a top-level table assignment such as `MarsLocales = { ... }`."""
    tokens = tokenize_lua(source)
    return _LuaParser(source, tokens).parse_named_table(var_name)
