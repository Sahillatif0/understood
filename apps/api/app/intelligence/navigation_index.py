"""Small in-process cache for source-derived navigation observations."""

from collections import OrderedDict
from copy import deepcopy
from hashlib import sha256
from threading import RLock

from app.intelligence.jsx_navigation import jsx_links
from app.intelligence.navigation_observations import navigation_observations
from app.intelligence.screen_observations import route_screens

_MAX_FILES = 512
_MAX_CACHED_OBSERVATIONS = 100
_cache: OrderedDict[tuple[str, str, str, str], list[dict]] = OrderedDict()
_lock = RLock()


def observed_navigation(repository_id, version_id, path: str, source: str) -> list[dict]:
    # Use the actual contents rather than trusting metadata, and retain no source text in the key.
    key = (str(repository_id), str(version_id), path, sha256(source.encode("utf-8")).hexdigest())
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return deepcopy(_cache[key])
    found = (
        route_screens(path, source)
        + jsx_links(path, source)
        + navigation_observations(path, source)
    )
    if len(found) > _MAX_CACHED_OBSERVATIONS:
        return found
    with _lock:
        _cache[key] = deepcopy(found)
        _cache.move_to_end(key)
        while len(_cache) > _MAX_FILES:
            _cache.popitem(last=False)
    return found
