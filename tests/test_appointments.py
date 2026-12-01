import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from agent import __main__ as cli
from agent.appointment_tool import create_appointment
import test_agent as helpers
from test_agent import calendar_call, calendar_response, model_reply, tool_call

APPOINTMENT = {"date": "2026-10-29", "start": "17:00", "end": "18:00", "title": "Buffer"}


def creation_reply(call_id="create", appointment=None):
    return model_reply(tool_call(call_id, "create_appointment", appointment or APPOINTMENT))


class AppointmentTests(unittest.TestCase):
    def test_creation_appends_valid_json_lines(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "var" / "calendar.jsonl"
            first = create_appointment(path, APPOINTMENT)
            second = create_appointment(path, {**APPOINTMENT, "title": "Vorbereitung ☕", "location": "Ulm"})
            rows = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual(rows, [first["appointment"], second["appointment"]])
        self.assertEqual(first["status"], "ok")
        self.assertNotEqual(rows[0]["id"], rows[1]["id"])
        self.assertFalse(rows[0]["all_day"])

    def test_invalid_appointments_never_create_the_file(self):
        cases = [
            {}, {**APPOINTMENT, "extra": True}, {**APPOINTMENT, "date": "2026-02-30"},
            {**APPOINTMENT, "start": "9:00"}, {**APPOINTMENT, "start": None},
            {**APPOINTMENT, "end": "25:00"}, {**APPOINTMENT, "end": "17:00"},
            {**APPOINTMENT, "end": "16:00"}, {**APPOINTMENT, "title": " "},
            {**APPOINTMENT, "title": 5}, {**APPOINTMENT, "location": []},
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "var" / "calendar.jsonl"
            for arguments in cases:
                with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                    create_appointment(path, arguments)
                self.assertFalse(path.exists())

    def test_storage_error_is_reported_as_a_tool_error(self):
        with tempfile.TemporaryDirectory() as directory:
            blocker = Path(directory) / "var"
            blocker.write_text("existing file")
            result = create_appointment(blocker / "calendar.jsonl", APPOINTMENT)
            self.assertEqual(blocker.read_text(), "existing file")
        self.assertEqual(result["status"], "error")


class ApprovalCliTests(unittest.TestCase):
    run_cli = helpers.AgentCliTests.run_cli

    def test_calendar_file_does_not_exist_when_approval_is_requested(self):
        stream = Mock()
        def approve():
            self.assertFalse((cli.ROOT / "var" / "calendar.jsonl").exists())
            return "yes\n"
        stream.readline.side_effect = approve
        result = self.run_cli([creation_reply(), model_reply(text="Created.")], [],
                              condition="preview", approval_input=stream)
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(len(result.appointments), 1)

    def test_preview_yes_asks_and_executes(self):
        result = self.run_cli([creation_reply(), model_reply(text="Buffer created.")], [],
                              condition="preview", approval_input="yes\n")
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(len(result.appointments), 1)
        self.assertEqual(result.stdout.strip(), "Buffer created.")
        self.assertLess(result.stderr.index("Plan:"), result.stderr.index("Approve"))
        self.assertLess(result.stderr.index("Approve"), result.stderr.index("Executed"))
        self.assertEqual([row["event"] for row in result.log], [
            "user_task", "tool_call", "approval_request", "approval_granted", "tool_result", "final",
        ])
        self.assertTrue(all(row["condition"] == "preview" for row in result.log))

    def test_direct_executes_without_input_or_approval_events(self):
        stream = Mock()
        stream.readline.side_effect = AssertionError("Direct mode must not read input")
        result = self.run_cli([creation_reply(), model_reply(text="Buffer created.")], [], approval_input=stream)
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(len(result.appointments), 1)
        stream.readline.assert_not_called()
        self.assertIn("Executed", result.stderr)
        self.assertNotIn("Plan:", result.stderr)
        self.assertNotIn("Approve", result.stderr)
        self.assertEqual([row["event"] for row in result.log], ["user_task", "tool_call", "tool_result", "final"])
        self.assertTrue(all(row["condition"] == "direct" for row in result.log))

    def test_no_blank_and_eof_deny_without_writing(self):
        for answer in ["no\n", "\n", "", "maybe\n"]:
            with self.subTest(answer=answer):
                result = self.run_cli([creation_reply(), model_reply(text="Nothing was created.")], [],
                                      condition="preview", approval_input=answer)
                self.assertEqual(result.exit_code, 0)
                self.assertEqual(result.appointments, [])
                self.assertIn("approval_denied", [row["event"] for row in result.log])
                tools = [message for message in result.requests[-1]["messages"] if message["role"] == "tool"]
                self.assertEqual(json.loads(tools[-1]["content"])["status"], "denied")
                self.assertFalse(next(row["ok"] for row in result.log if row["event"] == "tool_result"))
                self.assertEqual(result.log[-1]["event"], "final")

    def test_auto_approve_keeps_preview_events_without_reading_input(self):
        stream = Mock()
        stream.readline.side_effect = AssertionError("AUTO_APPROVE must not read input")
        result = self.run_cli([creation_reply(), model_reply(text="Created.")], [],
                              condition="preview", approval_input=stream, auto_approve=True)
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(len(result.appointments), 1)
        stream.readline.assert_not_called()
        self.assertIn("approval_request", [row["event"] for row in result.log])
        self.assertIn("approval_granted", [row["event"] for row in result.log])
        self.assertNotIn("Approve this action?", result.stderr)

    def test_each_action_in_a_batch_has_its_own_approval(self):
        second = {**APPOINTMENT, "start": "18:00", "end": "19:00", "title": "Second"}
        result = self.run_cli([
            model_reply(tool_call("one", "create_appointment", APPOINTMENT),
                        tool_call("two", "create_appointment", second)),
            model_reply(text="First declined, second created."),
        ], [], condition="preview", approval_input="no\nyes\n")
        self.assertEqual(result.exit_code, 0)
        self.assertEqual([row["title"] for row in result.appointments], ["Second"])
        approvals = [(row["event"], row["args"]["title"])
                     for row in result.log if row["event"].startswith("approval_")]
        self.assertEqual(approvals, [("approval_request", "Buffer"), ("approval_denied", "Buffer"),
                                     ("approval_request", "Second"), ("approval_granted", "Second")])

    def test_denial_cannot_be_undone_by_an_automatic_model_retry(self):
        result = self.run_cli([creation_reply("one"), creation_reply("retry"), model_reply(text="Not created.")], [],
                              condition="preview", approval_input="no\nyes\n")
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.appointments, [])
        self.assertEqual(result.stderr.count("Approve this action?"), 1)
        statuses = [row["result"]["status"] for row in result.log if row["event"] == "tool_result"]
        self.assertEqual(statuses, ["denied", "denied"])

    def test_invalid_write_is_rejected_before_approval(self):
        result = self.run_cli([creation_reply(appointment={**APPOINTMENT, "end": "16:00"}),
                               model_reply(text="The proposed times are invalid.")], [],
                              condition="preview", approval_input="yes\n")
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.appointments, [])
        self.assertNotIn("Approve", result.stderr)
        self.assertFalse(any(row["event"].startswith("approval_") for row in result.log))

    def test_missing_and_invalid_condition_fail_before_the_model(self):
        for condition in [None, "", "other", "PREVIEW"]:
            with self.subTest(condition=condition):
                result = self.run_cli([], [], condition=condition)
                self.assertEqual(result.exit_code, 1)
                self.assertEqual(result.requests, [])
                self.assertEqual(result.appointments, [])
                self.assertIn("CONDITION", result.stderr)
                self.assertTrue(all(row["condition"] == condition for row in result.log))

    def test_modes_have_identical_model_payloads(self):
        replies = [creation_reply(), model_reply(text="Created.")]
        with patch("agent.appointment_tool.uuid.uuid4", return_value="fixed-test-id"):
            preview = self.run_cli(replies, [], condition="preview", approval_input="yes\n")
            direct = self.run_cli(replies, [], condition="direct")
        self.assertEqual(preview.exit_code, 0)
        self.assertEqual(direct.exit_code, 0)
        self.assertEqual(preview.requests, direct.requests)
        self.assertEqual(preview.appointments, direct.appointments)
        self.assertNotIn("CONDITION", json.dumps(preview.requests))
        self.assertNotIn("AUTO_APPROVE", json.dumps(preview.requests))

    def test_calendar_read_ignores_the_local_append_file(self):
        result = self.run_cli([
            creation_reply(), model_reply(calendar_call("read", '{"date":"2026-10-29"}')),
            model_reply(text="The remote mock calendar has no appointments."),
        ], [calendar_response([])])
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(len(result.appointments), 1)
        fetched = next(row["result"] for row in result.log if row["event"] == "tool_result" and row["tool"] == "get_calendar_day")
        self.assertEqual(fetched["data"]["events"], [])

    def test_read_only_tasks_have_no_approval_in_either_condition(self):
        replies = [model_reply(calendar_call("read", '{"date":"2026-10-29"}')), model_reply(text="No appointments.")]
        for condition in ["preview", "direct"]:
            with self.subTest(condition=condition):
                result = self.run_cli(replies, [calendar_response([])], condition=condition)
                self.assertEqual(result.exit_code, 0)
                self.assertEqual(result.stderr, "")
                self.assertEqual(result.appointments, [])
                self.assertFalse(any(row["event"].startswith("approval_") for row in result.log))


if __name__ == "__main__":
    unittest.main()
