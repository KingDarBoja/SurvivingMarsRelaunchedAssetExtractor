"""Minimal pure-Python Lua 5.3 bytecode decoder for Packs/Data.fpk MapData/*.lua."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Any

from smr_extractor.core.lua_parser import LuaBox, LuaColor, LuaPoint, LuaRange, LuaSet

LUAC_SIGNATURE = b"\x1bLua"
LUAC_VERSION_53 = 0x53
LUAC_FORMAT = 0x00
LUAC_DATA = b"\x19\x93\r\n\x1a\n"
LUAC_INT_CHECK = 0x5678
LUAC_NUM_CHECK = 370.5

# Lua 5.3 opcodes needed for DefineMapData bytecode evaluation
OP_MOVE = 0
OP_LOADK = 1
OP_LOADKX = 2
OP_LOADBOOL = 3
OP_LOADNIL = 4
OP_GETTABUP = 6
OP_GETTABLE = 7
OP_SETTABLE = 10
OP_NEWTABLE = 11
OP_UNM = 19
OP_CALL = 36
OP_RETURN = 38
OP_SETLIST = 43
OP_EXTRAARG = 46

FPF = 50  # Lua 5.3 LFIELDS_PER_FLUSH


class LuacDecodeError(RuntimeError):
    """Raised when a compiled Lua 5.3 MapData chunk cannot be decoded."""


@dataclass(slots=True)
class _LuaProto:
    source: str | None
    code: list[int]
    constants: list[Any]
    max_stack: int


class _LuaTable:
    """Lightweight Lua table preserving both array and hash entries."""

    def __init__(self) -> None:
        self._data: dict[Any, Any] = {}

    def __getitem__(self, key: Any) -> Any:
        return self._data.get(key)

    def __setitem__(self, key: Any, value: Any) -> None:
        self._data[key] = value

    def to_python(self) -> Any:
        if not self._data:
            return {}
        keys = list(self._data.keys())
        if all(isinstance(k, int) and not isinstance(k, bool) for k in keys):
            int_keys = sorted(keys)
            if int_keys[0] == 1 and int_keys[-1] == len(int_keys):
                return [self._convert(self._data[i]) for i in int_keys]
        return {str(k): self._convert(v) for k, v in self._data.items()}

    @staticmethod
    def _convert(val: Any) -> Any:
        if isinstance(val, _LuaTable):
            return val.to_python()
        if isinstance(val, LuaPoint):
            d: dict[str, Any] = {"x": val.x, "y": val.y}
            if val.z is not None:
                d["z"] = val.z
            return d
        if isinstance(val, LuaBox):
            return {
                "min_x": val.min_x,
                "min_y": val.min_y,
                "max_x": val.max_x,
                "max_y": val.max_y,
            }
        if isinstance(val, LuaRange):
            return {"from": val.from_, "to": val.to}
        if isinstance(val, LuaSet):
            return list(val.items)
        if isinstance(val, LuaColor):
            return {"r": val.r, "g": val.g, "b": val.b, "a": val.a}
        return val


class _ChunkReader:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0

    def read(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise LuacDecodeError(f"Unexpected EOF at offset {self.pos} (need {n} bytes)")
        out = self.data[self.pos : self.pos + n]
        self.pos += n
        return out

    def u8(self) -> int:
        return self.read(1)[0]

    def u32(self) -> int:
        return struct.unpack("<I", self.read(4))[0]

    def i64(self) -> int:
        return struct.unpack("<q", self.read(8))[0]

    def f64(self) -> float:
        return struct.unpack("<d", self.read(8))[0]

    def u64(self) -> int:
        return struct.unpack("<Q", self.read(8))[0]

    def read_string(self) -> str | None:
        size = self.u8()
        if size == 0xFF:
            size = self.u64()
        if size == 0:
            return None
        raw = self.read(size - 1)
        return raw.decode("utf-8", errors="replace")


def _parse_proto(reader: _ChunkReader) -> _LuaProto:
    source = reader.read_string()
    _linedef = reader.u32()
    _lastlinedef = reader.u32()
    _numparams = reader.u8()
    _is_vararg = reader.u8()
    max_stack = reader.u8()

    sizecode = reader.u32()
    code = [reader.u32() for _ in range(sizecode)]

    sizek = reader.u32()
    constants: list[Any] = []
    for _ in range(sizek):
        ktype = reader.u8()
        if ktype == 0x00:
            constants.append(None)
        elif ktype == 0x01:
            constants.append(reader.u8() != 0)
        elif ktype == 0x03:
            constants.append(reader.f64())
        elif ktype == 0x13:
            constants.append(reader.i64())
        elif ktype in (0x04, 0x14):
            constants.append(reader.read_string())
        else:
            raise LuacDecodeError(f"Unsupported Lua 5.3 constant tag {ktype:#x}")

    sizeup = reader.u32()
    reader.read(sizeup * 2)  # instack, idx pairs

    sizep = reader.u32()
    if sizep > 0:
        raise LuacDecodeError(f"Unexpected nested prototypes ({sizep}) in MapData chunk")

    return _LuaProto(source=source, code=code, constants=constants, max_stack=max_stack)


def decode_luac_mapdata(raw: bytes, filename: str = "<unknown>") -> dict[str, Any]:
    """Decode a compiled Lua 5.3 MapData/*.lua bytecode chunk into a dict."""
    reader = _ChunkReader(raw)
    sig = reader.read(4)
    if sig != LUAC_SIGNATURE:
        raise LuacDecodeError(f"{filename}: invalid Lua bytecode signature {sig!r}")
    version = reader.u8()
    fmt = reader.u8()
    data_check = reader.read(6)
    if version != LUAC_VERSION_53 or fmt != LUAC_FORMAT or data_check != LUAC_DATA:
        raise LuacDecodeError(
            f"{filename}: unsupported Lua header (ver={version:#x}, fmt={fmt:#x})"
        )

    int_sz, size_t_sz, inst_sz = reader.u8(), reader.u8(), reader.u8()
    # Note: Haemimont strips separate lua_Integer/lua_Number size bytes in some headers;
    # verified exact layout from Packs/Data.fpk: 3 size bytes + 8-byte LUAC_INT + 8-byte LUAC_NUM.
    if (int_sz, size_t_sz, inst_sz) != (4, 4, 8):
        raise LuacDecodeError(
            f"{filename}: unexpected Haemimont Lua 5.3 sizes {(int_sz, size_t_sz, inst_sz)}"
        )

    luac_int = reader.i64()
    luac_num = reader.f64()
    if luac_int != LUAC_INT_CHECK or luac_num != LUAC_NUM_CHECK:
        raise LuacDecodeError(
            f"{filename}: header integrity check failed (int={luac_int:#x}, num={luac_num})"
        )

    _size_upvalues = reader.u8()
    proto = _parse_proto(reader)

    captured: list[dict[str, Any]] = []

    def _fn_define_map_data(tbl: Any) -> None:
        if isinstance(tbl, _LuaTable):
            captured.append(tbl.to_python())
        elif isinstance(tbl, dict):
            captured.append(tbl)

    def _fn_point(*args: Any) -> LuaPoint:
        if len(args) >= 3:
            return LuaPoint(args[0], args[1], args[2])
        if len(args) == 2:
            return LuaPoint(args[0], args[1])
        return LuaPoint(0, 0)

    def _fn_box(*args: Any) -> LuaBox:
        if len(args) >= 4:
            return LuaBox(args[0], args[1], args[2], args[3])
        return LuaBox(0, 0, 0, 0)

    def _fn_range(*args: Any) -> LuaRange:
        if len(args) >= 2:
            return LuaRange(args[0], args[1])
        if len(args) == 1:
            return LuaRange(args[0], args[0])
        return LuaRange(0, 0)

    def _fn_set(*args: Any) -> LuaSet:
        return LuaSet(items=[str(a) for a in args])

    def _fn_rgba(*args: Any) -> LuaColor:
        return LuaColor(
            int(args[0]) if len(args) > 0 else 0,
            int(args[1]) if len(args) > 1 else 0,
            int(args[2]) if len(args) > 2 else 0,
            int(args[3]) if len(args) > 3 else 255,
        )

    def _fn_place_obj(*args: Any) -> dict[str, Any]:
        cls_name = str(args[0]) if args else "Unknown"
        out: dict[str, Any] = {"class": cls_name}
        if len(args) >= 2 and isinstance(args[1], _LuaTable):
            body = args[1].to_python()
            if isinstance(body, dict):
                out.update(body)
            elif isinstance(body, list):
                out["_items"] = body
        elif len(args) >= 2 and isinstance(args[1], dict):
            out.update(args[1])
        return out

    env: dict[str, Any] = {
        "DefineMapData": _fn_define_map_data,
        "PlaceObj": _fn_place_obj,
        "point": _fn_point,
        "box": _fn_box,
        "range": _fn_range,
        "set": _fn_set,
        "RGB": _fn_rgba,
        "RGBA": _fn_rgba,
        "T": lambda *a: a[1] if len(a) >= 2 else (a[0] if a else ""),
        "Untranslated": lambda *a: a[0] if a else "",
    }

    stack_size = max(proto.max_stack + 8, 64)
    regs: list[Any] = [None] * stack_size
    top = 0
    consts = proto.constants

    def rk(val: int) -> Any:
        if val & 0x100:
            return consts[val & 0xFF]
        return regs[val]

    pc = 0
    code = proto.code
    n_code = len(code)
    while pc < n_code:
        inst = code[pc]
        pc += 1
        op = inst & 0x3F
        a = (inst >> 6) & 0xFF
        c = (inst >> 14) & 0x1FF
        b = (inst >> 23) & 0x1FF
        bx = (inst >> 14) & 0x3FFFF

        if op == OP_MOVE:
            regs[a] = regs[b]
        elif op == OP_LOADK:
            regs[a] = consts[bx]
        elif op == OP_LOADKX:
            extra = code[pc]
            pc += 1
            if (extra & 0x3F) != OP_EXTRAARG:
                raise LuacDecodeError(f"{filename}: expected EXTRAARG after LOADKX")
            regs[a] = consts[(extra >> 6) & 0x3FFFFFF]
        elif op == OP_LOADBOOL:
            regs[a] = b != 0
            if c != 0:
                pc += 1
        elif op == OP_LOADNIL:
            for r in range(a, a + b + 1):
                regs[r] = None
        elif op == OP_GETTABUP:
            key = rk(c)
            regs[a] = env.get(key)
        elif op == OP_GETTABLE:
            tbl = regs[b]
            key = rk(c)
            regs[a] = tbl[key] if isinstance(tbl, (_LuaTable, dict)) else None
        elif op == OP_SETTABLE:
            tbl = regs[a]
            if not isinstance(tbl, _LuaTable):
                raise LuacDecodeError(f"{filename}: SETTABLE on non-table at pc={pc - 1}")
            tbl[rk(b)] = rk(c)
        elif op == OP_NEWTABLE:
            regs[a] = _LuaTable()
        elif op == OP_UNM:
            regs[a] = -regs[b]
        elif op == OP_CALL:
            fn = regs[a]
            if not callable(fn):
                raise LuacDecodeError(f"{filename}: CALL on non-callable {fn!r} at pc={pc - 1}")
            if b == 0:
                args = regs[a + 1 : top]
            else:
                args = regs[a + 1 : a + b]
            ret = fn(*args)
            if c == 0:
                regs[a] = ret
                top = a + 1
            elif c == 1:
                pass
            else:
                regs[a] = ret
                for r in range(a + 1, a + c - 1):
                    regs[r] = None
        elif op == OP_SETLIST:
            tbl = regs[a]
            if not isinstance(tbl, _LuaTable):
                raise LuacDecodeError(f"{filename}: SETLIST on non-table at pc={pc - 1}")
            count = b if b != 0 else (top - a - 1)
            batch = c
            if batch == 0:
                extra = code[pc]
                pc += 1
                batch = (extra >> 6) & 0x3FFFFFF
            base_idx = (batch - 1) * FPF
            for i in range(1, count + 1):
                tbl[base_idx + i] = regs[a + i]
            if b == 0:
                top = a + 1
        elif op == OP_RETURN:
            break
        else:
            raise LuacDecodeError(f"{filename}: unhandled Lua 5.3 opcode {op} at pc={pc - 1}")

    if not captured:
        raise LuacDecodeError(f"{filename}: chunk did not invoke DefineMapData")
    return captured[0]
