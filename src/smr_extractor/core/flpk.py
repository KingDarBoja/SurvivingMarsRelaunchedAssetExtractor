"""Native read-only reader for Haemimont FLPK v1 (.fpk) archives with chunked ZSTD."""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

FLPK_MAGIC = b"FLPK"
FLPK_HEADER_STRUCT = struct.Struct("<4sIIQIII")
FLPK_HEADER_SIZE = FLPK_HEADER_STRUCT.size  # 32 bytes

FLAG_DIR = 0x01
FLAG_FILE_UNCOMPRESSED = 0x10
FLAG_COMPRESSED = 0x20  # bit flag; compressed files typically carry 0x30

ZSTD_CHUNK_MAGIC = b"ZSTD"
ZSTD_FRAME_MAGIC = b"\x28\xb5\x2f\xfd"
ZSTD_HEADER_STRUCT = struct.Struct("<4sII")

# ZSTD backend: Python 3.14 stdlib compression.zstd, else zstandard package
_ZSTD_BACKEND = None
try:
    from compression import zstd as _stdlib_zstd  # type: ignore[import-not-found]

    def _decompress_zstd(data: bytes) -> bytes:
        return _stdlib_zstd.decompress(data)

    _ZSTD_BACKEND = "stdlib"
except ImportError:
    import zstandard as _zstandard

    _decompressor = _zstandard.ZstdDecompressor()

    def _decompress_zstd(data: bytes) -> bytes:
        return _decompressor.decompress(data)

    _ZSTD_BACKEND = "zstandard"


@dataclass(frozen=True, slots=True)
class FLPKEntry:
    """Metadata for a single file entry inside an FLPK v1 archive."""

    path: str
    offset: int
    size: int
    flags: int

    @property
    def is_compressed(self) -> bool:
        return bool(self.flags & FLAG_COMPRESSED)


class FLPKError(RuntimeError):
    """Raised when an FLPK archive header, directory, or payload is invalid."""


def decompress_zstd_chunks(raw: bytes) -> bytes:
    """Decompress an FLPK chunked ZSTD payload into raw file bytes."""
    if len(raw) < ZSTD_HEADER_STRUCT.size:
        raise FLPKError("Truncated ZSTD chunk header in FLPK payload")
    cmagic, uncomp_size, chunk_size = ZSTD_HEADER_STRUCT.unpack_from(raw, 0)
    if cmagic != ZSTD_CHUNK_MAGIC:
        raise FLPKError(f"Expected ZSTD chunk magic, got {cmagic!r}")
    if uncomp_size == 0:
        return b""
    if chunk_size == 0:
        raise FLPKError("Invalid ZSTD chunk_size of 0")

    n_chunks = math.ceil(uncomp_size / chunk_size)
    table_end = ZSTD_HEADER_STRUCT.size + n_chunks * 4
    if len(raw) < table_end:
        raise FLPKError("Truncated ZSTD chunk offset table")

    offsets = struct.unpack_from(f"<{n_chunks}I", raw, ZSTD_HEADER_STRUCT.size)
    out = bytearray()
    for i in range(n_chunks):
        start = offsets[i]
        end = offsets[i + 1] if i + 1 < n_chunks else len(raw)
        if start > end or end > len(raw):
            raise FLPKError(f"Invalid ZSTD chunk bounds [{start}:{end}] for length {len(raw)}")
        chunk = raw[start:end]
        if chunk[:4] == ZSTD_FRAME_MAGIC:
            out.extend(_decompress_zstd(chunk))
        else:
            out.extend(chunk)

    if len(out) != uncomp_size:
        raise FLPKError(
            f"Decompressed size mismatch: expected {uncomp_size} bytes, got {len(out)}"
        )
    return bytes(out)


class FLPKArchive:
    """Random-access reader for Haemimont FLPK v1 (.fpk) archive files."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._fh: BinaryIO | None = None
        self._entries: dict[str, FLPKEntry] = {}
        self._entries_lower: dict[str, FLPKEntry] = {}
        self.version: int = 0
        self.dir_offset: int = 0
        self.dir_size: int = 0
        self.root_dir_size: int = 0
        self._open_and_index()

    def _open_and_index(self) -> None:
        if not self.path.is_file():
            raise FileNotFoundError(f"FLPK archive not found: {self.path}")
        fh = self.path.open("rb")
        self._fh = fh
        hdr = fh.read(FLPK_HEADER_SIZE)
        if len(hdr) < FLPK_HEADER_SIZE:
            fh.close()
            self._fh = None
            raise FLPKError(f"Truncated FLPK header in {self.path}")

        magic, header_size, version, dir_offset, dir_size, root_dir_size, _reserved = (
            FLPK_HEADER_STRUCT.unpack(hdr)
        )
        if magic != FLPK_MAGIC:
            fh.close()
            self._fh = None
            raise FLPKError(f"Invalid FLPK magic {magic!r} in {self.path}")
        if header_size != FLPK_HEADER_SIZE:
            fh.close()
            self._fh = None
            raise FLPKError(f"Unsupported FLPK header_size={header_size} in {self.path}")

        self.version = version
        self.dir_offset = dir_offset
        self.dir_size = dir_size
        self.root_dir_size = root_dir_size

        fh.seek(dir_offset)
        dir_buf = fh.read(dir_size)
        if len(dir_buf) < dir_size:
            fh.close()
            self._fh = None
            raise FLPKError(f"Truncated FLPK directory table in {self.path}")

        self._walk_dir(dir_buf, 0, root_dir_size, "")

    def _walk_dir(self, buf: bytes, offset: int, size: int, prefix: str) -> None:
        pos = offset
        end = offset + size
        if end > len(buf):
            raise FLPKError(
                f"FLPK directory slice [{offset}:{end}] exceeds buffer length {len(buf)}"
            )
        while pos < end:
            if pos + 12 > end:
                raise FLPKError(f"Truncated FLPK directory entry at {pos}")
            val = int.from_bytes(buf[pos : pos + 6], "little")
            flags = buf[pos + 6]
            name_len = buf[pos + 7]
            entry_size = struct.unpack_from("<I", buf, pos + 8)[0]
            name_end = pos + 12 + name_len
            if name_end + 4 > end:
                raise FLPKError(f"Truncated FLPK entry name at {pos}")
            name = buf[pos + 12 : name_end].decode("utf-8", errors="replace")
            pos = name_end + 4
            full_path = f"{prefix}/{name}" if prefix else name
            if flags & FLAG_DIR:
                self._walk_dir(buf, val, entry_size, full_path)
            else:
                entry = FLPKEntry(path=full_path, offset=val, size=entry_size, flags=flags)
                self._entries[full_path] = entry
                self._entries_lower[full_path.lower()] = entry

    def __enter__(self) -> FLPKArchive:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None

    def __len__(self) -> int:
        return len(self._entries)

    def list_entries(self) -> list[FLPKEntry]:
        """Return all file entries sorted by archive path."""
        return sorted(self._entries.values(), key=lambda e: e.path.lower())

    def has(self, name: str) -> bool:
        return name in self._entries

    def find(self, name: str) -> FLPKEntry | None:
        """Case-insensitive lookup accepting forward or backslashes."""
        normalized = name.replace("\\", "/").lstrip("/")
        entry = self._entries.get(normalized)
        if entry is not None:
            return entry
        return self._entries_lower.get(normalized.lower())

    def read_bytes(self, name_or_entry: str | FLPKEntry) -> bytes:
        """Read and decompress a file entry into raw bytes."""
        if self._fh is None:
            raise FLPKError("FLPK archive is closed")
        if isinstance(name_or_entry, FLPKEntry):
            entry = name_or_entry
        else:
            found = self.find(name_or_entry)
            if found is None:
                raise KeyError(f"Entry not found in {self.path.name}: {name_or_entry}")
            entry = found

        self._fh.seek(entry.offset)
        raw = self._fh.read(entry.size)
        if len(raw) < entry.size:
            raise FLPKError(
                f"Truncated FLPK file data for {entry.path}: got {len(raw)}/{entry.size}"
            )
        if entry.is_compressed:
            return decompress_zstd_chunks(raw)
        return raw

    def read_text(self, name_or_entry: str | FLPKEntry, encoding: str = "utf-8") -> str:
        """Read a file entry as decoded text."""
        return self.read_bytes(name_or_entry).decode(encoding, errors="replace")
