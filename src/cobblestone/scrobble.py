from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Iterable

import pylast

if TYPE_CHECKING:
    from cobblestone.config import Account, ServiceKeys
    from cobblestone.rockbox import PlaybackEntry, TagCache

MIN_TRACK_SECONDS = 30


class ScrobbleNetwork(Protocol):
    def scrobble(
        self,
        *,
        artist: str,
        title: str,
        album: str | None,
        timestamp: int,
        duration: int | None,
    ) -> None: ...


@dataclass(frozen=True)
class ScrobbleTrack:
    artist: str
    title: str
    album: str | None
    timestamp: int
    duration: int
    source_path: str


def build_scrobble_tracks(
    playback_entries: Iterable[PlaybackEntry],
    tagcache: TagCache,
) -> tuple[list[ScrobbleTrack], list[str]]:
    tracks: list[ScrobbleTrack] = []
    missing: list[str] = []
    for entry in playback_entries:
        if not _is_scrobble_eligible(entry):
            continue
        info = tagcache.get_track_info(entry.path)
        if info is None:
            missing.append(entry.path)
            continue
        tracks.append(
            ScrobbleTrack(
                artist=info.artist,
                title=info.title,
                album=info.album,
                timestamp=entry.timestamp,
                duration=info.duration_seconds,
                source_path=entry.path,
            )
        )
    return tracks, missing


def _is_scrobble_eligible(entry: PlaybackEntry) -> bool:
    if entry.total_ms <= 0:
        return False
    total_seconds = entry.total_ms / 1000
    elapsed_seconds = entry.elapsed_ms / 1000
    if total_seconds < MIN_TRACK_SECONDS:
        return False
    min_played = min(total_seconds / 2, 240)
    return elapsed_seconds >= min_played


def get_network(service: str, keys: ServiceKeys, account: Account) -> ScrobbleNetwork:
    if service == "lastfm":
        return pylast.LastFMNetwork(
            api_key=keys.api_key,
            api_secret=keys.api_secret,
            username=account.username,
            password_hash=account.password_md5,
        )
    if service == "librefm":
        return pylast.LibreFMNetwork(
            api_key=keys.api_key,
            api_secret=keys.api_secret,
            username=account.username,
            password_hash=account.password_md5,
        )
    msg = f"Unsupported service: {service}"
    raise ValueError(msg)


def scrobble_tracks(
    network: ScrobbleNetwork,
    tracks: Iterable[ScrobbleTrack],
) -> None:
    for track in tracks:
        network.scrobble(
            artist=track.artist,
            title=track.title,
            album=track.album,
            timestamp=track.timestamp,
            duration=track.duration or None,
        )
