import os
from datetime import datetime
from functools import lru_cache

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:
    ZoneInfo = None
    ZoneInfoNotFoundError = ValueError


@lru_cache(maxsize=1)
def app_timezone():
    name = os.environ.get('SAAT_DILIMI', 'Europe/Istanbul').strip() or 'Europe/Istanbul'
    if ZoneInfo is not None:
        try:
            return ZoneInfo(name), True
        except (ZoneInfoNotFoundError, ValueError):
            pass
    return datetime.now().astimezone().tzinfo, False


def local_now():
    timezone, _ = app_timezone()
    return datetime.now(timezone).replace(tzinfo=None)


def to_local_naive(value):
    timezone, _ = app_timezone()
    return value.astimezone(timezone).replace(tzinfo=None)
