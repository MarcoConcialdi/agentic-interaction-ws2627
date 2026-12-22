import copy
import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

ROOT = Path(__file__).resolve().parents[1]
APPOINTMENT = {"date": "2026-10-29", "start": "17:00", "end": "18:00", "title": "Buffer"}


def call(name, identifier, arguments):
    return {"id": identifier, "type": "function", "function": {
        "name": name, "arguments": json.dumps(arguments),
    }}


def reply(*calls, answer=None):
    message = {"role": "assistant", "content": answer}
    if calls:
        message["tool_calls"] = calls
    return {"id": "fixture", "object": "chat.completion", "created": 0, "model": "test-model",
            "choices": [{"index": 0, "message": message,
                         "finish_reason": "tool_calls" if calls else "stop"}]}


class FixtureHandler(BaseHTTPRequestHandler):
    def send_json(self, status, body):
        encoded = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append(body)
        self.send_json(200, self.server.replies.popleft())

    def do_GET(self):
        self.server.reads.append(self.path)
        if self.path.endswith("/context.json"):
            self.send_json(200, {"now": "2026-10-29T07:20", "quiet_hours": ["22:00", "07:00"],
                                 "home": "Ulm", "signals": []})
        elif "/calendar/" in self.path:
            self.send_json(200, {"events": []})
        elif "/weather/" in self.path:
            self.send_json(200, {"temp_c": 8, "condition": "Schauer", "rain_probability": 0.6})
        else:
            self.send_json(200, {"connections": [{"train": "TEST 123", "departure": "08:00"}]})

    def log_message(self, *_):
        pass


def main():
    with ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler) as server, tempfile.TemporaryDirectory() as directory:
        server.replies, server.requests, server.reads = deque(), [], []
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            root = Path(directory)
            shutil.copytree(ROOT / "agent", root / "agent", ignore=shutil.ignore_patterns("__pycache__"))
            base = f"http://127.0.0.1:{server.server_port}"
            (root / ".env").write_text(
                f"OPENAI_BASE_URL={base}/v1\nMODEL=test-model\nOPENAI_API_KEY=fixture-only-key\n"
                f"DATA_BASE_URL={base}/data\n"
            )
            excluded = {"MODEL", "DATA_BASE_URL", "CONDITION", "AUTO_APPROVE", "PYTHONPATH",
                        "TODAY", "TASK_ID", "CACHE_ONLY", "NOW"}
            environment = {key: value for key, value in os.environ.items()
                           if not key.startswith("OPENAI_") and key not in excluded
                           and not key.lower().endswith("_proxy")}
            environment.update(NO_PROXY="127.0.0.1", PYTHONDONTWRITEBYTECODE="1")
            calendar = root / "var" / "calendar.jsonl"
            count = 0

            def records():
                return [json.loads(line) for line in calendar.read_text().splitlines()] if calendar.exists() else []

            def run(label, replies, *, condition="preview", input_text="yes\n", auto=False,
                    expected_added=0, expected_exit=0, interactive=False,
                    reuse_cache=False, cache_only=False):
                nonlocal count
                # Each independent fixture scripts a different answer to the same task.
                cache = root / "var" / "cache"
                if not reuse_cache and cache.exists():
                    shutil.rmtree(cache)
                server.replies.clear()
                server.replies.extend(replies)
                server.requests.clear()
                server.reads.clear()
                before_records = records()
                before_logs = set((root / "logs").glob("*.jsonl"))
                env = dict(environment, TODAY="2026-10-28", TASK_ID=label)
                if cache_only:
                    env.update(CACHE_ONLY="1", OPENAI_API_KEY="", OPENAI_BASE_URL="")
                if condition is not None:
                    env["CONDITION"] = condition
                if auto:
                    env["AUTO_APPROVE"] = "1"
                command = [sys.executable, "-m", "agent", "Fixture verification task"]
                prefix = b""
                if interactive:
                    with subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.PIPE,
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
                        deadline = time.monotonic() + 15
                        while b"Approve this action?" not in prefix:
                            if time.monotonic() >= deadline:
                                process.kill()
                                raise AssertionError("Approval prompt did not arrive")
                            if select.select([process.stderr], [], [], 1)[0]:
                                part = os.read(process.stderr.fileno(), 4096)
                                assert part, prefix
                                prefix += part
                        assert records() == before_records
                        stdout, stderr = process.communicate(input=input_text.encode(), timeout=15)
                        exit_code = process.returncode
                else:
                    result = subprocess.run(command, cwd=root, env=env, input=input_text.encode(),
                                            capture_output=True, timeout=20)
                    stdout, stderr, exit_code = result.stdout, result.stderr, result.returncode
                assert exit_code == expected_exit, (label, stderr.decode(), stdout.decode())
                after_records = records()
                assert after_records[:len(before_records)] == before_records
                assert len(after_records) - len(before_records) == expected_added
                (path,) = set((root / "logs").glob("*.jsonl")) - before_logs
                raw = path.read_text()
                rows = [json.loads(line) for line in raw.splitlines()]
                fields = {"ts", "run_id", "event", "tool", "args", "ok", "model", "duration_ms", "condition"}
                assert all(fields <= row.keys() and row["condition"] == condition and row["task_id"] == label for row in rows)
                end = "final" if expected_exit == 0 else "error"
                assert [row["event"] for row in rows if row["event"] in {"final", "error"}] == [end]
                assert "fixture-only-key" not in raw + stdout.decode() + stderr.decode()
                assert not server.replies
                if expected_exit == 0:
                    assert stdout.decode().strip() == rows[-1]["answer"].strip()
                else:
                    assert not stdout
                count += 1
                print("PASS", label, flush=True)
                return rows, copy.deepcopy(server.requests), (prefix + stderr).decode()

            write = call("create_appointment", "create", APPOINTMENT)
            writes = [reply(write), reply(answer="Created.")]
            preview, preview_requests, text = run("interactive preview waits for yes before writing", writes,
                                                  expected_added=1, interactive=True)
            assert text.index("Plan:") < text.index("Approve") < text.index("Executed")
            assert [row["event"] for row in preview][2:4] == ["approval_request", "approval_granted"]
            direct, direct_requests, text = run("direct writes without asking and reports afterward", writes,
                                                condition="direct", input_text="", expected_added=1)
            assert "Executed" in text and "Approve" not in text and "Plan:" not in text
            assert preview_requests == direct_requests
            assert "id" not in json.loads(direct_requests[-1]["messages"][-1]["content"])["appointment"]
            before_id = records()[-1]["id"]
            cached, requests, text = run("cached write still needs preview approval", [], expected_added=1,
                                         reuse_cache=True, cache_only=True)
            assert not requests and "Approve" in text and cached[-1]["answer"] == "Created."
            assert records()[-1]["id"] != before_id
            denied, requests, _ = run("uncached denial fails offline without a write", [], input_text="no\n",
                                      expected_exit=1, reuse_cache=True, cache_only=True)
            assert not requests and "cache miss" in denied[-1]["error"]
            assert any(row["event"] == "approval_denied" for row in denied)
            for label, answer in [("no", "no\n"), ("blank", "\n"), ("EOF", "")]:
                rows, _, _ = run("preview " + label + " denies normally", [reply(write), reply(answer="Declined.")], input_text=answer)
                assert any(row["event"] == "approval_denied" for row in rows)
                assert next(row["result"]["status"] for row in rows if row["event"] == "tool_result") == "denied"
            rows, _, text = run("AUTO_APPROVE approves without a question", writes, auto=True, input_text="", expected_added=1)
            assert "Approve" not in text and any(row["event"] == "approval_granted" for row in rows)
            second = {**APPOINTMENT, "title": "Second", "start": "18:00", "end": "19:00"}
            rows, _, text = run("batched writes ask individually", [reply(write, call("create_appointment", "second", second)),
                                                                   reply(answer="First created, second declined.")],
                                input_text="yes\nno\n", expected_added=1)
            assert text.count("Approve this action?") == 2
            for condition in [None, "other"]:
                run("reject condition " + str(condition), [], condition=condition, expected_exit=1)
                assert not server.requests and not server.reads

            read_tasks = [
                [call("get_calendar_day", "calendar", {"date": "2026-10-29"})],
                [call("get_calendar_day", "first", {"date": "2026-10-29"}),
                 call("get_calendar_day", "second", {"date": "2026-10-30"})],
                [call("get_train_connections", "train", {"origin": "ulm", "destination": "muenchen", "date": "2026-10-29"}),
                 call("get_weather", "weather", {"city": "muenchen", "date": "2026-10-29"})],
            ]
            for index, calls in enumerate(read_tasks, 1):
                pair = []
                for condition in ["preview", "direct"]:
                    rows, requests, text = run(f"prior task {index} in {condition}", [reply(*calls), reply(answer="Data received.")],
                                                condition=condition, input_text="")
                    assert not text and not any(row["event"].startswith("approval_") for row in rows)
                    pair.append(requests)
                assert pair[0] == pair[1]
                reads = list(server.reads)
                rows, requests, _ = run(f"cached task {index} still reads live data", [], reuse_cache=True)
                assert not requests and server.reads == reads and rows[-1]["answer"] == "Data received."
            print(f"ALL {count} real CLI checks passed. No provider calls.", flush=True)
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
