import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from .execution import ToolExecutor
from .loop import StepLimitError, run_agent
from .tools import available_tools

ROOT = Path(__file__).resolve().parent.parent


class RunLog:
    def __init__(self, model, condition=None):
        self.model = model
        self.condition = condition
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
            duration_ms=round(duration_ms, 2), **data,
        )
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")


def main():
    load_dotenv(ROOT / ".env", override=False)
    model = os.environ.get("MODEL", "")
    condition = os.environ.get("CONDITION")
    log = RunLog(model, condition)
    started = time.perf_counter()
    task = " ".join(sys.argv[1:]).strip()
    log.write("user_task", task=task)
    try:
        executor = ToolExecutor(condition, log, auto_approve=os.environ.get("AUTO_APPROVE") == "1")
        if not task:
            raise ValueError('Usage: python -m agent "your calendar question"')
        required = ("OPENAI_BASE_URL", "MODEL", "OPENAI_API_KEY", "DATA_BASE_URL")
        missing = [name for name in required if not os.environ.get(name, "").strip()]
        if missing:
            raise ValueError("Missing configuration: " + ", ".join(missing))
        with OpenAI(base_url=os.environ["OPENAI_BASE_URL"],
                    api_key=os.environ["OPENAI_API_KEY"], timeout=45, max_retries=0) as client:
            tools = available_tools(os.environ["DATA_BASE_URL"], ROOT / "var" / "calendar.jsonl")
            print(run_agent(client, model, task, tools, log, executor))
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
