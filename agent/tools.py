from .appointment_tool import appointment_tools
from .calendar_tool import calendar_tools
from .connections_tool import connections_tools
from .notes_tool import notes_tools
from .weather_tool import weather_tools


def available_tools(base_url, calendar_path):
    return {
        **calendar_tools(base_url),
        **weather_tools(base_url),
        **connections_tools(base_url),
        **notes_tools(base_url),
        **appointment_tools(calendar_path),
    }
