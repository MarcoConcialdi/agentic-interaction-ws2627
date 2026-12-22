import json
import os
import sys
import time
import uuid
from contextlib import nullcontext
from datetime import date, datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from .context import read_context
from .execution import ToolExecutor
from .guard import guard_result
from .loop import StepLimitError, run_agent
from .tools import available_tools
from .travel_planning import plan_travel, restrict_to_plan, travel_task

ROOT = Path(__file__).resolve().parent.parent


class RunLog:
    def __init__(self, model, condition=None, origin="requested"):
        self.model = model
        self.task_id = os.environ.get("TASK_ID")
        self.condition = condition
        self.origin = origin
        self.signal = None
        self.run_id = str(uuid.uuid4())
        self._model_step_errors = []
        (ROOT / "logs").mkdir(exist_ok=True)
        self.path = ROOT / "logs" / f"{self.run_id}.jsonl"

    def record_model_step_error(self, *, step, error, duration_ms):
        self._model_step_errors.append(
            dict(step=step, error=error, duration_ms=round(duration_ms, 2))
        )

    def write(self, event, *, tool=None, args=None, ok=True, duration_ms=0, **data):
        if event in {"final", "error"} and self._model_step_errors:
            data["model_step_errors"] = self._model_step_errors
        record = dict(
            ts=datetime.now(timezone.utc).isoformat(), run_id=self.run_id,
            event=event, tool=tool, args=args, ok=ok, model=self.model,
            condition=self.condition,
            origin=self.origin, signal=self.signal,
            duration_ms=round(duration_ms, 2), **data,
        )
        if self.task_id is not None:
            record["task_id"] = self.task_id
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")


def main():
    load_dotenv(ROOT / ".env", override=False)
    model = os.environ.get("MODEL", "")
    condition = os.environ.get("CONDITION")
    arguments = sys.argv[1:]
    triggered = arguments == ["--trigger"]
    log = RunLog(model, condition, "triggered" if "--trigger" in arguments else "requested")
    started = time.perf_counter()
    task = " ".join(arguments).strip()
    if not triggered:
        log.write("user_task", task=task)
    try:
        executor = ToolExecutor(condition, log, auto_approve=os.environ.get("AUTO_APPROVE") == "1")
        if not task or ("--trigger" in arguments and not triggered):
            raise ValueError('Usage: python -m agent "your task" OR python -m agent --trigger')
        cache_only = os.environ.get("CACHE_ONLY") == "1"
        required = ("MODEL", "DATA_BASE_URL")
        if not cache_only:
            required += ("OPENAI_BASE_URL", "OPENAI_API_KEY")
        missing = [name for name in required if not os.environ.get(name, "").strip()]
        if missing:
            raise ValueError("Missing configuration: " + ", ".join(missing))
        today = os.environ.get("TODAY", date.today().isoformat())
        try:
            if date.fromisoformat(today).isoformat() != today:
                raise ValueError
        except ValueError:
            raise ValueError("TODAY must use YYYY-MM-DD format and be a valid date") from None
        base_url = os.environ["DATA_BASE_URL"]
        context = read_context(base_url, os.environ.get("NOW"))
        appointment = None
        if triggered:
            log.signal = next((signal for signal in context.signals if signal["type"] == "travel_time"),
                              context.signals[0] if context.signals else None)
            log.write("trigger", now=context.now.isoformat(timespec="minutes"),
                      quiet_hours=[context.quiet_start.isoformat(timespec="minutes"),
                                   context.quiet_end.isoformat(timespec="minutes")])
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
                elif guard_result(appointment, log, tool="get_train_connections", step=0) != appointment:
                    reason, answer = "unsafe_plan", "No action: the travel plan contained suspicious text."
                else:
                    signal = guard_result(log.signal, log, tool="read_context", step=0)
                    task = travel_task(appointment, signal)
            if reason:
                log.write("final", step=0, reason=reason, answer=answer,
                          duration_ms=(time.perf_counter() - started) * 1000)
                print(answer)
                return 0
        provider = nullcontext() if cache_only else OpenAI(
            base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"],
            # Allow the SDK to honor short Retry-After delays while filling the cache.
            timeout=45, max_retries=3,
        )
        with provider as client:
            tools = available_tools(base_url, ROOT / "var" / "calendar.jsonl", context.home)
            if appointment is not None:
                tools["create_appointment"] = restrict_to_plan(tools["create_appointment"], appointment)
            print(run_agent(client, model, task, tools, log, executor,
                            today=today, cache_dir=ROOT / "var" / "cache"))
        return 0
    except Exception as exc:
        message = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__
        secret = os.environ.get("OPENAI_API_KEY")
        if secret:
            message = message.replace(secret, "[REDACTED]")
        reason = "step_limit" if isinstance(exc, StepLimitError) else "run_error"
        log.write("error", ok=False, error=message, reason=reason,
                  duration_ms=(time.perf_counter() - started) * 1000)
        print(f"Error: {message}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
