"""Release switches: which sidebar pages are live, read from `features.json`.

The file mirrors the sidebar (`core.templatetags.menu.MENU`): one entry per group, with an
`enabled` flag and one `true`/`false` per item, keyed by the item's URL name. A page that is off
leaves the sidebar, its URLs answer 404 (`FeatureSwitchMiddleware`), and its dashboard cards,
reports and scheduled jobs are skipped. Only `true` turns a page on: an item missing from the file
is off, so a new page never goes live by accident (the system check in `core/checks.py` reports it).

`settings.FEATURES_FILE` names the file; when it is empty every page is on (tests, and local work
that wants to see everything). The file is re-read when it changes, so no restart is needed.
"""

from __future__ import annotations

import functools
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ParamSpec
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

P = ParamSpec("P")


@dataclass(frozen=True)
class _Area:
    """A URL prefix and the menu item (and group) it belongs to."""

    prefix: str
    exact: bool
    group: str
    item: str

    def matches(self, path: str) -> bool:
        """The path is this exact page, or sits under this prefix."""
        return path == self.prefix if self.exact else path.startswith(self.prefix)


@functools.lru_cache(maxsize=1)
def _groups() -> dict[str, tuple[str, ...]]:
    """Group key -> its item keys, in sidebar order."""
    from core.templatetags.menu import MENU

    return {key: tuple(item.url_name for item in items) for key, _label, items in MENU}


@functools.lru_cache(maxsize=1)
def _group_of() -> dict[str, str]:
    """Item key -> group key."""
    return {item: group for group, items in _groups().items() for item in items}


@functools.lru_cache(maxsize=1)
def _areas() -> tuple[_Area, ...]:
    """Every URL area of every menu item, longest prefix first, so the most specific wins."""
    from core.templatetags.menu import MENU

    areas = []
    for group, _label, items in MENU:
        for item in items:
            for prefix in (item.prefix, *item.also):
                exact = prefix.endswith("$")
                areas.append(_Area(prefix.rstrip("$"), exact, group, item.url_name))
    return tuple(sorted(areas, key=lambda area: len(area.prefix), reverse=True))


def all_on() -> dict[str, Any]:
    """The file's structure with every group and item on (to start a new file, and for tests)."""
    return {
        group: {"enabled": True, "items": {item: True for item in items}}
        for group, items in _groups().items()
    }


def problems(data: Any) -> list[str]:
    """What is wrong with a parsed features file: bad shape, missing or unknown groups and items."""
    if not isinstance(data, dict):
        return ["The file must hold one object, keyed by sidebar group."]
    found = []
    groups = _groups()
    for group in data.keys() - groups.keys():
        found.append(f'"{group}" is not a sidebar group. Remove it.')
    for group, items in groups.items():
        entry = data.get(group)
        if not isinstance(entry, dict):
            found.append(f'Add group "{group}" with "enabled" and "items".')
            continue
        if not isinstance(entry.get("enabled"), bool):
            found.append(f'"{group}": "enabled" must be true or false.')
        listed = entry.get("items")
        if not isinstance(listed, dict):
            found.append(f'"{group}": "items" must be an object of item: true/false.')
            continue
        for item in listed.keys() - set(items):
            found.append(f'"{group}": "{item}" is not an item of this group. Remove or move it.')
        for item in items:
            if item not in listed:
                found.append(f'"{group}": add "{item}": true or false.')
            elif not isinstance(listed[item], bool):
                found.append(f'"{group}": "{item}" must be true or false.')
    return found


def read_file(path: Path) -> Any:
    """Parse the features file, or raise `ImproperlyConfigured` saying what is wrong."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ImproperlyConfigured(
            f"FEATURES_FILE points to {path}, which does not exist. "
            "Create it, or set FEATURES_FILE empty to turn every page on."
        ) from exc
    except json.JSONDecodeError as exc:
        raise ImproperlyConfigured(f"{path} is not valid JSON: {exc}") from exc


def file_path() -> Path | None:
    """The features file in use, or None when every page is on."""
    name = settings.FEATURES_FILE
    return Path(settings.BASE_DIR) / name if name else None


@functools.lru_cache(maxsize=4)
def _off_items(path: str, _mtime: int) -> frozenset[str]:
    """Item keys that are off in this version of the file (cached until the file changes)."""
    data = read_file(Path(path))
    data = data if isinstance(data, dict) else {}
    off: set[str] = set()
    for group, items in _groups().items():
        entry = data.get(group)
        entry = entry if isinstance(entry, dict) else {}
        listed = entry.get("items")
        listed = listed if isinstance(listed, dict) else {}
        group_on = entry.get("enabled") is True
        off.update(item for item in items if not (group_on and listed.get(item) is True))
    return frozenset(off)


def _current_off() -> frozenset[str]:
    """Item keys that are off right now."""
    path = file_path()
    if path is None:
        return frozenset()
    try:
        mtime = path.stat().st_mtime_ns
    except FileNotFoundError:
        mtime = 0  # `read_file` raises the clear error
    return _off_items(str(path), mtime)


def is_on(key: str) -> bool:
    """The menu item with this URL name (e.g. `"crm:report"`) is live, and so is its group."""
    if key not in _group_of():
        raise KeyError(f"{key!r} is not a sidebar item (see core/templatetags/menu.py).")
    return key not in _current_off()


def path_enabled(path: str) -> bool:
    """The page at this URL is live: off only when the most specific menu area for it is off."""
    path = urlsplit(path).path
    off = _current_off()
    if not off:
        return True
    for area in _areas():
        if area.matches(path):
            return area.item not in off
    return True  # not part of any sidebar page (home, sign-in, shared APIs, webhooks)


def when_on(key: str) -> Callable[[Callable[P, int]], Callable[P, int]]:
    """Make a scheduled job skip (and return 0) while the page it serves is off."""

    def decorate(func: Callable[P, int]) -> Callable[P, int]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
            if not is_on(key):
                return 0
            return func(*args, **kwargs)

        setattr(wrapper, "feature_key", key)
        return wrapper

    return decorate
