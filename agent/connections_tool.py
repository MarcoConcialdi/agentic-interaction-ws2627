from functools import partial

from .data_source import city_slug, read_json, validate_date
from .loop import Tool

CONNECTIONS_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_train_connections",
        "description": "Search train connections for a route and date. If the user omits the origin, assume Ulm and state this in the answer.",
        "parameters": {
            "type": "object",
            "properties": {
                "origin": {"type": "string", "description": "Departure city slug: ulm for Ulm, muenchen for Munich/München."},
                "destination": {"type": "string", "description": "Arrival city slug: ulm for Ulm, muenchen for Munich/München; lowercase names for other cities."},
                "date": {"type": "string", "description": "Requested date in YYYY-MM-DD format."},
            },
            "required": ["origin", "destination", "date"],
            "additionalProperties": False,
        },
    },
}


def get_train_connections(base_url, origin, destination, requested_date):
    origin, destination = city_slug(origin), city_slug(destination)
    requested_date = validate_date(requested_date)
    result = read_json(base_url, f"transit/{origin}/{destination}/{requested_date}.json")
    if result["status"] == "ok" and not isinstance(result["data"].get("connections"), list):
        result = {"status": "error", "message": "Expected a connections list in the train response."}
    return {"origin": origin, "destination": destination, "date": requested_date, **result}


def run_connections_tool(base_url, arguments):
    if set(arguments) != {"origin", "destination", "date"}:
        return {"status": "error", "message": "Expected exactly origin, destination and date arguments"}
    try:
        result = get_train_connections(base_url, arguments["origin"], arguments["destination"], arguments["date"])
        if result["status"] == "ok":
            # A change count alone gives no evidence for a particular interchange.
            for train in result["data"]["connections"]:
                if isinstance(train, dict) and train.get("changes"):
                    train.setdefault("transfer_stations", "not specified in the timetable")
        return result
    except ValueError as exc:
        return {"status": "error", "message": str(exc)}


def connections_tools(base_url):
    return {"get_train_connections": Tool(CONNECTIONS_TOOL_SCHEMA, partial(run_connections_tool, base_url))}
