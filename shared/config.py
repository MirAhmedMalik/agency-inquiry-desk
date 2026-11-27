"""Loads the settings and agency profile files."""

import tomllib

from shared.settings import ROOT


def _load(name: str) -> dict:
    return tomllib.loads((ROOT / "config" / name).read_text(encoding="utf-8"))


def app_config() -> dict:
    return _load("settings.toml")


def agency_profile() -> dict:
    return _load("agency_profile.toml")
