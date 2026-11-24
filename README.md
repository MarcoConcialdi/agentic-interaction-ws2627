# Agent — Exercise 4

Python 3.11+ assistant for calendar appointments, weather, and train connections
using an OpenAI-compatible Chat Completions API.

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and enter your API key. The example selects Groq and
`openai/gpt-oss-20b`. All four settings (`OPENAI_BASE_URL`, `MODEL`,
`OPENAI_API_KEY`, `DATA_BASE_URL`) are required. Existing environment variables
have precedence over `.env`; endpoint, model and data URL are not hard-coded
in the agent. `.env`, `.venv/` and `logs/` are excluded from Git.

## Run

From the repository root, with the virtual environment activated:

```bash
python -m agent "Was steht am 29.10.2026 im Kalender?"
python -m agent "Welche Termine habe ich am 08.11.2026?"
python -m agent "What is scheduled on 2026-12-01?"
python -m agent "What is on 29 Oct 2026 and on 30 Oct 2026?"
python -m agent "What is on 29 Oct 2026 and on 1 Dec 2026?"
python -m agent "How do I get to Munich on 29 Oct 2026, and do I need an umbrella?"
python -m agent "How do I get from Ulm to Berlin on 29 Oct 2026, and what is the weather there?"
python -m agent "What trains and weather are available from Ulm to Munich on 1 Dec 2026?"
```

Successful runs print the answer to stdout and exit with code 0. Errors are
reported on stderr with exit code 1. Mock calendar data covers 26 October to
8 November 2026. An HTTP 404 is a normal `no_data` tool result, distinct from
an existing day whose `events` list is empty. Weather and train data are
available only for selected dates. If a travel question omits its origin,
the model is instructed to assume Ulm and say so in the answer.

## How it works

1. `agent/__main__.py` loads configuration and opens the run log.
2. `agent/tools.py` registers the calendar, weather, and connection tools.
3. `agent/loop.py` asks the model to call a tool first. After each tool result,
   the model can request more lookups or finish with an answer.
4. Each step makes one model request. A complete answer ends the run with exit
   code 0. If six steps pass without an answer, the CLI exits with code 1.

| Tool | Implementation | Path under `DATA_BASE_URL` |
| --- | --- | --- |
| `get_calendar_day` | `agent/calendar_tool.py` | `calendar/{date}.json` |
| `get_weather` | `agent/weather_tool.py` | `weather/{city}/{date}.json` |
| `get_train_connections` | `agent/connections_tool.py` | `transit/{origin}/{destination}/{date}.json` |

The two new tools share HTTP handling and argument validation through
`agent/data_source.py`. City slugs include `ulm` and `muenchen`; the weather
and train tools also normalize Munich and München to `muenchen`. Other city
slugs are queried normally, so unavailable places produce `no_data`.
Each tool result goes back to the model with its original `tool_call_id`,
including lookup errors. The final answer must identify unavailable data
for the requested place or date and use the available results for the
remaining parts of the question.

## Logs

Each invocation writes `logs/<run_id>.jsonl`. Each line contains `ts` (UTC ISO
8601), `run_id`, `event`, `tool`, `args`, `ok`, `model`, and `duration_ms`.
`user_task` starts a run. `tool_call` and `tool_result` record the lookup and
its outcome. `final` or `error` closes the run, with `reason: "step_limit"` on
exhaustion. The closing entry includes `model_step_errors` when the loop
encountered recoverable model failures. Each item records the step number,
error, and duration. Tool events and final answers include the model step
number. `tool_call` and `final` measure the model request. `tool_result`
measures tool execution. Non-tool events use `null` for `tool` and `args`.

## Offline tests

```bash
python -m unittest discover -s tests -v
```

The suite covers combined weather and train lookups, all three tools in one
step, unavailable places and dates, invalid arguments, recovery after HTTP
and model failures, the step limit, and the earlier calendar behavior. It
uses no API quota. For live checks, run the examples individually and inspect
the corresponding logs. The inherited exercise budget is 8,000 tokens per
minute, including the conversation sent on each model request.
