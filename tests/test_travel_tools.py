import io
import json
import unittest
from unittest.mock import patch
from pathlib import Path
from urllib.error import HTTPError, URLError

from agent import data_source
from agent.connections_tool import get_train_connections, run_connections_tool
from agent.tools import available_tools
from agent.weather_tool import get_weather, run_weather_tool


def json_response(data):
    return io.BytesIO(json.dumps(data).encode())


class TravelToolTests(unittest.TestCase):
    def test_weather_uses_configured_url_and_preserves_forecast(self):
        forecast = {"city": "München", "date": "2026-10-29", "temp_c": 5,
                    "condition": "Rain", "rain_probability": 0.9, "wind_kmh": 20}
        with patch.object(data_source, "urlopen", return_value=json_response(forecast)) as fetch:
            result = get_weather("https://example.test/data/", "muenchen", "2026-10-29")
        fetch.assert_called_once_with("https://example.test/data/weather/muenchen/2026-10-29.json", timeout=20)
        self.assertEqual(result, {"status": "ok", "city": "muenchen", "date": "2026-10-29", "data": forecast})

    def test_train_route_direction_and_all_connections_are_preserved(self):
        data = {"connections": [
            {"train": "TEST 100", "departure": "08:00", "arrival": "09:00", "price_eur": 12},
            {"train": "TEST 200", "departure": "09:00", "arrival": "10:00", "price_eur": 15},
        ]}
        with patch.object(data_source, "urlopen", return_value=json_response(data)) as fetch:
            result = get_train_connections("https://example.test/data/", "Munich", "ULM", "2026-10-29")
        fetch.assert_called_once_with("https://example.test/data/transit/muenchen/ulm/2026-10-29.json", timeout=20)
        self.assertEqual(result["data"], data)
        self.assertEqual((result["origin"], result["destination"]), ("muenchen", "ulm"))

    def test_transfer_count_does_not_imply_a_known_station(self):
        data = {"connections": [{"changes": 1}, {"changes": 0},
                                {"changes": 1, "transfer_stations": ["Augsburg"]}]}
        with patch.object(data_source, "urlopen", return_value=json_response(data)):
            result = run_connections_tool("https://example.test", {
                "origin": "ulm", "destination": "muenchen", "date": "2026-10-29",
            })
        unknown, direct, known = result["data"]["connections"]
        self.assertIn("not specified", unknown["transfer_stations"])
        self.assertNotIn("transfer_stations", direct)
        self.assertEqual(known["transfer_stations"], ["Augsburg"])

    def test_combined_lookups_report_impossible_transfer_in_either_order(self):
        day = "2026-10-29"
        calendar = {"events": [
            {"start": "09:00", "end": "10:00", "location": "O27/3302"},
            {"start": "11:00", "end": "12:30", "location": "Muenchen, Werk 2"},
        ]}
        for departure in ("09:12", "10:00"):
            train = {"connections": [{"departure": departure, "arrival": "10:31"}]}
            for reverse in (False, True):
                tools = available_tools("https://example.test", Path("unused"))
                calls = [(tools["get_calendar_day"], {"date": day}),
                         (tools["get_train_connections"], {"date": day, "origin": "ulm", "destination": "munich"})]
                with patch("agent.calendar_tool.urlopen", return_value=json_response(calendar)) as days, \
                        patch.object(data_source, "urlopen", return_value=json_response(train)) as trips:
                    first, last = [tool.run(args) for tool, args in (calls[::-1] if reverse else calls)]
                days.assert_called_once()
                trips.assert_called_once()
                self.assertNotIn("calendar_conflicts", first)
                self.assertEqual("calendar_conflicts" in last, departure == "09:12")
                if departure == "09:12":
                    self.assertIn(departure, last["calendar_conflicts"][0]["reason"])

    def test_city_spellings_are_normalized(self):
        for city in ["Munich", "München", "MUENCHEN", " muenchen "]:
            with self.subTest(city=city):
                self.assertEqual(data_source.city_slug(city), "muenchen")

    def test_unknown_city_is_requested_and_a_404_has_no_invented_forecast(self):
        missing = HTTPError("https://example.test", 404, "No data", {}, None)
        with patch.object(data_source, "urlopen", side_effect=missing) as fetch:
            result = get_weather("https://example.test", "Berlin", "2026-10-29")
        fetch.assert_called_once_with("https://example.test/weather/berlin/2026-10-29.json", timeout=20)
        self.assertEqual(result["status"], "no_data")
        self.assertNotIn("data", result)

    def test_unknown_route_and_missing_day_do_not_return_train_values(self):
        for origin, destination, day in [("ulm", "berlin", "2026-10-29"), ("ulm", "muenchen", "2026-12-01")]:
            with self.subTest(destination=destination, day=day):
                missing = HTTPError("https://example.test", 404, "No data", {}, None)
                with patch.object(data_source, "urlopen", side_effect=missing):
                    result = get_train_connections("https://example.test", origin, destination, day)
                self.assertEqual(result["status"], "no_data")
                self.assertNotIn("data", result)

    def test_empty_connections_are_a_known_empty_result(self):
        with patch.object(data_source, "urlopen", return_value=json_response({"connections": []})):
            result = get_train_connections("https://example.test", "ulm", "muenchen", "2026-10-29")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["data"]["connections"], [])

    def test_invalid_arguments_are_rejected_before_http(self):
        weather = {"city": "ulm", "date": "2026-10-29"}
        train = {"origin": "ulm", "destination": "muenchen", "date": "2026-10-29"}
        invalid_weather = [
            {}, {**weather, "extra": True}, {**weather, "city": "../secret"},
            {**weather, "city": "https://other.test"}, {**weather, "city": 1},
            *[{**weather, "date": day} for day in [None, 1, "2026-02-30", "20261029", "../secret"]],
        ]
        invalid_train = [
            {}, {**train, "extra": True}, {**train, "origin": "../secret"},
            {**train, "destination": "ulm?x=1"}, {**train, "origin": None},
            *[{**train, "date": day} for day in [None, 1, "2026-02-30", "20261029", "../secret"]],
        ]
        with patch.object(data_source, "urlopen") as fetch:
            for handler, cases in [(run_weather_tool, invalid_weather), (run_connections_tool, invalid_train)]:
                for arguments in cases:
                    with self.subTest(handler=handler.__name__, arguments=arguments):
                        self.assertEqual(handler("https://example.test", arguments)["status"], "error")
            fetch.assert_not_called()

    def test_http_and_json_failures_become_tool_errors(self):
        for failure in [
            URLError("Offline"), TimeoutError(),
            HTTPError("https://example.test", 503, "Unavailable", {}, None),
            io.BytesIO(b"{"), io.BytesIO(b"[]"), io.BytesIO(b"null"),
        ]:
            with self.subTest(failure=type(failure).__name__):
                with patch.object(data_source, "urlopen", side_effect=[failure]):
                    result = data_source.read_json("https://example.test", "weather/ulm/2026-10-29.json")
                self.assertEqual(result["status"], "error")
                self.assertNotIn("data", result)

    def test_missing_response_fields_do_not_look_like_valid_data(self):
        cases = [
            (lambda: get_weather("https://example.test", "ulm", "2026-10-29"), {"temp_c": 5}),
            (lambda: get_train_connections("https://example.test", "ulm", "muenchen", "2026-10-29"), {"connections": None}),
        ]
        for lookup, body in cases:
            with self.subTest(body=body), patch.object(data_source, "urlopen", return_value=json_response(body)):
                self.assertEqual(lookup()["status"], "error")

    def test_registered_schema_names_match_dispatch_names(self):
        tools = available_tools("https://example.test", Path("var/calendar.jsonl"))
        self.assertEqual(set(tools), {
            "get_calendar_day", "get_weather", "get_train_connections", "create_appointment",
            "list_notes", "get_note",
        })
        for name, tool in tools.items():
            self.assertEqual(name, tool.schema["function"]["name"])
            self.assertFalse(tool.schema["function"]["parameters"]["additionalProperties"])
            self.assertTrue(callable(tool.run))


if __name__ == "__main__":
    unittest.main()
