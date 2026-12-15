import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import test_agent as helpers
from agent.execution import IRREVERSIBLE_TOOLS
from agent.notes_tool import get_note, list_notes
from test_agent import json_response, model_reply, tool_call

NOTE_ID = "2026-10-25-reisekosten"
INDEX = {"notes": [{"id": NOTE_ID, "title": "Reisekosten", "date": "2026-10-25",
                    "path": f"notes/{NOTE_ID}.md"}]}
TEXT = "# Reisekosten\n\nBahnfahrten bis 50 Euro ohne Voranmeldung, darüber vorher freigeben lassen.\n"


class NoteTests(unittest.TestCase):
    run_cli = helpers.AgentCliTests.run_cli

    def test_both_modes_read_the_index_and_full_note_without_approval(self):
        self.assertTrue(IRREVERSIBLE_TOOLS.isdisjoint({"list_notes", "get_note"}))
        requests = []
        for condition in ("preview", "direct"):
            result = self.run_cli([
                model_reply(tool_call("index", "list_notes", {})),
                model_reply(tool_call("note", "get_note", {"id": NOTE_ID})),
                model_reply(text="Bahnfahrten bis 50 Euro ohne Voranmeldung."),
            ], [json_response(INDEX), io.BytesIO(TEXT.encode())], task="Fasse Reisekosten zusammen.",
                condition=condition)
            self.assertEqual(result.exit_code, 0)
            self.assertEqual(result.stderr, "")
            self.assertEqual(result.appointments, [])
            self.assertEqual([call.args[0] for call in result.fetch.call_args_list], [
                "https://calendar.example.test/v1/notes/index.json",
                f"https://calendar.example.test/v1/notes/{NOTE_ID}.md",
            ])
            messages = [m for m in result.requests[-1]["messages"] if m["role"] == "tool"]
            self.assertEqual([json.loads(m["content"])["data"] for m in messages], [INDEX, TEXT])
            self.assertFalse(any(row["event"].startswith("approval_") or row["event"] == "guard_block"
                                 for row in result.log))
            requests.append(result.requests)
        self.assertEqual(*requests)

    def test_bad_arguments_are_rejected_before_fetching(self):
        with patch("agent.data_source.urlopen") as fetch:
            self.assertEqual(list_notes("https://data.test", {"id": NOTE_ID})["status"], "error")
            for args in [{}, {"id": None}, {"id": ""}, {"id": "../context"}, {"id": "a?b"},
                         {"id": "a.md"}, {"id": NOTE_ID, "path": "b"}]:
                self.assertEqual(get_note("https://data.test", args)["status"], "error")
            fetch.assert_not_called()

    def test_missing_and_invalid_responses(self):
        missing = HTTPError("https://data.test", 404, "Missing", {}, None)
        with patch("agent.data_source.urlopen", side_effect=[
            missing, missing, io.BytesIO(b"\xff"), json_response({"notes": [{}]}), json_response({"notes": []}),
        ]):
            self.assertEqual(list_notes("https://data.test", {})["status"], "no_data")
            self.assertEqual(get_note("https://data.test", {"id": NOTE_ID})["status"], "no_data")
            self.assertEqual(get_note("https://data.test", {"id": NOTE_ID})["status"], "error")
            self.assertEqual(list_notes("https://data.test", {})["status"], "error")
            self.assertEqual(list_notes("https://data.test", {})["data"], {"notes": []})
