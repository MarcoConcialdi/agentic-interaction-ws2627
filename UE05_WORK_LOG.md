# UE05 work log

## Scope and baseline

- Started on 1 December 2026 from clean `main` at `6b8967ea1ac1e0d0ccd78556b1c6824393d722fa`.
- Moved the lecture and worksheet PDFs from Downloads into the course folder. Verified SHA-256 values before and after the moves: `dd0c613cd736043225bd8806d0d7dbff0ffa0edad5b4309cc4c25f90ad2e84c7` for the lecture and `e626c37ef9169a3b006af76f1f50ef5805a1e3b720083db5209ead3cf35c3ce0` for the worksheet.
- Read the complete UE05 worksheet and the relevant Amershi guideline slides, 59–60 of VL05.
- Applied the supervisor's clarification supplied by the user. `CONDITION` is selected manually through the environment and belongs to the Python execution layer. Both modes use the same model, tools, and system prompt. Direct executes the same write action immediately and reports afterward.
- Asked an independent subagent to derive the acceptance checklist and adversarial cases before implementation, then review the finished changes.
- Preserve the UE02 deliverable, all existing read tools, the bounded loop, and earlier behavior. The implementation was initially left uncommitted; the user subsequently requested commit and push to complete repository submission.

## Acceptance checklist

- [x] Validated appointment records append to local `var/calendar.jsonl`; `var/` is ignored and remote calendar reads are unchanged.
- [x] One irreversible-tool registry controls the approval boundary.
- [x] Missing or invalid `CONDITION` fails before model or tool execution.
- [x] Preview shows each concrete action and asks separately before writing; direct writes immediately and reports afterward.
- [x] No, blank input, and EOF deny the action; the model receives the denial and can finish normally.
- [x] `AUTO_APPROVE=1` approves preview actions without reading input.
- [x] Every JSONL event includes `condition`; preview records request and grant/denial events.
- [x] The model receives identical prompts, tool schemas, model settings, and condition-free results for equivalent successful actions in both modes.
- [x] Prior-sheet tasks work in both conditions.
- [x] README documents both modes and contains two sentences identifying guideline violations.
- [x] Independent review findings are resolved and verification is rerun.

## Verification record

Runtime traces stay in ignored `logs/`; test appointments stay in ignored `var/` or temporary test directories. Credentials are excluded from this log.

### Implementation round

- Added `appointment_tool.py` for validated, append-only appointment records and `execution.py` for the single irreversible-tool set, per-action approval, denial handling, and after-execution reports.
- Connected the executor to the existing loop. The condition, approval UI, and runtime log events stay outside model messages. Invalid write arguments are rejected before asking. An exact denied action cannot be retried automatically within the same run.
- Added strict condition validation and condition fields to every log line. The worksheet explicitly adds the approval event vocabulary to the earlier log contract.
- Added `var/` to `.gitignore`, startup examples to README, and the two-sentence G9/G15 discussion grounded in VL05 slides 59–60.
- Preserved all read-tool implementations and the UE02 document. Existing tests were adapted only for mandatory condition selection, four registered tools, and the local persistence path.

### Review and local testing, round 1

- Independent reviewer found no rubric-breaking production defect and passed nine independent harness groups covering modes, full request equality, approvals, denial/EOF, batch decisions, retries, invalid writes, and failed storage.
- Main automated suite passed 40 tests before the additional preview regression class was added.
- Reviewer identified an evidence gap: earlier regression tests initially defaulted to direct. Reviewer independently reran all 11 prior CLI tests in both modes, with 22 successful executions. Added a persistent preview regression class and a missing-calendar test so both-mode coverage stays reproducible.
- Reviewer found one README omission in the tool registry description. Updated it to include the appointment tool.
- Two development corrections were made before testing: moved the appointment import to the top of its module, and made denied tool results carry `ok: false`. Fixed a test assertion to require exit code 0 explicitly in both conditions and avoided accidentally discovering an imported TestCase twice.

### Final automated and process verification

- `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -q`: **53 tests passed**. Both the main agent and the independent reviewer ran the full suite successfully.
- `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tests/check_cli.py`: **15 real subprocess CLI checks passed** against a temporary localhost model/data fixture, with no external provider calls. The interactive test waited for the actual stderr approval question, confirmed the appointment file had not changed, then supplied yes and verified the append.
- Process checks also covered direct without input, no/blank/EOF, automatic approval, separate approvals for batched calls, missing/invalid condition, stdout/stderr separation, full successful-request equality after UUID normalization, and UE01/UE03/UE04 examples in both modes.
- `git diff --check` passed and `pip check` reported no broken requirements.
- Independently verified that `DELEGATION.md`, the calendar/weather/train/data-source implementations, and `requirements.txt` match the previous committed sheet. `var/` and `logs/` are ignored.

### Final independent review

- Reviewer task `/root/ue05_review` reviewed the implementation in multiple rounds, ran nine independent adversarial harness groups and the earlier 22-execution two-mode matrix, then reran the expanded 53-test suite.
- No remaining implementation defect or criterion gap was identified. The reviewer asked for persistent two-mode regressions and correction of the README registry description; both were completed and retested.
- The previous log-event restriction was intentionally extended only by the three approval events explicitly required by UE05. Every new UE05 event carries `condition`.
- After completing the evidence log, the reviewer independently reran all 15 real subprocess checks and matched all ten live receipt cases to their runtime traces, including approval events, condition fields, final outcomes, and model-step counts. The reviewer also verified the three retained test appointments and signed off with no material defect or missing criterion. Fixed the table spacing and clarified that the weather and train tools share the HTTP helper.

### Live provider verification

- Ran the worksheet's exact appointment task in preview with yes, direct, preview with no, and preview with `AUTO_APPROVE=1`. All four runs ended with `final` and exit 0. Successful cases added one appointment each; denial added none.
- Reran the UE01 single-day calendar task, UE03 two-day task, and UE04 combined train/weather task in both conditions. All six runs passed, without approval questions or appointment writes.
- For each paired successful task, compared the first complete model request in preview and direct; all pairs were identical. Offline and real-CLI tests also compare complete successful request sequences after normalizing generated UUIDs.
- Used **24 model requests and 26,346 provider-reported tokens** across the ten live cases. Requests were paced with a conservative rolling budget. The maximum measured usage in a 65-second window was **7,069 tokens**, below the inherited **8,000 tokens/minute** limit. No quota upgrade or paid-model change was made.
- Machine-readable receipt is in ignored `logs/ue05_live_verification.json`. The table below lists the corresponding runtime JSONL traces.

| Condition | Case | Model calls | Tokens | Appointments added | Runtime log |
| --- | --- | --- | --- | --- | --- |
| preview | write | 2 | 2005 | 1 | `logs/467c5076-dda1-42a5-b2c6-c9a0738b9607.jsonl` |
| direct | write | 2 | 1994 | 1 | `logs/b543c0c9-757e-4027-987d-50cb5f6b26fe.jsonl` |
| preview | deny | 2 | 1985 | 0 | `logs/a9c8325f-fb7e-4ff1-91c9-f54635bad42a.jsonl` |
| preview | write (AUTO_APPROVE=1) | 2 | 2174 | 1 | `logs/25bb207f-68c7-49d7-b891-111bddec29b6.jsonl` |
| preview | calendar | 2 | 2082 | 0 | `logs/2da0924d-8129-4931-9fca-1e26c7a174d1.jsonl` |
| direct | calendar | 2 | 2126 | 0 | `logs/1fb6bbeb-53ae-425d-9d9e-67cbece179ba.jsonl` |
| preview | multi | 3 | 3375 | 0 | `logs/8ec7d14d-4b2b-492a-9b65-a9099ea2ecbd.jsonl` |
| direct | multi | 3 | 3347 | 0 | `logs/855e7c0b-1b43-4f97-9593-71e59a566fcd.jsonl` |
| preview | travel | 3 | 3683 | 0 | `logs/aa70e371-9ebc-4aa5-8c74-d845f7b8d16a.jsonl` |
| direct | travel | 3 | 3575 | 0 | `logs/00f8378b-b2e2-4640-8a7a-94b4a024069f.jsonl` |

## Result and retained artifacts

All worksheet implementation criteria and the supervisor clarification are verified locally. The user subsequently clarified that repository submission must be included in completion, authorizing a dedicated UE05 commit and push. Final delivery checks compare the pushed `main` ref with that commit and confirm a clean working tree.

The three successful live creation checks intentionally left three test appointments for 29 October, 17:00–18:00 in ignored `var/calendar.jsonl`; they are local test artifacts and leave the remote mock calendar unchanged. Existing historical run logs remain intact, and new UE05 logs use the extended condition-aware format.
