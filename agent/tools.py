from dataclasses import replace
from functools import partial

from .appointment_tool import appointment_tools
from .calendar_tool import calendar_tools
from .connections_tool import connections_tools
from .notes_tool import notes_tools
from .travel_planning import timetable_conflicts
from .weather_tool import weather_tools


def available_tools(base_url, calendar_path, home="Ulm"):
    tools = {
        **calendar_tools(base_url),
        **weather_tools(base_url),
        **connections_tools(base_url),
        **notes_tools(base_url),
        **appointment_tools(calendar_path),
    }

    # Join only results already fetched in this run, in either lookup order.
    calendars, routes = {}, {}

    def lookup(name, run, arguments):
        result = run(arguments)
        if result["status"] != "ok":
            return result
        day = result["date"]
        if name == "get_train_connections":
            routes.setdefault(day, []).append(result)
            relevant = [result]
        else:
            calendars[day] = result
            relevant = routes.get(day, [])
        if day in calendars:
            conflicts = [warning for route in relevant
                         for warning in timetable_conflicts(calendars[day], route, home)]
            if conflicts:
                return {**result, "calendar_conflicts": conflicts}
        return result

    for name in ("get_calendar_day", "get_train_connections"):
        tools[name] = replace(tools[name], run=partial(lookup, name, tools[name].run))
    return tools
