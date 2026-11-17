import json
from datetime import date
from functools import partial
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import urlopen

from .loop import Tool

CALENDAR_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_calendar_day",
        "description": "Read the calendar appointments for one date. Use this for calendar questions.",
        "parameters": {
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "Requested date in YYYY-MM-DD format."}
            },
            "required": ["date"],
            "additionalProperties": False,
        },
    },
}


def get_calendar_day(base_url, requested_date):
    if not isinstance(requested_date, str):
        raise ValueError("date must be a YYYY-MM-DD string")
    if date.fromisoformat(requested_date).isoformat() != requested_date:
        raise ValueError("date must use YYYY-MM-DD format")
    url = f"{base_url.rstrip('/')}/calendar/{requested_date}.json"
    try:
        with urlopen(url, timeout=20) as response:
            data = json.load(response)
        if not isinstance(data, dict) or not isinstance(data.get("events"), list):
            raise ValueError("Expected a calendar object with an events list")
        return {"status": "ok", "date": requested_date, "data": data}
    except HTTPError as exc:
        if exc.code == 404:
            return {"status": "no_data", "date": requested_date,
                    "message": "No calendar data is available for this date; this does not mean a free day."}
        return {"status": "error", "message": f"Calendar HTTP error {exc.code}"}
    except (HTTPException, OSError, ValueError):
        return {"status": "error", "message": "Could not retrieve valid calendar JSON."}


def run_calendar_tool(base_url, arguments):
    if set(arguments) != {"date"}:
        return {"status": "error", "message": "Expected exactly one date argument"}
    try:
        return get_calendar_day(base_url, arguments["date"])
    except ValueError:
        return {"status": "error", "message": "Invalid date; expected YYYY-MM-DD"}


def calendar_tools(base_url):
    return {"get_calendar_day": Tool(CALENDAR_TOOL_SCHEMA, partial(run_calendar_tool, base_url))}
