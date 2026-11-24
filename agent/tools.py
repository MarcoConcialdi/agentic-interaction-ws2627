from .calendar_tool import calendar_tools
from .connections_tool import connections_tools
from .weather_tool import weather_tools


def available_tools(base_url):
    return {
        **calendar_tools(base_url),
        **weather_tools(base_url),
        **connections_tools(base_url),
    }
