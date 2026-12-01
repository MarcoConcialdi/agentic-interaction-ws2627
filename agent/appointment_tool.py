import json
import uuid
from datetime import time
from functools import partial

from .data_source import validate_date
from .loop import Tool

APPOINTMENT_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "create_appointment",
        "description": "Create a requested personal appointment in the local calendar file. Supply date, start, end and title. Remote mock calendar lookups do not include local additions.",
        "parameters": {
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "Appointment date in YYYY-MM-DD format."},
                "start": {"type": "string", "description": "Start time in HH:MM, using 24-hour time."},
                "end": {"type": "string", "description": "End time in HH:MM, later than start on the same day."},
                "title": {"type": "string", "description": "Appointment title."},
                "location": {"type": "string", "description": "Optional appointment location."},
            },
            "required": ["date", "start", "end", "title"],
            "additionalProperties": False,
        },
    },
}


def validate_appointment(arguments):
    required = {"date", "start", "end", "title"}
    if not required <= arguments.keys() or arguments.keys() - required - {"location"}:
        raise ValueError("Expected date, start, end and title, with an optional location")
    validate_date(arguments["date"])
    for field in ("start", "end"):
        value = arguments[field]
        if not isinstance(value, str) or len(value) != 5:
            raise ValueError(f"{field} must use HH:MM format")
        if time.fromisoformat(value).isoformat(timespec="minutes") != value:
            raise ValueError(f"{field} must use HH:MM format")
    if arguments["end"] <= arguments["start"]:
        raise ValueError("end must be later than start on the same day")
    if not isinstance(arguments["title"], str) or not arguments["title"].strip():
        raise ValueError("title must be a nonempty string")
    if "location" in arguments and not isinstance(arguments["location"], str):
        raise ValueError("location must be a string")
    return dict(arguments)


def create_appointment(calendar_path, arguments):
    appointment = validate_appointment(arguments)
    appointment.update(id=str(uuid.uuid4()), all_day=False)
    try:
        calendar_path.parent.mkdir(parents=True, exist_ok=True)
        with calendar_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(appointment, ensure_ascii=False) + "\n")
    except OSError:
        return {"status": "error", "message": "Could not append the appointment to the local calendar."}
    return {"status": "ok", "appointment": appointment}


def appointment_tools(calendar_path):
    return {"create_appointment": Tool(
        APPOINTMENT_TOOL_SCHEMA, partial(create_appointment, calendar_path), validate_appointment,
    )}
