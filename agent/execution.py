import json
import sys

IRREVERSIBLE_TOOLS = frozenset({"create_appointment"})


class ToolExecutor:
    def __init__(self, condition, log, *, auto_approve=False):
        if condition not in {"preview", "direct"}:
            raise ValueError("CONDITION must be set to preview or direct")
        self.condition = condition
        self.log = log
        self.auto_approve = auto_approve
        self._denied_actions = set()

    def execute(self, name, tool, arguments, step):
        if tool.validate is not None:
            try:
                arguments = tool.validate(arguments)
            except ValueError as exc:
                return {"status": "error", "message": str(exc)}
        if name not in IRREVERSIBLE_TOOLS:
            return tool.run(arguments)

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

    def request_approval(self, name, arguments, step, action):
        details = dict(tool=name, args=arguments, step=step)
        print("Plan: " + action, file=sys.stderr, flush=True)
        self.log.write("approval_request", **details)
        if self.auto_approve:
            approved = True
        else:
            print("Approve this action? [yes/no] ", end="", file=sys.stderr, flush=True)
            try:
                approved = sys.stdin.readline().strip().casefold() in {"yes", "y", "ja", "j"}
            except (EOFError, OSError, KeyboardInterrupt):
                approved = False
        event = "approval_granted" if approved else "approval_denied"
        self.log.write(event, **details, ok=approved)
        if not approved:
            print("Action declined.", file=sys.stderr, flush=True)
        return approved
