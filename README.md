Cobblestone
===========

Cobblestone is a CLI that scrobbles Rockbox playback history to Last.fm or
Libre.fm without using the Rockbox Last.fm plugin. It parses `playback.log`,
looks up metadata in the Rockbox tagcache database, and submits scrobbles via
`pylast`.

Requirements
------------

- Python 3.12+
- A Rockbox `.rockbox` directory with `playback.log` and tagcache files
  (`database_idx.tcd`, `database_4.tcd`, etc.)
- API keys for Last.fm or Libre.fm

Install
-------

This project uses `uv`. From the repo root:

```bash
uv sync
```

Usage
-----

Configure service API keys (see below) and add accounts:

```bash
cobblestone service set-keys lastfm --api-key YOUR_KEY --api-secret YOUR_SECRET
cobblestone account add lastfm --username YOUR_USERNAME
```

Scrobble playback history:

```bash
cobblestone scrobble --rockbox-dir /path/to/.rockbox
```

Dry run to verify parsing:

```bash
cobblestone scrobble --rockbox-dir /path/to/.rockbox --dry-run
```

Config
------

Config is stored in `~/.config/cobblestone/config.json` by default and contains
API keys plus account credentials (stored as MD5 password hashes as required by
`pylast`).

Notes
-----

- `playback.log` is truncated only after all scrobbles succeed (default).
- You can target a single service or username with `--service` and `--username`.

Obtaining Last.fm API keys
--------------------------

Create an API account at `https://www.last.fm/api/account/create`. You will need
to log in to your Last.fm account first. Fill in the application form (name,
website, and a brief description), submit it, and Last.fm will display an API
key and shared secret. A callback URL is not required for this workflow. Use
those values with:

```bash
cobblestone service set-keys lastfm --api-key YOUR_KEY --api-secret YOUR_SECRET
```
