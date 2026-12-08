# Presenting Exercises 5 and 6

Exercise 5 adds controlled execution: the model requests an action, while Python decides whether approval is required before executing it. Exercise 6 adds a second source of work: a context signal can generate a task without a human typing one. The new path uses the existing model loop and the same approval executor.

The current working checkout is outside iCloud at `/Users/marcoconcialdi/Developer/agentic-interaction-ws2627`. The original course folder, worksheet PDFs, earlier logs and local test appointments were preserved. Runtime configuration belongs in the checkout's ignored `.env`.

## 1. Architecture and responsibilities

| File | Responsibility |
| --- | --- |
| `agent/__main__.py` | Configuration, requested/triggered entry points, run log, final output |
| `agent/context.py` | Fresh context read, simulated time, quiet hours |
| `agent/travel_planning.py` | Timetable feasibility, generated task, restriction to one validated creation |
| `agent/loop.py` | Model requests, tool-call/result protocol, bounded iteration |
| `agent/execution.py` | Irreversible-tool registry, approval, execution and reporting |
| `agent/appointment_tool.py` | Appointment field validation and append-only JSONL storage |
| Existing read-tool modules | Remote mock calendar, weather and train lookups |

```mermaid
flowchart TD
    S["CLI invocation"] --> C["Read context.json and apply NOW"]
    C --> O{"Requested or triggered?"}
    O -->|Requested| L["Existing model/tool loop"]
    O -->|Triggered| Q{"Quiet hours or no signal?"}
    Q -->|Yes| N["Print reason, log final, exit"]
    Q -->|No| P["Python checks calendar and trains"]
    P --> F{"Feasible travel appointment?"}
    F -->|No| N
    F -->|Yes| G["Generate task and restrict the write tool"]
    G --> L
    L --> E["Python executor: validate, approve if preview, execute"]
    E --> W[("Local var/calendar.jsonl")]
    E -->|Tool result| L
    L --> A["Final answer on stdout"]
```

The trigger path's quiet-hour and feasibility decisions happen before a model request. The model still requests the feasible creation and produces the final explanation. This separates natural-language interaction from decisions that must be enforced consistently.

## 2. Selecting the entry point

[agent/__main__.py, lines 55–61](agent/__main__.py#L55)

```python
    arguments = sys.argv[1:]
    triggered = arguments == ["--trigger"]
    log = RunLog(model, condition, "triggered" if "--trigger" in arguments else "requested")
    started = time.perf_counter()
    task = " ".join(arguments).strip()
    if not triggered:
        log.write("user_task", task=task)
```

`sys.argv` is a list of command-line strings. `[1:]` is a slice that removes the program name. `arguments == ["--trigger"]` compares complete lists: only that single flag selects the trigger path. Supplying the flag together with a task is rejected later.

`" ".join(arguments)` combines a requested task's arguments into one string, and `.strip()` removes leading/trailing whitespace. `RunLog(...)` constructs a per-run object. The expression `"triggered" if ... else "requested"` is Python's conditional expression; its value becomes the log's origin.

Every valid invocation reads context, including requested tasks. A requested task remains executable during quiet hours because the user explicitly initiated it. The quiet-hour policy governs proactive triggers.

## 3. Exercise 5: tools and execution

[agent/loop.py, lines 13–17](agent/loop.py#L13)

```python
@dataclass(frozen=True)
class Tool:
    schema: dict
    run: Callable[[dict], dict]
    validate: Callable[[dict], dict] | None = None
```

`@dataclass` generates an initializer for these fields. `frozen=True` prevents rebinding a Tool object's fields. `schema` describes the function to the model; `run` is the actual Python function; `validate` optionally checks arguments before execution.

`Callable[[dict], dict]` describes a callable that takes one dictionary and returns a dictionary. `| None` means the validator can also be absent. These are type annotations: Python still needs the explicit runtime checks in the validator. A schema by itself does not enforce correct execution.

The appointment tool uses `functools.partial(create_appointment, calendar_path)` to bind the storage path in advance. The executor can therefore call every tool with the same `tool.run(arguments)` interface, while each tool retains its own implementation.

`IRREVERSIBLE_TOOLS = frozenset({"create_appointment"})` in `agent/execution.py:4` is the single registry. A `frozenset` supports membership checks without allowing accidental additions during a run. Read tools bypass the approval step.

[agent/execution.py, lines 25–35](agent/execution.py#L25)

```python
        action = name + " " + json.dumps(arguments, ensure_ascii=False, sort_keys=True)
        if action in self._denied_actions:
            return {"status": "denied", "message": "The user did not approve this action. Do not retry it."}
        if self.condition == "preview" and not self.request_approval(name, arguments, step, action):
            self._denied_actions.add(action)
            return {"status": "denied", "message": "The user did not approve this action. Nothing was executed. Continue without retrying it."}

        result = tool.run(arguments)
        report = "Executed " if result["status"] == "ok" else "Failed "
        print(report + action, file=sys.stderr, flush=True)
        return result
```

The most important expression is `self.condition == "preview" and not self.request_approval(...)`. Python evaluates `and` from left to right and short-circuits: in direct mode, the left side is false, so `request_approval` is never called. In preview, a false approval makes `not ...` true and the early `return` prevents execution.

Both successful paths reach the same `tool.run(arguments)` line. The report is printed after the handler returns. `file=sys.stderr` selects the control/report stream, and `flush=True` makes the text immediately visible.

`sort_keys=True` makes the serialized action stable even when dictionary keys arrive in a different order. `_denied_actions` stores those action descriptions. An identical declined action cannot be retried automatically to obtain a different answer.

The mode is read from the environment and validated in the executor constructor. It is never added to model messages or tool schemas. The model, system prompt and tool definitions remain the same in both conditions.

[agent/execution.py, lines 44–50](agent/execution.py#L44)

```python
            print("Approve this action? [yes/no] ", end="", file=sys.stderr, flush=True)
            try:
                approved = sys.stdin.readline().strip().casefold() in {"yes", "y", "ja", "j"}
            except (EOFError, OSError, KeyboardInterrupt):
                approved = False
        event = "approval_granted" if approved else "approval_denied"
        self.log.write(event, **details, ok=approved)
```

`readline()` reads one input line. `.strip().casefold()` removes whitespace and normalizes case, then `in {...}` returns a boolean. Only the listed affirmative responses grant approval. A blank line becomes an empty string. EOF also normally returns an empty string, so it is denied through the same membership test.

The `except` block handles input errors and interruption as denial. The conditional expression selecting `approval_granted` or `approval_denied` records the actual decision. With `AUTO_APPROVE=1`, an earlier branch sets `approved=True` without reading stdin, while retaining the preview plan and approval events.

The required lecture reflection is also documented in the README. G9 (Support efficient correction) is violated because the binary dialog offers no inline editing of an incorrect date, time or title. G15 (Encourage granular feedback) is underserved because a rejection does not identify which field was wrong. The exercise requires the binary approval mechanism, while this reflection explains its interaction-design limitations.

In the live paired runs, the captured initial model requests matched exactly. Response wording varied between some runs. The controlled difference between conditions remains the Python approval step; the implementation does not insert a different instruction into the model prompt.

## 4. The actual write

[agent/appointment_tool.py, lines 50–59](agent/appointment_tool.py#L50)

```python
def create_appointment(calendar_path, arguments):
    appointment = validate_appointment(arguments)
    appointment.update(id=str(uuid.uuid4()), all_day=False)
    try:
        calendar_path.parent.mkdir(parents=True, exist_ok=True)
        with calendar_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(appointment, ensure_ascii=False) + "\n")
    except OSError:
        return {"status": "error", "message": "Could not append the appointment to the local calendar."}
    return {"status": "ok", "appointment": appointment}
```

`def create_appointment(calendar_path, arguments)` defines a function with two parameters: the destination path and the proposed appointment dictionary. It first validates the date, fixed-width times, a later end time on the same day, a nonempty title, and optional location.

`appointment.update(...)` adds the generated ID and `all_day=False`. The validator returned a copied dictionary, so this metadata addition does not mutate the caller's arguments.

`calendar_path.open("a", ...)` is the critical storage line: append mode preserves previous records. `with` is a context manager that closes the stream on exit, including when an exception occurs. `json.dumps(...) + "\n"` writes one JSON record per line. An `OSError` returns an error result, allowing truthful failure reporting.

The local file is ignored by Git. Calendar lookups continue to read the remote mock data, as required by Exercise 5. The generic writer validates fields; the triggered travel path additionally checks the timetable and calendar. Successful separate invocations can append duplicate appointments, so demonstrations should use temporary test data when appropriate.

```mermaid
sequenceDiagram
    participant M as Model
    participant P as Python executor
    participant U as User/terminal
    participant F as Local calendar file
    M->>P: create_appointment(arguments)
    P->>P: Validate fields and any trigger restriction
    alt CONDITION=preview
        P->>U: Plan and approval question on stderr
        U-->>P: Yes or no/EOF
    else CONDITION=direct
        P->>P: Continue immediately
    end
    alt Approved or direct
        P->>F: Append one JSON line
        P->>U: Report outcome on stderr
        P-->>M: Tool result
    else Declined
        P-->>M: Denied tool result
    end
    M-->>P: Final natural-language answer
    P->>U: Answer on stdout
```

## 5. The model/tool loop

[agent/loop.py, lines 90–101](agent/loop.py#L90)

```python
def run_agent(client, model, task, tools, log, executor, *, max_steps=MAX_STEPS, now=None):
    messages = initial_messages(task, now)
    tool_schemas = [tool.schema for tool in tools.values()]
    has_tool_result = False
    for step in range(1, max_steps + 1):
        started = time.perf_counter()
        try:
            response = client.chat.completions.create(
                model=model, messages=messages, tools=tool_schemas,
                tool_choice="auto" if has_tool_result else "required",
                max_completion_tokens=MAX_COMPLETION_TOKENS,
            )
```

`range(1, max_steps + 1)` produces step numbers from one through six by default; Python excludes the upper bound. These are model requests, not individual tool calls. One response can contain several tool calls, which are executed sequentially.

`tool_choice="required"` forces a tool call on the first successful response. After a tool result, `"auto"` allows another call or a final answer. The six-request bound also includes recoverable model failures, so the loop cannot run indefinitely.

[agent/loop.py, lines 116–124](agent/loop.py#L116)

```python
            if calls:
                messages.append(assistant_tool_message(message, calls))
                for call in calls:
                    messages.append(run_tool(call, tools, log, step, duration_ms, executor))
                has_tool_result = True
                continue
            if has_tool_result and choice.finish_reason == "stop" and message.content and message.content.strip():
                log.write("final", step=step, reason="answer", answer=message.content, duration_ms=duration_ms)
                return message.content
```

`messages.append(...)` extends the conversation with the assistant's calls and each Python tool result. The result retains its matching `tool_call_id`; the provider needs that ID to associate a result with its request.

`continue` starts the next model step after tools finish. `return message.content` exits `run_agent` when a complete final answer arrives. A denial is an ordinary tool result, so the model can acknowledge it and finish normally. A step-limit exception is handled as an error rather than a successful answer.

## 6. Exercise 6: context and simulated time

[agent/context.py, lines 31–41](agent/context.py#L31)

```python
def read_context(base_url, now_override=None):
    result = read_json(base_url, "context.json")
    if result["status"] != "ok":
        raise ValueError("Cannot read context.json: " + result["message"])
    data = result["data"]
    value = now_override if now_override is not None else data.get("now")
    if not isinstance(value, str) or len(value) != 16:
        raise ValueError("Context now and NOW must use YYYY-MM-DDTHH:MM format")
    now = datetime.fromisoformat(value)
    if now.isoformat(timespec="minutes") != value:
        raise ValueError("Context now and NOW must use YYYY-MM-DDTHH:MM format")
```

`read_context(base_url, now_override=None)` takes the data endpoint and an optional override. `read_json(base_url, "context.json")` performs a fresh read on every invocation; there is no cached context that could hide an edited signal.

`now_override if now_override is not None else data.get("now")` selects the supplied override explicitly. An empty `NOW` value is therefore validated and rejected instead of silently falling back. `datetime.fromisoformat` parses the timestamp; the length and round-trip formatting checks enforce the mock's exact minute format.

The `Context` dataclass stores a parsed datetime, two parsed clock times, the home city and signal objects. `frozen=True` prevents rebinding those fields; it does not make nested lists/dictionaries immutable. The program treats them as read-only.

The common model prompt receives the context date through the `now` parameter. Runtime `ts` values in logs still use real UTC time. Keeping these two clocks separate makes the simulated October dataset reproducible.

[agent/context.py, lines 24–28](agent/context.py#L24)

```python
    def in_quiet_hours(self):
        current = self.now.time()
        if self.quiet_start < self.quiet_end:
            return self.quiet_start <= current < self.quiet_end
        return current >= self.quiet_start or current < self.quiet_end
```

`self` refers to this Context instance. For a daytime interval, Python's chained comparison `start <= current < end` includes the start and excludes the end.

For 22:00–07:00, the interval crosses midnight, so the last line uses `or`: either it is at least 22:00 or it is earlier than 07:00. Using `and` there would allow no time at all. Thus 22:00 and 06:59 are quiet, while 07:00 and 21:59 are not. Equal boundaries intentionally mean an all-day quiet period.

The unit test checks every one of the 1,440 minutes of a day, along with daytime and equal-boundary cases.

## 7. Deciding whether there is work

[agent/__main__.py, lines 79–97](agent/__main__.py#L79)

```python
            reason, answer = "", ""
            if context.in_quiet_hours():
                reason, answer = "quiet_hours", "No action: the current context time is within quiet hours."
            elif log.signal is None:
                reason, answer = "no_signal", "No action: the context contains no signal."
            elif log.signal["type"] != "travel_time":
                reason, answer = "unsupported_signal", "No action: this signal type is not supported."
            else:
                appointment, explanation = plan_travel(base_url, context)
                log.write("trigger_plan", appointment=appointment, explanation=explanation)
                if appointment is None:
                    reason, answer = "no_feasible_solution", explanation
                else:
                    task = travel_task(appointment, log.signal)
            if reason:
                log.write("final", step=0, reason=reason, answer=answer,
                          duration_ms=(time.perf_counter() - started) * 1000)
                print(answer)
                return 0
```

The `if`/`elif` chain gives quiet hours priority, then checks for no signal, then rejects unsupported signal types. The current supported type is `travel_time`, supplied by the official mock context. A different type produces a clear no-action reason.

`appointment, explanation = plan_travel(...)` unpacks the function's two return values. An appointment value of `None` means that no validated creation is available. The final early `return 0` ends this invocation normally, before constructing an API client or calling the model. The explanation is printed to stdout and logged with `step=0`.

This is a deterministic Python rule. A model response cannot override quiet hours or invent a feasible train on this path.

## 8. Checking whether the trip fits

[agent/travel_planning.py, lines 40–46](agent/travel_planning.py#L40)

```python
        events = sorted(events, key=lambda event: event["start"])
        for previous, following in zip(events, events[1:]):
            origin = appointment_city(previous, context.home)
            destination = appointment_city(following, context.home)
            if origin is None or destination is None or origin == destination:
                continue
            trains = get_train_connections(base_url, origin, destination, requested_date)
```

`sorted(..., key=lambda event: event["start"])` orders events by their start strings. `lambda` is an anonymous function selecting the comparison key. String ordering works because the earlier checks enforce fixed-width `HH:MM` values.

`events[1:]` omits the first item, and `zip(events, events[1:])` pairs each event with its successor. The planner examines the first transfer between consecutive appointments in different cities. Campus room IDs use the context's home city; explicit city names are normalized through the existing helper. Online events do not establish another travel destination.

The signal type identifies travel work; the current calendar and timetable provide the scheduling facts. The program does not extract times from arbitrary natural-language notes or move existing meetings.

[agent/travel_planning.py, lines 56–59](agent/travel_planning.py#L56)

```python
                if (departure >= previous["end"] and arrival <= following["start"]
                        and parse_clock(departure) >= context.now.time()
                        and not any(departure < event["end"] and arrival > event["start"] for event in events)):
                    candidates.append(connection)
```

All three `and` conditions must hold: departure is after the preceding appointment, arrival is before the following appointment, and departure has not passed. The additional `not any(...)` checks the candidate against every calendar event, including long events that started earlier.

Two intervals overlap when `departure < event_end` and `arrival > event_start`. The strict inequalities allow exact boundaries: a train may depart when the preceding meeting ends or arrive when the next meeting starts. `any` consumes a generator and stops at the first overlap; `not any` means no event conflicts.

For the original mock day, the standup ends at 10:00 and the Munich appointment starts at 11:00. Every listed train departs before 10:00. The correct result is no feasible trip and no appointment. The agent does not alter either meeting to manufacture a solution.

In the positive test fixture, the standup ends at 08:00 and a listed 08:12–09:33 train fits before 11:00. At simulated 08:13 the planner can choose a later listed train; after the last departure it creates nothing. These fixtures demonstrate that the result follows the data rather than a fixed no-action answer.

The current exercise checks timetable-level feasibility using the mock data. Walking durations between a station and a building are not present in the dataset, so the implementation does not invent extra transfer times. Missing or invalid scheduling data prevents a booking.

## 9. Keeping the model inside the checked plan

[agent/travel_planning.py, lines 89–106](agent/travel_planning.py#L89)

```python
def restrict_to_plan(tool, appointment):
    created = False

    def validate(arguments):
        arguments = validate_appointment(arguments)
        if created:
            raise ValueError("This triggered run has already created its appointment")
        if arguments != appointment:
            raise ValueError("Only the validated travel appointment may be created in this triggered run")
        return arguments

    def run(arguments):
        nonlocal created
        result = tool.run(arguments)
        created = result["status"] == "ok"
        return result

    return replace(tool, validate=validate, run=run)
```

`restrict_to_plan(tool, appointment)` returns a Tool with the same schema and original write handler, wrapped for this triggered run. The nested functions form a closure: both retain access to `appointment` and `created` after the outer function returns.

`arguments != appointment` rejects changed times, titles or locations before approval. `nonlocal created` is essential: it updates the variable in the enclosing function. Without it, an assignment inside `run` would create a new local variable and the shared flag would stay false, allowing duplicate writes.

After one successful handler result, `created=True` makes later calls fail validation before another approval question. A denied action is separately blocked by UE05's existing denial registry. `replace(tool, ...)` constructs another frozen dataclass instance with replacement callables; it leaves the model-visible schema unchanged.

This reuses the validator hook already present in Exercise 5. It keeps trigger restrictions separate from general appointment creation, while the central irreversible-tool registry and approval behavior remain unchanged.

## 10. Logging and the presentation demo

Every new record contains `condition`, `origin` and `signal`. Requested runs have `origin="requested"` and `signal=null`. Triggered runs record the selected signal object, simulated time, the planning result, and a final outcome. Approval events still identify each concrete action. Logs are not sent as model messages.

For a short presentation:

1. Explain the common model → Python tool → model loop.
2. Show the manual `CONDITION` setting and run the same UE05 creation in preview and direct. Explain short-circuit evaluation and the shared `tool.run` line.
3. Show `--trigger` with `NOW=2026-10-29T23:10`: Python reports quiet hours and stops before model execution.
4. Run outside quiet hours with the original context. Explain why no listed train fits the 10:00–11:00 gap.
5. Show the no-signal local-data case and the feasible fixture. Explain the overlap expression and the single-use closure.
6. Point to condition/origin/signal in the runtime log and the regression evidence.

```bash
source .venv/bin/activate
CONDITION=preview python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
CONDITION=direct python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
NOW=2026-10-29T23:10 CONDITION=direct python -m agent --trigger
NOW=2026-10-29T07:20 CONDITION=direct python -m agent --trigger
```

Run the deterministic demonstrations without provider quota:

```bash
python -m unittest discover -s tests -q
python tests/check_cli.py
git clone https://github.com/jhbelz/agentic-interaction-data.git /tmp/agentic-data-ue06
python tests/check_trigger_cli.py --data-dir /tmp/agentic-data-ue06/v1
```

The CLI checks start temporary local HTTP fixtures, exercise the actual subprocess entry point, and verify persisted records, stdout/stderr, approval timing and log fields. The trigger audit edits a temporary copy of the official context and calendar. Its model replies are fixtures; these checks establish orchestration and enforcement, while live-provider checks separately establish actual model behavior.

The checked suite currently contains 72 unit tests, 15 earlier-sheet CLI checks and 17 trigger CLI checks. The acceptance audit and any live-provider receipts are recorded in `UE06_WORK_LOG.md` and ignored runtime logs. Earlier source artifacts, the UE02 delegation document and UE05 work log are retained.
