import json
import re
from datetime import date
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import urlopen


def validate_date(requested_date):
    if not isinstance(requested_date, str):
        raise ValueError("date must be a YYYY-MM-DD string")
    if date.fromisoformat(requested_date).isoformat() != requested_date:
        raise ValueError("date must use YYYY-MM-DD format")
    return requested_date


def city_slug(city):
    if not isinstance(city, str):
        raise ValueError("city must be a string")
    slug = city.strip().casefold()
    slug = {"munich": "muenchen", "münchen": "muenchen"}.get(slug, slug)
    if not re.fullmatch(r"[a-z][a-z0-9_-]*", slug):
        raise ValueError("city must be a lowercase city slug such as ulm or muenchen")
    return slug


def read_text(base_url, path):
    try:
        with urlopen(f"{base_url.rstrip('/')}/{path}", timeout=20) as response:
            return {"status": "ok", "data": response.read().decode("utf-8")}
    except HTTPError as exc:
        if exc.code == 404:
            return {"status": "no_data", "message": "No data is available for this lookup."}
        return {"status": "error", "message": f"Data HTTP error {exc.code}"}
    except (HTTPException, OSError, ValueError):
        return {"status": "error", "message": "Could not retrieve valid UTF-8 data."}


def read_json(base_url, path):
    result = read_text(base_url, path)
    if result["status"] != "ok":
        return result
    try:
        data = json.loads(result["data"])
    except ValueError:
        return {"status": "error", "message": "Could not retrieve a valid JSON object."}
    if not isinstance(data, dict):
        return {"status": "error", "message": "Expected a JSON object."}
    return {"status": "ok", "data": data}
