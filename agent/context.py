from dataclasses import dataclass
from datetime import datetime, time

from .data_source import read_json


def parse_clock(value):
    if not isinstance(value, str) or len(value) != 5:
        raise ValueError("Time must use HH:MM format")
    parsed = time.fromisoformat(value)
    if parsed.isoformat(timespec="minutes") != value:
        raise ValueError("Time must use HH:MM format")
    return parsed


@dataclass(frozen=True)
class Context:
    now: datetime
    quiet_start: time
    quiet_end: time
    home: str
    signals: list[dict]

    def in_quiet_hours(self):
        current = self.now.time()
        if self.quiet_start < self.quiet_end:
            return self.quiet_start <= current < self.quiet_end
        return current >= self.quiet_start or current < self.quiet_end


def read_context(base_url, now_override=None):
    result = read_json(base_url, "context.json")
    if result["status"] != "ok":
        raise ValueError("Cannot read context.json: " + result["message"])
    data = result["data"]
    value = now_override if now_override is not None else data.get("now")
    if not isinstance(value, str) or len(value) != 16:
        raise ValueError("Context now and NOW must use YYYY-MM-DDTHH:MM format")
    now = datetime.fromisoformat(value)
    if now.isoformat(timespec="minutes") != value:
        raise ValueError("Context now and NOW must use YYYY-MM-DDTHH:MM format")
    hours, signals = data.get("quiet_hours"), data.get("signals")
    if not isinstance(hours, list) or len(hours) != 2:
        raise ValueError("Context quiet_hours must contain a start and end time")
    if not isinstance(signals, list) or any(
        not isinstance(signal, dict) or not isinstance(signal.get("type"), str)
        or not signal["type"].strip() or not isinstance(signal.get("note", ""), str)
        for signal in signals
    ):
        raise ValueError("Context signals must be a list of signal objects with a type")
    home = data.get("home", "")
    if not isinstance(home, str):
        raise ValueError("Context home must be a city name")
    return Context(now, parse_clock(hours[0]), parse_clock(hours[1]), home, signals)
