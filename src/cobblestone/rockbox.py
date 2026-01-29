from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path
    from typing import BinaryIO

TAGCACHE_MAGIC = 0x54434810

TAG_ARTIST = 0
TAG_ALBUM = 1
TAG_GENRE = 2
TAG_TITLE = 3
TAG_FILENAME = 4
TAG_COMPOSER = 5
TAG_COMMENT = 6
TAG_ALBUMARTIST = 7
TAG_GROUPING = 8
TAG_YEAR = 9
TAG_DISCNUMBER = 10
TAG_TRACKNUMBER = 11
TAG_VIRT_CANONICALARTIST = 12
TAG_BITRATE = 13
TAG_LENGTH = 14
TAG_PLAYCOUNT = 15
TAG_RATING = 16
TAG_PLAYTIME = 17
TAG_LASTPLAYED = 18
TAG_COMMITID = 19
TAG_MTIME = 20
TAG_LASTELAPSED = 21
TAG_LASTOFFSET = 22

TAG_COUNT = 23

TAGCACHE_HEADER_SIZE = 12
TAGFILE_ENTRY_HEADER_SIZE = 8
PLAYBACK_LOG_PARTS = 4


@dataclass(frozen=True)
class PlaybackEntry:
    timestamp: int
    elapsed_ms: int
    total_ms: int
    path: str


@dataclass(frozen=True)
class TrackInfo:
    artist: str
    title: str
    album: str | None
    duration_seconds: int


class TagCache:
    def __init__(self, rockbox_dir: Path) -> None:
        self.rockbox_dir = rockbox_dir
        self.master_path = rockbox_dir / "database_idx.tcd"
        if not self.master_path.exists():
            msg = f"Missing tagcache file: {self.master_path}"
            raise FileNotFoundError(msg)
        self._endian = self._detect_endian(self.master_path)
        self._entry_size = (TAG_COUNT + 1) * 4
        self._master_header_size = 24
        self._path_index: dict[str, int] | None = None
        self._tag_files: dict[int, BinaryIO] = {}

    def close(self) -> None:
        for handle in self._tag_files.values():
            handle.close()
        self._tag_files.clear()

    def _detect_endian(self, path: Path) -> str:
        with path.open("rb") as handle:
            magic_bytes = handle.read(4)
        if struct.unpack("<I", magic_bytes)[0] == TAGCACHE_MAGIC:
            return "<"
        if struct.unpack(">I", magic_bytes)[0] == TAGCACHE_MAGIC:
            return ">"
        msg = f"Unrecognized tagcache magic in {path}"
        raise ValueError(msg)

    def _open_tag_file(self, tag: int) -> BinaryIO:
        if tag in self._tag_files:
            return self._tag_files[tag]
        path = self.rockbox_dir / f"database_{tag}.tcd"
        handle = path.open("rb")
        self._tag_files[tag] = handle
        return handle

    def _read_header(self, handle: BinaryIO) -> tuple[int, int, int]:
        header = handle.read(TAGCACHE_HEADER_SIZE)
        if len(header) != TAGCACHE_HEADER_SIZE:
            msg = "Short read when parsing tagcache header"
            raise ValueError(msg)
        magic, data_size, entry_count = struct.unpack(f"{self._endian}III", header)
        return magic, data_size, entry_count

    def _read_tag_string(self, tag: int, seek: int) -> str | None:
        if seek <= 0:
            return None
        handle = self._open_tag_file(tag)
        handle.seek(seek)
        entry = handle.read(TAGFILE_ENTRY_HEADER_SIZE)
        if len(entry) != TAGFILE_ENTRY_HEADER_SIZE:
            return None
        tag_length, _idx_id = struct.unpack(f"{self._endian}II", entry)
        if tag_length <= 0:
            return None
        data = handle.read(tag_length)
        if not data:
            return None
        return data.split(b"\x00", 1)[0].decode("utf-8", errors="replace")

    def _load_path_index(self) -> dict[str, int]:
        if self._path_index is not None:
            return self._path_index
        handle = self._open_tag_file(TAG_FILENAME)
        handle.seek(0)
        magic, _data_size, entry_count = self._read_header(handle)
        if magic != TAGCACHE_MAGIC:
            msg = "Tagcache filename index has invalid header"
            raise ValueError(msg)
        index: dict[str, int] = {}
        for _ in range(entry_count):
            entry = handle.read(TAGFILE_ENTRY_HEADER_SIZE)
            if len(entry) != TAGFILE_ENTRY_HEADER_SIZE:
                break
            tag_length, idx_id = struct.unpack(f"{self._endian}II", entry)
            if tag_length <= 0:
                continue
            data = handle.read(tag_length)
            path = data.split(b"\x00", 1)[0].decode("utf-8", errors="replace")
            index[path] = idx_id
        self._path_index = index
        return index

    def find_idx_id(self, path: str) -> int | None:
        return self._load_path_index().get(path)

    def get_track_info(self, path: str) -> TrackInfo | None:
        idx_id = self.find_idx_id(path)
        if idx_id is None:
            return None
        entry = self._read_index_entry(idx_id)
        artist = self._read_tag_string(TAG_ARTIST, entry[TAG_ARTIST]) or ""
        title = self._read_tag_string(TAG_TITLE, entry[TAG_TITLE]) or ""
        album = self._read_tag_string(TAG_ALBUM, entry[TAG_ALBUM])
        duration_ms = max(0, entry[TAG_LENGTH])
        duration_seconds = max(0, duration_ms // 1000)
        if not artist or not title:
            return None
        return TrackInfo(
            artist=artist,
            title=title,
            album=album if album else None,
            duration_seconds=duration_seconds,
        )

    def _read_index_entry(self, idx_id: int) -> list[int]:
        with self.master_path.open("rb") as handle:
            offset = self._master_header_size + (idx_id * self._entry_size)
            handle.seek(offset)
            raw = handle.read(self._entry_size)
        if len(raw) != self._entry_size:
            msg = f"Short read for index entry {idx_id}"
            raise ValueError(msg)
        fmt = f"{self._endian}" + ("i" * (TAG_COUNT + 1))
        return list(struct.unpack(fmt, raw))


def parse_playback_log(path: Path) -> list[PlaybackEntry]:
    entries: list[PlaybackEntry] = []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for raw_line in handle:
            cleaned = raw_line.strip()
            if not cleaned or cleaned.startswith("#"):
                continue
            parts = cleaned.split(":", 3)
            if len(parts) != PLAYBACK_LOG_PARTS:
                continue
            try:
                timestamp = int(parts[0])
                elapsed_ms = int(parts[1])
                total_ms = int(parts[2])
            except ValueError:
                continue
            entries.append(
                PlaybackEntry(
                    timestamp=timestamp,
                    elapsed_ms=elapsed_ms,
                    total_ms=total_ms,
                    path=parts[3],
                )
            )
    return entries
