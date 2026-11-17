# Calendar agent — Exercise 3

Python 3.11+ calendar assistant using an OpenAI-compatible Chat Completions API.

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
```

Successful runs print the answer to stdout and exit with code 0. Errors are
reported on stderr with exit code 1. Mock calendar data covers 26 October to
8 November 2026. An HTTP 404 is a normal `no_data` tool result, distinct from
an existing day whose `events` list is empty.

## How it works

1. `agent/__main__.py` loads configuration and opens the run log.
2. `agent/loop.py` asks the model to call a tool first. After each tool result,
   the model can request more lookups or finish with an answer.
3. `agent/calendar_tool.py` validates each date and reads
   `{DATA_BASE_URL}/calendar/{date}.json`. Each result goes back to the model
   with its original `tool_call_id`, including any lookup error.
4. Each step makes one model request. A complete answer ends the run with exit
   code 0. If six steps pass without an answer, the CLI exits with code 1.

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

The suite covers multiple steps, recovery after tool and model errors,
the step limit, and the existing calendar behavior. It uses no API quota.
For live checks, run the multi-date examples individually and inspect the
corresponding logs. The exercise gives a budget of 8,000 tokens per minute.
