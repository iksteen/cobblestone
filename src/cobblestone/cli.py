from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import pylast
import typer

from cobblestone.config import (
    DEFAULT_CONFIG_PATH,
    add_account,
    get_service_keys,
    iter_accounts,
    load_config,
    remove_account,
    save_config,
    set_service_keys,
)
from cobblestone.rockbox import TagCache, parse_playback_log
from cobblestone.scrobble import build_scrobble_tracks, get_network, scrobble_tracks

app = typer.Typer(add_completion=False)
account_app = typer.Typer()
service_app = typer.Typer()
app.add_typer(account_app, name="account")
app.add_typer(service_app, name="service")

if TYPE_CHECKING:
    from cobblestone.config import Account
    from cobblestone.rockbox import PlaybackEntry
    from cobblestone.scrobble import ScrobbleTrack


def _filter_accounts(
    config: dict[str, object],
    service: str | None,
    username: str | None,
) -> list[Account]:
    return [
        account
        for account in iter_accounts(config, service=service)
        if username is None or account.username == username
    ]


def _load_playback_entries(playback_path: Path) -> list[PlaybackEntry]:
    entries = parse_playback_log(playback_path)
    if not entries:
        typer.echo("No playback entries found.")
        raise typer.Exit
    return entries


def _build_tracks(
    entries: list[PlaybackEntry],
    rockbox_dir: Path,
) -> tuple[list[ScrobbleTrack], list[str]]:
    tagcache = TagCache(rockbox_dir)
    try:
        return build_scrobble_tracks(entries, tagcache)
    finally:
        tagcache.close()


def _scrobble_for_accounts(
    config: dict[str, object],
    accounts: list[Account],
    tracks: list[ScrobbleTrack],
) -> int:
    failures = 0
    for account in accounts:
        keys = get_service_keys(config, account.service)
        if not keys:
            typer.echo(f"Missing API keys for {account.service}")
            failures += 1
            continue
        network = get_network(account.service, keys, account)
        try:
            scrobble_tracks(network, tracks)
            typer.echo(
                f"Scrobbled {len(tracks)} tracks to {account.service} for {account.username}"
            )
        except (pylast.WSError, pylast.NetworkError) as exc:
            typer.echo(f"Failed scrobbling to {account.service}: {exc}")
            failures += 1
    return failures


@service_app.command("set-keys")
def set_keys(
    service: Annotated[str, typer.Argument(help="lastfm or librefm")],
    api_key: Annotated[str, typer.Option(help="API key")],
    api_secret: Annotated[str, typer.Option(help="API secret")],
    config_path: Annotated[
        Path, typer.Option(help="Config file path")
    ] = DEFAULT_CONFIG_PATH,
) -> None:
    config = load_config(config_path)
    set_service_keys(config, service, api_key, api_secret)
    save_config(config, config_path)
    typer.echo(f"Saved API keys for {service} in {config_path}")


@account_app.command("add")
def account_add(
    service: Annotated[str, typer.Argument(help="lastfm or librefm")],
    username: Annotated[str, typer.Option(help="Account username")],
    password: Annotated[
        str,
        typer.Option(prompt=True, hide_input=True, confirmation_prompt=True),
    ],
    config_path: Annotated[
        Path, typer.Option(help="Config file path")
    ] = DEFAULT_CONFIG_PATH,
) -> None:
    config = load_config(config_path)
    add_account(config, service, username, password)
    save_config(config, config_path)
    typer.echo(f"Saved {service} account for {username} in {config_path}")


@account_app.command("remove")
def account_remove(
    service: Annotated[str, typer.Argument(help="lastfm or librefm")],
    username: Annotated[str, typer.Option(help="Account username")],
    config_path: Annotated[
        Path, typer.Option(help="Config file path")
    ] = DEFAULT_CONFIG_PATH,
) -> None:
    config = load_config(config_path)
    removed = remove_account(config, service, username)
    if not removed:
        typer.echo(f"No account found for {service} {username}")
        raise typer.Exit(code=1)
    save_config(config, config_path)
    typer.echo(f"Removed {service} account for {username}")


@account_app.command("list")
def account_list(
    service: Annotated[str | None, typer.Option(help="Filter by service")] = None,
    config_path: Annotated[
        Path, typer.Option(help="Config file path")
    ] = DEFAULT_CONFIG_PATH,
) -> None:
    config = load_config(config_path)
    accounts = list(iter_accounts(config, service=service))
    if not accounts:
        typer.echo("No accounts configured.")
        raise typer.Exit
    for account in accounts:
        typer.echo(f"{account.service}\t{account.username}")


@app.command()
def scrobble(  # noqa: PLR0913
    rockbox_dir: Annotated[
        Path, typer.Option(help="Path to the .rockbox directory")
    ] = Path(".rockbox"),
    playback_log: Annotated[
        Path | None, typer.Option(help="Optional path to playback.log")
    ] = None,
    service: Annotated[str | None, typer.Option(help="Limit to one service")] = None,
    username: Annotated[str | None, typer.Option(help="Limit to one username")] = None,
    config_path: Annotated[
        Path, typer.Option(help="Config file path")
    ] = DEFAULT_CONFIG_PATH,
    truncate: Annotated[
        bool | None, typer.Option(help="Truncate playback.log after success")
    ] = None,
    dry_run: Annotated[
        bool | None, typer.Option(help="Parse and report without scrobbling")
    ] = None,
) -> None:
    config = load_config(config_path)
    accounts = _filter_accounts(config, service, username)
    if not accounts:
        typer.echo("No matching accounts configured.")
        raise typer.Exit(code=1)

    playback_path = playback_log or rockbox_dir / "playback.log"
    if not playback_path.exists():
        typer.echo(f"Missing playback log at {playback_path}")
        raise typer.Exit(code=1)

    truncate = True if truncate is None else truncate
    dry_run = False if dry_run is None else dry_run
    entries = _load_playback_entries(playback_path)
    tracks, missing = _build_tracks(entries, rockbox_dir)

    if missing:
        typer.echo(f"Missing metadata for {len(missing)} paths")
    if not tracks:
        typer.echo("No scrobble-eligible tracks found.")
        raise typer.Exit

    if dry_run:
        typer.echo(f"Would scrobble {len(tracks)} tracks.")
        raise typer.Exit

    failures = _scrobble_for_accounts(config, accounts, tracks)

    if failures == 0 and truncate:
        playback_path.write_text("", encoding="utf-8")
        typer.echo(f"Truncated {playback_path}")
    elif failures > 0:
        typer.echo("Keeping playback.log due to scrobble failures.")
