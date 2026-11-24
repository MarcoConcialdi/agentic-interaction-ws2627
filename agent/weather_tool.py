from functools import partial

from .data_source import city_slug, read_json, validate_date
from .loop import Tool

WEATHER_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Look up the weather for a city and date, including rain probability for umbrella advice.",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "City slug: Ulm is ulm, Munich/München is muenchen; use lowercase names for other cities."},
                "date": {"type": "string", "description": "Requested date in YYYY-MM-DD format."},
            },
            "required": ["city", "date"],
            "additionalProperties": False,
        },
    },
}


def get_weather(base_url, city, requested_date):
    city = city_slug(city)
    requested_date = validate_date(requested_date)
    result = read_json(base_url, f"weather/{city}/{requested_date}.json")
    if result["status"] == "ok":
        data = result["data"]
        if not {"temp_c", "condition", "rain_probability"} <= data.keys():
            result = {"status": "error", "message": "Weather response is missing forecast fields."}
    return {"city": city, "date": requested_date, **result}


def run_weather_tool(base_url, arguments):
    if set(arguments) != {"city", "date"}:
        return {"status": "error", "message": "Expected exactly city and date arguments"}
    try:
        return get_weather(base_url, arguments["city"], arguments["date"])
    except ValueError as exc:
        return {"status": "error", "message": str(exc)}


def weather_tools(base_url):
    return {"get_weather": Tool(WEATHER_TOOL_SCHEMA, partial(run_weather_tool, base_url))}
