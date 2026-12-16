"""One timestamp format, parsed without touching the system clock.

Every instant in every input file uses the same spelling:
YYYY-MM-DDTHH:MM:SSZ, ASCII only, seconds resolution, year 2000 to 2099.
An offset, a fractional part, a lowercase marker, surrounding whitespace or a
date that does not exist on the Gregorian calendar is refused rather than
repaired. There is no tolerance setting and no local time anywhere.
"""

import datetime
import re

from .errors import INPUT_TIME_FORMAT, Refusal

_PATTERN = re.compile(r"\A(20\d{2})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})Z\Z")
_EPOCH = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)


def parse_instant(value: object) -> int:
    """Return whole seconds since the epoch for one timestamp string."""
    if not isinstance(value, str):
        raise Refusal(INPUT_TIME_FORMAT, "a timestamp was not a string")
    if not value.isascii():
        raise Refusal(INPUT_TIME_FORMAT, "a timestamp carried non-ASCII characters")
    match = _PATTERN.match(value)
    if match is None:
        raise Refusal(INPUT_TIME_FORMAT, "a timestamp did not match YYYY-MM-DDTHH:MM:SSZ")
    year, month, day, hour, minute, second = (int(part) for part in match.groups())
    try:
        moment = datetime.datetime(
            year, month, day, hour, minute, second, tzinfo=datetime.timezone.utc
        )
    except ValueError:
        raise Refusal(INPUT_TIME_FORMAT, "a timestamp named a date or time that does not exist") from None
    return int((moment - _EPOCH).total_seconds())


def format_instant(seconds: int) -> str:
    """Return the canonical spelling of one instant."""
    moment = _EPOCH + datetime.timedelta(seconds=seconds)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
