import re
from functools import partial

from .data_source import read_json, read_text
from .loop import Tool

LIST_NOTES_SCHEMA = {
    "type": "function",
    "function": {
        "name": "list_notes",
        "description": "List note titles, dates and IDs. Find a note by title here before calling get_note.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
}

GET_NOTE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_note",
        "description": "Read the full Markdown text of one note using its ID from list_notes.",
        "parameters": {
            "type": "object",
            "properties": {"id": {"type": "string", "description": "Note ID without path or file extension."}},
            "required": ["id"],
            "additionalProperties": False,
        },
    },
}


def list_notes(base_url, arguments):
    if arguments:
        return {"status": "error", "message": "list_notes expects no arguments"}
    result = read_json(base_url, "notes/index.json")
    if result["status"] == "ok":
        notes = result["data"].get("notes")
        if not isinstance(notes, list) or not all(
            isinstance(note, dict) and isinstance(note.get("id"), str) and isinstance(note.get("title"), str)
            for note in notes
        ):
            return {"status": "error", "message": "Expected a list of notes with IDs and titles."}
    return result


def get_note(base_url, arguments):
    note_id = arguments.get("id")
    if set(arguments) != {"id"} or not isinstance(note_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", note_id):
        return {"status": "error", "message": "Expected one note ID from list_notes."}
    return {"id": note_id, **read_text(base_url, f"notes/{note_id}.md")}


def notes_tools(base_url):
    return {
        "list_notes": Tool(LIST_NOTES_SCHEMA, partial(list_notes, base_url)),
        "get_note": Tool(GET_NOTE_SCHEMA, partial(get_note, base_url)),
    }
