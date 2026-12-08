# UE06 work log and acceptance audit

## Scope and baseline

- Started 8 December 2026 from clean `main` at `210aaca17484d64d5d1cbebebb4b23b2145a97e4`, the submitted UE05 solution.
- Moved `UE06_Task_EN.pdf` from Downloads into the course folder and verified SHA-256 `c40a9958f3d7dc5cd82c3bfdaa2c0f09ec096126a70b43adaf85624341ebe0d9` before and after the move. Read and rendered the whole worksheet and reread UE05.
- Git checks initially stalled on iCloud placeholders. Requested local downloads through Foundation's `startDownloadingUbiquitousItem`; original contents were preserved. The clean baseline was confirmed after hydration. The existing virtual environment also required hydration.
- Read the official mock-data README, context, 29 October calendar and Ulm–Munich trains. The original signal has no feasible train between the 10:00 end in Ulm and 11:00 start in Munich.
- User authorizes implementation, changes to UE05 if helpful, regression checks, commit and push, and a detailed presentation explanation of both worksheets.

## Design and changes

- Add `context.py`: fresh HTTP context read on every valid requested or triggered invocation, validated minute-format time and `NOW`, quiet-hour calculation supporting midnight crossings.
- Add `travel_planning.py`: use actual calendar and train data to find a same-day, future connection between consecutive appointments in different cities, with no overlap anywhere in the calendar. No existing appointments are moved. Campus room identifiers use `context.home`; online appointments do not establish another travel destination.
- Keep quiet/no-signal and infeasible decisions in Python, before any model request or approval. A feasible trigger creates a task for the existing bounded loop.
- Reuse UE05's approval executor control flow. A trigger-specific tool wrapper retains the same schema and handler, validates the exact planned fields before approval, and permits at most one successful append per triggered run.
- Add `origin` and `signal` to run-log records. Trigger events record simulated time and quiet hours; planning records the proposed appointment or reason for no action.
- Requested tasks still run during quiet hours. Both modes retain the same system prompt, schemas and model; context time replaces the host date in the common prompt.

## Acceptance checklist

- [x] `--trigger` is a separate, one-shot entry point and terminates by itself.
- [x] Every valid invocation reads context through `DATA_BASE_URL`; `NOW` replaces its time.
- [x] All quiet-hour minutes and the start/end boundaries are enforced by Python, with a reason on stdout and no model/tool execution.
- [x] No signal produces no action; tested with a modified local copy of the official mock data.
- [x] Original mock signal produces no appointment because no feasible connection fits.
- [x] A modified feasible fixture creates exactly the validated appointment in either mode, respecting UE05 approval and denial.
- [x] Logs distinguish requested and triggered origins and include the actual signal and condition.
- [x] README shows inside/outside quiet hours and local-data testing.
- [x] UE05's full rubric and earlier exercises still pass in both conditions.
- [x] Presentation guide explains real Python syntax, important lines, control flow and design choices with diagrams.
- [x] Commit, push and exact remote-main hash verification complete repository delivery.

## Verification evidence

### Local environment and recovery

- iCloud repeatedly left tracked files, Git refs and Python packages as placeholders. Finder-control attempts timed out; manual download attempts did not reliably resolve the issue. Preserved the original course folder and all prior runtime artifacts.
- Created `/Users/marcoconcialdi/Developer/agentic-interaction-ws2627` outside iCloud by cloning the same repository at the exact baseline commit. Copied and SHA-256 verified all 18 current Python source/test files and the work log. Created a permanent local virtual environment with the existing `openai==2.54.0` and `python-dotenv==1.2.4` versions; requirements were unchanged.
- Linked the original `.env` in chat. After the user opened it on their phone, the Mac copy became locally available. Copied its Groq key into the new ignored `.env` without displaying it. The original configuration was preserved.

### Automated and real CLI checks

- `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -q`: **72 tests passed**, comprising all 53 earlier tests and 19 new trigger/context/planning tests. The quiet-hours test checks every minute of the day, plus daytime and equal-boundary intervals.
- `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tests/check_cli.py`: **15 real subprocess CLI checks passed**, retaining both-mode prior-sheet coverage.
- `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tests/check_trigger_cli.py --data-dir /private/tmp/ue06-mock-data/v1 --receipt logs/ue06_cli_verification.json`: **17 real triggered CLI checks passed** using a temporary local copy of the official data and a local model fixture; no provider quota used.
- The trigger audit covers original infeasibility, quiet hours in both modes, edited no-signal context in both modes, feasible creation in both modes, actual interactive approval timing, denial, EOF, automatic approval, time override after the last departure, all-day conflicts, missing context, missing condition, invalid NOW, mixed trigger/task syntax, and requested actions during quiet hours.
- Source data clone: `jhbelz/agentic-interaction-data` at `3e5afca0f2f1ef2eea0c2a44f959d3e64f629028`. The receipt records the original context SHA-256; original cloned data remain unchanged. Positive fixtures adjust both the standup interval and its signal note consistently.
- Corrected two test-fixture assumptions during development: after 08:13 a later listed train can still fit, so the test now checks the later choice and then no solution after 09:13; the HTTP fixture normalizes its root with `resolve()` because macOS temporary paths can resolve through `/private/var`.
- `git diff --check` passes and `pip check` reports no broken requirements. The UE02 deliverable, UE05 work log, appointment storage implementation, original read tools/data-source helper, and requirements remain unchanged.

### Live provider verification and follow-up

- Completed 14 main live checks: the original official trigger and quiet-hours case used no model calls; UE05 creation/denial, feasible UE06 creation/denial, and UE01/UE03/UE04 tasks ran against the real Groq model in both conditions. All passed. Two focused real-provider denial rechecks passed after clarifying the result wording. Runtime logs and receipts are retained under ignored `logs/`; all creation records were isolated in temporary test directories, preserving prior appointments.
- The initial live denial path correctly prevented writing and ended normally, but one model answer attributed rejection to the calendar service. Clarified both denial tool-result messages to say that the user did not approve the action. Approval logic, schemas and the shared prompt remain unchanged. Reran the full 72-test suite and both real CLI audits after this message clarification; both focused live denial rechecks subsequently passed without blaming the calendar service.


- Total live usage across both phases: **33 model requests, 36,983 provider-reported tokens**. Highest measured 65-second window: **5,316 tokens**, below the 8,000-token budget. The focused recheck began with a full conservative cooldown, so the phases did not overlap in that window. No quota upgrade, paid-model change or rate-limit failure occurred.
- Compared the complete first model request for each successful UE05 and UE06 preview/direct pair; paired requests matched. Unit and subprocess fixtures additionally compare complete successful request sequences after UUID normalization.
- Receipts: `logs/ue06_live_verification.json` and `logs/ue06_denial_recheck.json`. Archived the exact live verification scripts in ignored `logs/` as well. The original source data clone remains clean.

| Live case | Condition | Model calls | Tokens | Appointments added | Runtime log |
| --- | --- | --- | --- | --- | --- |
| UE06 original official signal | direct | 0 | 0 | 0 | `logs/ca77db9a-448c-4c58-9103-c50b1a4e4c1c.jsonl` |
| UE06 quiet hours with official context | direct | 0 | 0 | 0 | `logs/132b6e20-d977-4de3-bff5-6655d322635a.jsonl` |
| UE05 preview write | preview | 2 | 2142 | 1 | `logs/23addbe6-6585-4ec2-8d9f-ce236c090c37.jsonl` |
| UE05 direct write | direct | 2 | 1941 | 1 | `logs/8a2cd493-31b4-4cd9-8f58-d02303a10a15.jsonl` |
| UE05 preview denial | preview | 2 | 1977 | 0 | `logs/b73c3330-9d82-41b8-bfdf-74aec2b57010.jsonl` |
| UE06 feasible preview write | preview | 2 | 2326 | 1 | `logs/08923591-4270-4fbc-9540-a08a8af21c17.jsonl` |
| UE06 feasible direct write | direct | 2 | 2386 | 1 | `logs/76885f54-2454-4af4-b715-58511caa1ca1.jsonl` |
| UE06 feasible preview denial | preview | 2 | 2263 | 0 | `logs/ac30ccc8-4bd1-4ec4-ae41-42f641f9a229.jsonl` |
| UE01 single calendar preview | preview | 2 | 2061 | 0 | `logs/e7e544a2-1bda-43ab-b7f4-40c99ce6103a.jsonl` |
| UE03 two dates preview | preview | 3 | 3450 | 0 | `logs/5c881a25-89cc-4b9c-9881-fcc52ddc5071.jsonl` |
| UE04 train and weather preview | preview | 3 | 3558 | 0 | `logs/2b00e54c-6d80-4fd5-99a9-e7437463769a.jsonl` |
| UE01 single calendar direct | direct | 2 | 2143 | 0 | `logs/5fa60ed0-bd37-4e99-9a38-7a4a4c3a5982.jsonl` |
| UE03 two dates direct | direct | 3 | 3362 | 0 | `logs/013d90b5-335c-4422-86f7-eb468f5227fc.jsonl` |
| UE04 train and weather direct | direct | 3 | 3681 | 0 | `logs/4668ae18-29a5-461b-9177-73e5f5afab54.jsonl` |
| UE05 clarified preview denial | preview | 3 | 3406 | 0 | `logs/0a5c6a3c-09d4-4f63-aa06-e27d214bd111.jsonl` |
| UE06 clarified preview denial | preview | 2 | 2287 | 0 | `logs/b33e5f62-f162-43d5-92bd-4fd8c2c34744.jsonl` |

## UE05 criterion audit

| Requirement | Evidence |
| --- | --- |
| Append appointment fields locally; ignore var; preserve remote reads | Unchanged appointment writer; storage/validation tests; CLI persisted-record checks; ignored-path check before commit |
| Single irreversible-tool registry | `agent/execution.py:4`; all approval routing uses that set |
| Manual preview/direct; invalid or missing condition stops; stderr controls | Both-mode unit/CLI cases; interactive pre-write test; no-request configuration-error cases |
| No/blank/EOF deny normally; AUTO_APPROVE; model receives result | Earlier approval tests and subprocess cases, plus triggered denial/EOF/automatic approval |
| Every log line has condition; preview approval events | Assertions over all unit/CLI traces and live receipts |
| README both commands and two guideline sentences; same prompt/tools/model; earlier tasks work both modes | README retained; full successful-request comparisons; 53 preserved tests and both-mode CLI/live matrix |

## UE06 criterion audit

| Requirement | Evidence |
| --- | --- |
| One-shot `--trigger`, no supplied task | Exact argument check; actual subprocess runs terminate; mixed syntax rejected |
| Fresh context via DATA_BASE_URL; configurable NOW | Repeated-read unit test, localhost HTTP traces, original-data smoke cases, override tests |
| Quiet hours and no-signal rule in Python | 1,440-minute boundary test; no model/read-tool/write activity in quiet/no-signal CLI cases |
| Signal becomes work; no infeasible creation | Deterministic train/calendar filter; original negative and feasible positive fixtures; pre-approval plan restriction and single-write guard |
| Origin and actual signal in log | `RunLog` origin/signal fields and assertions on every triggered/requested trace |
| README inside/outside quiet hours; local no-signal test; prior sheets preserved | Documented commands, edited official local-data cases, preserved regression matrix |

## Presentation deliverable

- `UE05_UE06_PRESENTATION.md` contains approximately 3,000 words, real excerpts extracted from the current source, exact source line references, two Mermaid diagrams, syntax explanations, important failure risks, design choices and demonstration commands.
- The explanation covers short-circuit evaluation, early return, dataclasses, callable validators, partial application, append mode/context managers, model/tool call IDs, bounded iteration, datetime parsing, midnight-crossing quiet hours, sorting and zip, interval overlap, closures, nonlocal and dataclass replacement.

## Repository delivery

Implementation commit `238318e25306cf5c2e9d4c17d9a307f267b73440` was pushed to `origin/main`. A subsequent `git ls-remote --exit-code origin refs/heads/main` returned that exact hash, matching local HEAD; the active checkout was clean. This documentation follow-up records the verified delivery and adds presentation notes without changing tested source or tests.
