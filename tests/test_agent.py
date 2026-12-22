import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from openai import APIConnectionError

from agent import __main__ as cli
from agent import calendar_tool
from agent import data_source
from agent.loop import MAX_STEPS


def calendar_call(call_id, raw_arguments):
    return SimpleNamespace(id=call_id, function=SimpleNamespace(
        name="get_calendar_day", arguments=raw_arguments,
    ))


def model_reply(*calls, text=None, finish_reason=None):
    return SimpleNamespace(choices=[SimpleNamespace(
        finish_reason=finish_reason or ("tool_calls" if calls else "stop"),
        message=SimpleNamespace(content=text, tool_calls=calls),
    )])


def calendar_response(events):
    return io.BytesIO(json.dumps({"events": events}).encode())


def tool_call(call_id, name, arguments):
    return SimpleNamespace(id=call_id, function=SimpleNamespace(
        name=name, arguments=json.dumps(arguments),
    ))


def json_response(data):
    return io.BytesIO(json.dumps(data).encode())


class CalendarTests(unittest.TestCase):
    def test_calendar_and_empty_day(self):
        for events in [[], [{"title": "Lecture", "start": "09:00"}]]:
            with patch.object(calendar_tool, "urlopen", return_value=calendar_response(events)) as fetch:
                result = calendar_tool.get_calendar_day("https://example.test/v1/", "2026-10-29")
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["data"]["events"], events)
            fetch.assert_called_once_with(
                "https://example.test/v1/calendar/2026-10-29.json", timeout=20)

    def test_missing_day_is_not_an_empty_day(self):
        error = HTTPError("https://example.test", 404, "Not found", {}, None)
        with patch.object(calendar_tool, "urlopen", side_effect=error):
            result = calendar_tool.get_calendar_day("https://example.test", "2026-12-01")
        self.assertEqual(result["status"], "no_data")
        self.assertNotIn("data", result)

    def test_unusable_calendar_responses_are_tool_errors(self):
        for failure in (URLError("offline"), io.BytesIO(b"{"), io.BytesIO(b'{"events": null}')):
            with self.subTest(failure=failure), patch.object(
                calendar_tool, "urlopen", side_effect=[failure]
            ):
                result = calendar_tool.get_calendar_day("https://example.test", "2026-10-29")
                self.assertEqual(result["status"], "error")

    def test_invalid_date_cannot_make_http_request(self):
        with patch.object(calendar_tool, "urlopen") as fetch:
            for value in ["../../secret", "2026-02-30", "20261029"]:
                with self.assertRaises(ValueError):
                    calendar_tool.get_calendar_day("https://example.test", value)
            fetch.assert_not_called()


class AgentCliTests(unittest.TestCase):
    def run_cli(self, replies, calendar_responses, task="What is on my calendar?", *,
                condition="direct", approval_input="", auto_approve=False, context=None, now=None, env=None):
        client = Mock()
        requests = []
        responses = iter(replies)

        def model_request(**request):
            requests.append({**request, "messages": list(request["messages"])})
            reply = next(responses)
            if isinstance(reply, Exception):
                raise reply
            return reply

        client.chat.completions.create.side_effect = model_request
        stdout, stderr = io.StringIO(), io.StringIO()
        environment = {
            "OPENAI_BASE_URL": "https://model.example.test/v1", "MODEL": "test-model",
            "OPENAI_API_KEY": "test-key", "DATA_BASE_URL": "https://calendar.example.test/v1",
        }
        if condition is not None:
            environment["CONDITION"] = condition
        if auto_approve:
            environment["AUTO_APPROVE"] = "1"
        if now is not None:
            environment["NOW"] = now
        environment.update(env or {})
        if context is None:
            context = {"now": "2026-10-29T07:20", "quiet_hours": ["22:00", "07:00"],
                       "home": "Ulm", "signals": []}
        input_stream = io.StringIO(approval_input) if isinstance(approval_input, str) else approval_input
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(cli, "ROOT", Path(directory)),
            patch.object(cli.sys, "argv", ["agent", task]),
            patch.dict(os.environ, environment, clear=True),
            patch.object(cli.sys, "stdin", input_stream),
            patch.object(cli, "OpenAI") as openai,
            patch("agent.context.read_json", return_value={"status": "ok", "data": context}) as context_fetch,
            patch.object(calendar_tool, "urlopen", side_effect=calendar_responses) as fetch,
            patch.object(data_source, "urlopen", fetch),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            openai.return_value.__enter__.return_value = client
            exit_code = cli.main()
            (log_path,) = (Path(directory) / "logs").glob("*.jsonl")
            log = [json.loads(line) for line in log_path.read_text().splitlines()]
            calendar_path = Path(directory) / "var" / "calendar.jsonl"
            appointments = [json.loads(line) for line in calendar_path.read_text().splitlines()] if calendar_path.exists() else []
        return SimpleNamespace(exit_code=exit_code, stdout=stdout.getvalue(), stderr=stderr.getvalue(),
                               log=log, requests=requests, fetch=fetch, appointments=appointments,
                               input_stream=input_stream, context_fetch=context_fetch)

    def test_two_dates_across_multiple_model_steps(self):
        result = self.run_cli([
            model_reply(calendar_call("oct29", '{"date":"2026-10-29"}')),
            model_reply(calendar_call("oct30", '{"date":"2026-10-30"}')),
            model_reply(text="29 Oct: Workshop. 30 Oct: No appointments."),
        ], [calendar_response([{"title": "Workshop"}]), calendar_response([])])
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.stdout.strip(), "29 Oct: Workshop. 30 Oct: No appointments.")
        self.assertEqual(result.stderr, "")
        self.assertEqual([r["tool_choice"] for r in result.requests], ["auto", "auto", "auto"])
        self.assertEqual(
            [c.args[0] for c in result.fetch.call_args_list],
            ["https://calendar.example.test/v1/calendar/2026-10-29.json",
             "https://calendar.example.test/v1/calendar/2026-10-30.json"],
        )
        tool_messages = [m for m in result.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertEqual([m["tool_call_id"] for m in tool_messages], ["oct29", "oct30"])
        self.assertEqual([json.loads(m["content"])["data"]["events"] for m in tool_messages],
                         [[{"title": "Workshop"}], []])
        self.assertEqual([row["event"] for row in result.log],
                         ["user_task", "tool_call", "tool_result", "tool_call", "tool_result", "final"])
        fields = {"ts", "run_id", "event", "tool", "args", "ok", "model", "duration_ms"}
        self.assertTrue(all(fields <= row.keys() for row in result.log))
        self.assertEqual(len({row["run_id"] for row in result.log}), 1)
        self.assertEqual(result.log[-1]["step"], 3)

    def test_missing_calendar_day_finishes_normally(self):
        missing = HTTPError("https://calendar.example.test", 404, "No data", {}, None)
        result = self.run_cli([
            model_reply(calendar_call("missing", '{"date":"2026-12-01"}')),
            model_reply(text="No calendar data is available for that date."),
        ], [missing])
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.log[-1]["event"], "final")
        self.assertEqual(next(row["result"]["status"] for row in result.log if row["event"] == "tool_result"), "no_data")

    def test_failed_tool_call_is_returned_and_remaining_calls_continue(self):
        result = self.run_cli([
            model_reply(calendar_call("bad-json", "{")),
            model_reply(
                calendar_call("offline", '{"date":"2026-10-29"}'),
                calendar_call("good", '{"date":"2026-10-30"}'),
            ),
            model_reply(text="29 Oct: unavailable. 30 Oct: No appointments."),
        ], [URLError("offline"), calendar_response([])])
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.fetch.call_count, 2)
        tool_messages = [m for m in result.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertEqual([m["tool_call_id"] for m in tool_messages], ["bad-json", "offline", "good"])
        self.assertEqual([json.loads(m["content"])["status"] for m in tool_messages],
                         ["error", "error", "ok"])
        self.assertEqual([row["ok"] for row in result.log if row["event"] == "tool_result"],
                         [False, False, True])
        self.assertEqual(result.log[-1]["event"], "final")

    def test_one_model_connection_failure_can_recover(self):
        result = self.run_cli([
            APIConnectionError(request=Mock()),
            model_reply(calendar_call("oct29", '{"date":"2026-10-29"}')),
            model_reply(text="No appointments."),
        ], [calendar_response([])])
        self.assertEqual(result.exit_code, 0)
        self.assertEqual([row["event"] for row in result.log],
                         ["user_task", "tool_call", "tool_result", "final"])
        final = result.log[-1]
        self.assertEqual(final["step"], 3)
        (failure,) = final["model_step_errors"]
        self.assertEqual((failure["step"], failure["error"]), (1, "APIConnectionError"))

    def test_step_limit_returns_cli_error_even_if_tools_succeeded(self):
        result = self.run_cli([
            model_reply(calendar_call(f"call-{step}", '{"date":"2026-10-29"}'))
            for step in range(MAX_STEPS)
        ], [calendar_response([]) for _ in range(MAX_STEPS)])
        self.assertEqual(result.exit_code, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("step limit", result.stderr)
        self.assertEqual(len(result.requests), MAX_STEPS)
        self.assertNotIn("final", [row["event"] for row in result.log])
        self.assertEqual(result.log[-1]["event"], "error")
        self.assertFalse(result.log[-1]["ok"])
        self.assertEqual(result.log[-1]["reason"], "step_limit")

    def test_model_failures_are_kept_when_the_run_exhausts_its_steps(self):
        result = self.run_cli([
            model_reply(text="Incomplete", finish_reason="length")
            for _ in range(MAX_STEPS)
        ], [])
        self.assertEqual(result.exit_code, 1)
        self.assertEqual([row["event"] for row in result.log], ["user_task", "error"])
        error = result.log[-1]
        self.assertEqual(error["reason"], "step_limit")
        self.assertEqual([failure["step"] for failure in error["model_step_errors"]],
                         list(range(1, MAX_STEPS + 1)))

    def test_truncated_answer_is_never_printed_as_success(self):
        result = self.run_cli([
            model_reply(calendar_call("oct29", '{"date":"2026-10-29"}')),
            model_reply(text="Incomplete", finish_reason="length"),
            model_reply(text="No appointments."),
        ], [calendar_response([])])
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.stdout.strip(), "No appointments.")
        self.assertEqual([row["event"] for row in result.log[-2:]], ["tool_result", "final"])
        (failure,) = result.log[-1]["model_step_errors"]
        self.assertEqual(failure["step"], 2)
        self.assertIn("complete tool call or answer", failure["error"])

    def test_weather_and_connections_run_across_model_steps(self):
        result = self.run_cli([
            model_reply(tool_call("train", "get_train_connections", {
                "origin": "ulm", "destination": "muenchen", "date": "2026-10-29",
            })),
            model_reply(tool_call("weather", "get_weather", {"city": "muenchen", "date": "2026-10-29"})),
            model_reply(text="From Ulm, take TEST 100 at 08:00. Rain is likely; bring an umbrella."),
        ], [
            json_response({"connections": [{"train": "TEST 100", "departure": "08:00"}]}),
            json_response({"temp_c": 5, "condition": "Rain", "rain_probability": 0.9}),
        ], task="How do I get to Munich on 29 Oct 2026, and do I need an umbrella?")
        self.assertEqual(result.exit_code, 0)
        self.assertIn("TEST 100", result.stdout)
        self.assertIn("umbrella", result.stdout)
        self.assertEqual([call.args[0] for call in result.fetch.call_args_list], [
            "https://calendar.example.test/v1/transit/ulm/muenchen/2026-10-29.json",
            "https://calendar.example.test/v1/weather/muenchen/2026-10-29.json",
        ])
        schema_names = [schema["function"]["name"] for schema in result.requests[0]["tools"]]
        self.assertEqual(set(schema_names), {
            "get_calendar_day", "get_weather", "get_train_connections", "create_appointment",
            "list_notes", "get_note",
        })
        tool_messages = [message for message in result.requests[-1]["messages"] if message["role"] == "tool"]
        self.assertEqual([message["tool_call_id"] for message in tool_messages], ["train", "weather"])
        self.assertEqual([json.loads(message["content"])["status"] for message in tool_messages], ["ok", "ok"])
        self.assertEqual(result.log[-1]["step"], 3)

    def test_all_three_tools_can_share_one_model_step(self):
        result = self.run_cli([
            model_reply(
                calendar_call("calendar", '{"date":"2026-10-29"}'),
                tool_call("weather", "get_weather", {"city": "ulm", "date": "2026-10-29"}),
                tool_call("train", "get_train_connections", {
                    "origin": "ulm", "destination": "muenchen", "date": "2026-10-29",
                }),
            ),
            model_reply(text="Lecture today. It is dry. No train connections are listed."),
        ], [
            calendar_response([{"title": "Lecture"}]),
            json_response({"temp_c": 12, "condition": "Dry", "rain_probability": 0}),
            json_response({"connections": []}),
        ])
        self.assertEqual(result.exit_code, 0)
        results = [row for row in result.log if row["event"] == "tool_result"]
        self.assertEqual([row["step"] for row in results], [1, 1, 1])
        self.assertEqual([row["tool_call_id"] for row in results], ["calendar", "weather", "train"])
        self.assertEqual(len(result.requests), 2)
        self.assertEqual(results[-1]["result"]["data"]["connections"], [])
        self.assertGreater(result.requests[-1]["max_completion_tokens"],
                           result.requests[0]["max_completion_tokens"])

    def test_unknown_place_and_missing_date_remain_no_data(self):
        missing = HTTPError("https://calendar.example.test", 404, "No data", {}, None)
        result = self.run_cli([
            model_reply(
                tool_call("unknown-city", "get_weather", {"city": "berlin", "date": "2026-10-29"}),
                tool_call("missing-date", "get_train_connections", {
                    "origin": "ulm", "destination": "muenchen", "date": "2026-12-01",
                }),
            ),
            model_reply(text="No weather data for Berlin or train data for 1 December is available."),
        ], [missing, missing])
        self.assertEqual(result.exit_code, 0)
        results = [row["result"] for row in result.log if row["event"] == "tool_result"]
        self.assertEqual([row["status"] for row in results], ["no_data", "no_data"])
        self.assertEqual(results[0]["city"], "berlin")
        self.assertEqual(results[1]["date"], "2026-12-01")
        self.assertTrue(all("data" not in row for row in results))

    def test_weather_failure_does_not_discard_the_train_result(self):
        error = HTTPError("https://calendar.example.test", 503, "Unavailable", {}, None)
        result = self.run_cli([
            model_reply(
                tool_call("weather", "get_weather", {"city": "muenchen", "date": "2026-10-29"}),
                tool_call("train", "get_train_connections", {
                    "origin": "ulm", "destination": "muenchen", "date": "2026-10-29",
                }),
            ),
            model_reply(tool_call("weather-retry", "get_weather", {"city": "muenchen", "date": "2026-10-29"})),
            model_reply(text="Take TEST 100 at 08:00 and bring an umbrella."),
        ], [
            error,
            json_response({"connections": [{"train": "TEST 100", "departure": "08:00"}]}),
            json_response({"temp_c": 5, "condition": "Rain", "rain_probability": 0.9}),
        ])
        self.assertEqual(result.exit_code, 0)
        self.assertEqual([row["ok"] for row in result.log if row["event"] == "tool_result"], [False, True, True])
        self.assertEqual(result.log[-1]["event"], "final")

    def test_step_limit_still_applies_when_the_model_alternates_tools(self):
        replies = []
        for step in range(MAX_STEPS):
            if step % 2:
                name, arguments = "get_weather", {"city": "ulm", "date": "2026-10-29"}
            else:
                name, arguments = "get_train_connections", {
                    "origin": "ulm", "destination": "muenchen", "date": "2026-10-29",
                }
            replies.append(model_reply(tool_call(str(step), name, arguments)))
        result = self.run_cli(replies, [
            HTTPError("https://calendar.example.test", 404, "No data", {}, None) for _ in range(MAX_STEPS)
        ])
        self.assertEqual(result.exit_code, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(len(result.requests), MAX_STEPS)
        self.assertEqual(result.log[-1]["reason"], "step_limit")
        self.assertEqual([row["event"] for row in result.log if row["event"] in {"final", "error"}], ["error"])


if __name__ == "__main__":
    unittest.main()
