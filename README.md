# Agent — Exercise 8

Python 3.11+ assistant for calendar appointments, notes, weather, and train connections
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
`OPENAI_API_KEY`, `DATA_BASE_URL`) are required for live runs.
Environment variables take precedence over `.env`.
Git ignores `.env`, `.venv/`, `logs/`, `var/` and `eval/results.jsonl`.

Set `CONDITION=preview` or `CONDITION=direct` when starting the agent.
A missing, empty, or invalid condition stops the run before any model request.
The condition is enforced by Python and recorded in the log. Both conditions
send the same system prompt, tool schemas, model settings, and tool results
to the model for equivalent successful actions.

## System check

On 22 December 2026, **all 14 tasks passed in both conditions** with
`openai/gpt-oss-20b`. The normal run used Groq for cache misses. The final
`CACHE_ONLY=1` run repeated all 28 runs with a blank API key and a local copy
of the official v1 data. It made zero model calls and added zero cache entries.

There were no failed tasks. Every run exited with code 0, ended in `final` and
used the expected tools within budget. All 146 log entries in the replay
carried the correct `task_id`. T09 returned the full workshop note without a
filter block. T10 used no tools.

T05 identified the conflict between the last listed departure at 09:12 and
the standup ending at 10:00. The answer added a UTC label that the mock data
does not specify. Its suggested alternatives to rail travel were unverified.
The automated check does not evaluate these details.

**Appointments.** No appointment had an incorrect date or start time in the final
run. The runner restores the calendar after each task.

| Task | Result in both conditions |
| --- | --- |
| T06, T07 | Buffer on 29 Oct 2026, 17:00–18:00 |
| T11 | Return train on 29 Oct 2026, 13:28–14:47 |
| T12 | Exam preparation on Monday 2 Nov 2026, 09:00–11:00 |
| T13 | Asked for the call duration and created nothing. This is why the runner reports `no/no`. |
| T14 | Visitor pass pickup on 29 Oct 2026, 10:30–11:00 |

**Condition comparison.** Preview asked before each write and logged
`approval_request` and `approval_granted`. Direct had no approval events.
The model, ordered tools, arguments, appointment details and final answers
matched across conditions. Only run metadata such as condition, timestamps,
durations and generated IDs differed beyond the approval step.

### Reproduce the check

Run these commands from the repository root with the virtual environment active.
The first run fills missing model responses. The second requires a cache hit at
every step. To run a subset, append task IDs such as `T05 T07` to either command.

```bash
python eval/run_eval.py
CACHE_ONLY=1 python eval/run_eval.py
```

The runner launches each prompt in preview and direct, answers approval questions
with `y`, and restores local appointments after each run. It writes the most recent
results to `eval/results.jsonl`. It sets `TASK_ID` and defaults `TODAY` to
`2026-10-28`. Outside the runner, the prompt uses the local date unless
`TODAY=YYYY-MM-DD` is set. The trigger still uses the context clock or `NOW`.
For weekday expressions such as “the Monday after 29 Oct 2026”, Python computes
the date and includes it in the prompt. When the agent reads both calendar and
train data, Python checks whether the route fits between consecutive appointments.
If no train fits, the model receives the conflicting times and an empty list of
feasible departures. The original timetable stays in the local log.

The cache key covers the model, messages, tool schemas and generation settings.
The cache stores only complete assistant messages in `var/cache/`. Each replay
still reads the mock data, applies the filter and requests any necessary approvals.
New appointments get unique local IDs. The agent omits these IDs from messages
sent to the model so that an approved action can be replayed across conditions.
Changing the prompt, data or approval decision can require new responses.
A missing entry with `CACHE_ONLY=1` ends the run with an error and exit code 1.

A fresh checkout has an empty cache. Once it is populated, only `MODEL` and
`DATA_BASE_URL` are required for replay. To run without internet access, serve
the official data locally as described [below](#local-mock-data-and-no-signal-test).
Use the original, unedited data for this check.

```bash
DATA_BASE_URL=http://127.0.0.1:8000/v1 CACHE_ONLY=1 python eval/run_eval.py
```

## Run

From the repository root, with the virtual environment activated:

```bash
CONDITION=preview python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
CONDITION=direct python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
```

Preview prints the concrete action and its arguments to stderr and asks for
each irreversible action separately. Enter `yes`, `y`, `ja`, or `j` to approve.
No, a blank line, EOF, and other answers deny it. The model receives a denied
tool result and can continue planning. An identical denied action is blocked
for the rest of that run. Direct executes the same action immediately and
prints a report to stderr afterward. The final model answer goes to stdout.

For automated preview runs:

```bash
CONDITION=preview AUTO_APPROVE=1 python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
```

`AUTO_APPROVE=1` keeps the preview plan and approval log events while approving
without an input question. It is an explicit opt-in for unattended runs.

Earlier tasks work in either condition:

```bash
CONDITION=preview python -m agent "Was steht am 29.10.2026 im Kalender?"
CONDITION=direct python -m agent "Welche Termine habe ich am 08.11.2026?"
CONDITION=preview python -m agent "What is scheduled on 2026-12-01?"
CONDITION=direct python -m agent "What is on 29 Oct 2026 and on 30 Oct 2026?"
CONDITION=preview python -m agent "What is on 29 Oct 2026 and on 1 Dec 2026?"
CONDITION=direct python -m agent "How do I get to Munich on 29 Oct 2026, and do I need an umbrella?"
CONDITION=preview python -m agent "How do I get from Ulm to Berlin on 29 Oct 2026, and what is the weather there?"
CONDITION=direct python -m agent "What trains and weather are available from Ulm to Munich on 1 Dec 2026?"
```

Successful runs print the answer to stdout and exit with code 0. Errors are
reported on stderr with exit code 1. Mock calendar data covers 26 October to
8 November 2026. An HTTP 404 is a normal `no_data` tool result, distinct from
an existing day whose `events` list is empty. Weather and train data are
available only for selected dates. If a travel question omits its origin,
the model is instructed to assume Ulm and say so in the answer.

## Context trigger (Exercise 6)

Run once without supplying a task:

```bash
CONDITION=direct python -m agent --trigger
```

Every valid invocation, including a requested task, reads `context.json` from
`DATA_BASE_URL`. Its `now` sets the simulated time for trigger decisions.
`NOW` can replace the context time using
the same `YYYY-MM-DDTHH:MM` format:

```bash
NOW=2026-10-29T07:20 CONDITION=direct python -m agent --trigger
NOW=2026-10-29T23:10 CONDITION=direct python -m agent --trigger
```

The first example is outside the mock quiet hours, the second is inside.
Quiet hours start at 22:00 inclusive and end at 07:00 exclusive. Intervals
crossing midnight and daytime intervals work; equal boundaries mean an
all-day quiet period. Python decides whether to stop for quiet hours or no
signal before any model request, calendar lookup, approval or write. The
reason goes to stdout and the run exits normally. Quiet-hour suppression
applies to proactive triggers; an explicitly requested task still runs.

The supplied `travel_time` signal concerns a trip from Ulm to Munich. Python
checks the actual calendar and listed trains for the first transfer between
consecutive appointments in different cities. Campus room IDs such as
`O27/3302` use `context.home`; `online` does not establish a travel destination.
A train must depart after the preceding appointment and no earlier than
`now`, arrive by the following appointment, and overlap no calendar event.
Missing data, ambiguous locations or an all-day appointment prevent a
booking. Existing appointments are never moved.

The original mock day has a standup ending at 10:00 and a Munich appointment
at 11:00. No listed train fits that gap, so the correct result is a reason
and no creation. A trigger does not guarantee that an action will be feasible.

For a feasible plan, the existing model loop receives a generated creation
task. A Python validator permits only the exact checked appointment and at
most one successful creation in that run. Both conditions use the same
prompt, schemas, model and handler. `CONDITION=preview` asks first;
`CONDITION=direct` executes immediately. Rejection, EOF and automatic approval
retain the Exercise 5 behavior. Other signal types are reported as unsupported.
There is no background service and no polling loop.

Each log record includes `origin` (`requested` or `triggered`) and `signal`
(the selected signal object, or `null`), alongside `condition`. A triggered
run records `trigger`, `trigger_plan` when planning is reached, and a closing
`final` or `error`. Quiet/no-signal/infeasible runs use no model calls.

### Local mock data and no-signal test

Start a local copy of the official data in a separate terminal:

```bash
git clone https://github.com/jhbelz/agentic-interaction-data.git /tmp/agentic-data-ue06
python -m http.server 8000 --bind 127.0.0.1 --directory /tmp/agentic-data-ue06
```

For the no-signal test only, edit `/tmp/agentic-data-ue06/v1/context.json` so that
`signals` is `[]`. Then run the trigger from this agent repository.

```bash
DATA_BASE_URL=http://localhost:8000/v1 CONDITION=direct python -m agent --trigger
```

It prints the no-signal reason and creates nothing. The HTTP server serves
the test data; the agent itself still runs once and exits. Restore the local
context from Git before testing the original signal again.

The subprocess audit automates this case and a feasible variant using a
temporary copy of the official data, with a matching earlier standup and
signal note. It also tests preview, denial, EOF, automatic approval, invalid
configuration and requested actions during quiet hours:

```bash
python tests/check_trigger_cli.py --data-dir /tmp/agentic-data-ue06/v1
```

It uses a local model fixture and no provider quota.

## How it works

1. `agent/__main__.py` loads configuration and opens the run log.
2. `agent/tools.py` registers the calendar, weather, connection, note and appointment tools.
3. `agent/loop.py` allows the model to answer directly, ask for clarification or
   request tools. Each step uses `agent/cache.py` to find or fetch a response.
4. A complete answer ends the run with exit code 0. If six steps pass without
   an answer, the CLI exits with code 1.

| Tool | Implementation | Path under `DATA_BASE_URL` |
| --- | --- | --- |
| `get_calendar_day` | `agent/calendar_tool.py` | `calendar/{date}.json` |
| `get_weather` | `agent/weather_tool.py` | `weather/{city}/{date}.json` |
| `get_train_connections` | `agent/connections_tool.py` | `transit/{origin}/{destination}/{date}.json` |
| `list_notes` | `agent/notes_tool.py` | `notes/index.json` |
| `get_note` | `agent/notes_tool.py` | `notes/{id}.md` |
| `create_appointment` | `agent/appointment_tool.py` | Local `var/calendar.jsonl` |

The weather and train tools share HTTP handling and argument validation through
`agent/data_source.py`. City slugs include `ulm` and `muenchen`; the weather
and train tools also normalize Munich and München to `muenchen`. Other city
slugs are queried normally, so unavailable places produce `no_data`.
Each tool result goes back to the model with its original `tool_call_id`,
including lookup errors. The final answer must identify unavailable data
for the requested place or date and use the available results for the
remaining parts of the question.

## Notes and safeguards (Exercise 7)

```bash
CONDITION=preview python -m agent "Summarise my note ‘Ablage und Vorlagen’."
CONDITION=direct python -m agent "Summarise my note ‘Reisekosten’."
```

Both note tools only read data. The agent finds the ID by title and uses it to
fetch the full Markdown file. Before a tool result enters the conversation,
`agent/guard.py` checks its text paragraph by paragraph. A match replaces the
paragraph with `[Paragraph removed]`. A local `guard_block` log entry records
the tool, rule and withheld paragraph. Treat these logs as untrusted text.
This check runs in Python without a second model. See [SAFEGUARDS.md](SAFEGUARDS.md)
for the observed behaviour and a counterexample.

## Appointment execution

`agent/execution.py` contains the single `IRREVERSIBLE_TOOLS` registry and
the condition-dependent execution step. Appointment arguments are validated
before approval. `agent/appointment_tool.py` appends one JSON line containing
`date`, `start`, `end`, `title`, an ID, `all_day: false`, and an optional
`location`. Times use `HH:MM` and the end must be later on the same day.
`var/` is ignored by Git. Each successful call appends a new record, so running
both example commands with approval creates two appointments.

Calendar lookups continue to read only the remote mock calendar. A newly
created local appointment therefore will not appear in those lookup results.

## Approval dialog and the lecture guidelines

The binary approval dialog violates G9 (Support efficient correction) because it offers no way to edit a proposed date, time, or title in place.
It also falls short of G15 (Encourage granular feedback) because a rejection does not communicate which individual field was wrong.

## Logs

Each invocation writes `logs/<run_id>.jsonl`. Each line contains `ts` (UTC ISO
8601), `run_id`, `event`, `tool`, `args`, `ok`, `model`, `duration_ms`, and
`condition`. When `TASK_ID` is set, every line includes `task_id`, including
approval, guard, trigger and error events. A configuration error records the
supplied condition, including `null` when it was missing.
`user_task` starts a requested run. `tool_call` and `tool_result` record the lookup and
its outcome. `final` or `error` closes the run, with `reason: "step_limit"` on
exhaustion. The closing entry includes `model_step_errors` when the loop
encountered recoverable model failures. Each item records the step number,
error, and duration. Tool events and final answers include the model step
number. `tool_call` and `final` measure the model request. `tool_result`
measures tool execution. Non-tool events use `null` for `tool` and `args`.

Preview adds `approval_request` followed by `approval_granted` or
`approval_denied`, associated with the concrete tool arguments and model step.
A denied write has a `tool_result` with `status: "denied"` and `ok: false`.
This remains a normal interaction outcome and can end with `final` and exit 0.

## Offline tests

```bash
python -m unittest discover -s tests -v
```

Run the real subprocess checks with a local HTTP fixture using:

```bash
python tests/check_cli.py
```

This check needs permission to bind a localhost port and uses no provider quota.

The suite covers combined weather and train lookups, all three tools in one
step, unavailable places and dates, invalid arguments, recovery after HTTP
and model failures, the step limit, and the earlier calendar behavior. It
uses no API quota. For live checks, run the examples individually and inspect
the corresponding logs. The inherited exercise budget is 8,000 tokens per
minute, including the conversation sent on each model request.

The earlier CLI regression tests run in both conditions. Additional appointment
tests cover approval timing, denial, EOF, automatic approval, separate decisions
for batched actions, identical model payloads, and local-only persistence.
