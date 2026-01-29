from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import pylast

DEFAULT_CONFIG_PATH = Path.home() / ".config" / "cobblestone" / "config.json"

if TYPE_CHECKING:
    from collections.abc import Iterable


@dataclass(frozen=True)
class ServiceKeys:
    api_key: str
    api_secret: str


@dataclass(frozen=True)
class Account:
    service: str
    username: str
    password_md5: str


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    if not path.exists():
        return {"services": {}, "accounts": []}
    with path.open("r", encoding="utf-8") as handle:
        data = cast("dict[str, Any]", json.load(handle))
    data.setdefault("services", {})
    data.setdefault("accounts", [])
    return data


def save_config(config: dict[str, Any], path: Path = DEFAULT_CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, sort_keys=True)
        handle.write("\n")


def set_service_keys(
    config: dict[str, Any], service: str, api_key: str, api_secret: str
) -> None:
    config.setdefault("services", {})
    config["services"][service] = {"api_key": api_key, "api_secret": api_secret}


def add_account(
    config: dict[str, Any],
    service: str,
    username: str,
    password: str,
) -> None:
    config.setdefault("accounts", [])
    password_md5 = pylast.md5(password)
    for account in config["accounts"]:
        if account["service"] == service and account["username"] == username:
            account["password_md5"] = password_md5
            return
    config["accounts"].append(
        {"service": service, "username": username, "password_md5": password_md5}
    )


def remove_account(config: dict[str, Any], service: str, username: str) -> bool:
    accounts = config.get("accounts", [])
    original_len = len(accounts)
    accounts = [
        account
        for account in accounts
        if not (account["service"] == service and account["username"] == username)
    ]
    config["accounts"] = accounts
    return len(accounts) != original_len


def iter_accounts(
    config: dict[str, Any], service: str | None = None
) -> Iterable[Account]:
    for account in config.get("accounts", []):
        if service is not None and account["service"] != service:
            continue
        yield Account(
            service=account["service"],
            username=account["username"],
            password_md5=account["password_md5"],
        )


def get_service_keys(config: dict[str, Any], service: str) -> ServiceKeys | None:
    service_config = config.get("services", {}).get(service)
    if not service_config:
        return None
    return ServiceKeys(
        api_key=service_config["api_key"],
        api_secret=service_config["api_secret"],
    )
