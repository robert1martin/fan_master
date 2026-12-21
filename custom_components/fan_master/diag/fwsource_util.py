"""Pure helpers to choose the newest firmware file of a repository directory."""

from __future__ import annotations

import re
from typing import Any

_VERSIONED_RE = re.compile(
    r"_v(?P<major>\d+)\.(?P<minor>\d+)\.(?P<patch>\d+)_(?P<date>\d{4}-\d{2}-\d{2})"
)
_EXT = ".heded"


def parse_heded_name(name: str) -> dict[str, Any] | None:
    """Parse a ``.heded`` file name.

    Returns ``None`` for other files, otherwise ``{"name", "version", "date"}``
    where ``version`` is ``"M.m.p"`` and ``date`` ``"YYYY-MM-DD"`` - both
    ``None`` for the unversioned (latest build) file.
    """
    if not name.lower().endswith(_EXT):
        return None
    match = _VERSIONED_RE.search(name)
    if match is None:
        return {"name": name, "version": None, "date": None}
    return {
        "name": name,
        "version": f"{match['major']}.{match['minor']}.{match['patch']}",
        "date": match["date"],
    }


def _sort_key(item: dict[str, Any]) -> tuple[tuple[int, ...], str]:
    version = tuple(int(x) for x in item["version"].split("."))
    return version, item["date"]


def pick_latest(names: list[str]) -> str | None:
    """Return the name of the newest ``.heded`` file (highest version, then date).

    Falls back to the unversioned file if no name carries a version.
    """
    parsed = [p for n in names if (p := parse_heded_name(n)) is not None]
    versioned = [p for p in parsed if p["version"] is not None]
    if versioned:
        return max(versioned, key=_sort_key)["name"]
    unversioned = [p for p in parsed if p["version"] is None]
    if unversioned:
        # Prefer the shortest name (the plain "latest" file) deterministically.
        return min(unversioned, key=lambda p: (len(p["name"]), p["name"]))["name"]
    return None
