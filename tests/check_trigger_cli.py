import argparse
import copy
import hashlib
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

from check_cli import call, reply

ROOT = Path(__file__).resolve().parents[1]


class DataAndModelHandler(BaseHTTPRequestHandler):
    def send_json(self, status, data):
        content = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        self.server.reads.append(self.path)
        path = (self.server.data / self.path.removeprefix("/data/")).resolve()
        if not path.is_relative_to(self.server.data) or not path.is_file():
            self.send_json(404, {"error": "No fixture data"})
        else:
            self.send_json(200, json.loads(path.read_text()))

    def do_POST(self):
        self.server.requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        if self.server.replies:
            self.send_json(200, self.server.replies.popleft())
        else:
            self.send_json(500, {"error": {"message": "Unexpected model request"}})

    def log_message(self, *_):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--receipt", type=Path)
    options = parser.parse_args()
    source = options.data_dir.resolve()
    original_context = json.loads((source / "context.json").read_text())
    original_day = json.loads((source / "calendar/2026-10-29.json").read_text())
    cases = []
    with tempfile.TemporaryDirectory() as directory, ThreadingHTTPServer(("127.0.0.1", 0), DataAndModelHandler) as server:
        root = Path(directory)
        shutil.copytree(ROOT / "agent", root / "agent", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(source, root / "data")
        server.data = (root / "data").resolve()
        server.requests, server.reads, server.replies = [], [], deque()
        Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        (root / ".env").write_text(f"OPENAI_BASE_URL={base}/v1\nMODEL=fixture-model\n"
                                  f"OPENAI_API_KEY=fixture-only-key\nDATA_BASE_URL={base}/data\n")
        environment = {key: value for key, value in os.environ.items()
                       if not key.startswith("OPENAI_") and key not in
                       {"MODEL", "DATA_BASE_URL", "CONDITION", "AUTO_APPROVE", "NOW", "PYTHONPATH",
                        "TODAY", "TASK_ID", "CACHE_ONLY"}
                       and not key.lower().endswith("_proxy")}
        environment.update(NO_PROXY="127.0.0.1", PYTHONDONTWRITEBYTECODE="1")
        context_path = server.data / "context.json"
        day_path = server.data / "calendar/2026-10-29.json"
        calendar = root / "var/calendar.jsonl"

        def records():
            return [json.loads(line) for line in calendar.read_text().splitlines()] if calendar.exists() else []

        def run(label, *, condition="direct", now=None, added=0, model_replies=(), approval="", auto=False,
                reason="answer", exit_code=0, interactive=False, arguments=None):
            cache = root / "var" / "cache"
            if cache.exists():
                shutil.rmtree(cache)
            server.requests.clear()
            server.reads.clear()
            server.replies = deque(copy.deepcopy(model_replies))
            before, logs = records(), set((root / "logs").glob("*.jsonl"))
            env = dict(environment)
            if condition is not None:
                env["CONDITION"] = condition
            if now is not None:
                env["NOW"] = now
            if auto:
                env["AUTO_APPROVE"] = "1"
            arguments = ["--trigger"] if arguments is None else arguments
            command = [sys.executable, "-m", "agent", *arguments]
            prefix = b""
            if interactive:
                with subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
                    deadline = time.monotonic() + 15
                    while b"Approve this action?" not in prefix:
                        if time.monotonic() > deadline:
                            process.kill()
                            raise AssertionError("Approval prompt timed out")
                        if select.select([process.stderr], [], [], 1)[0]:
                            chunk = os.read(process.stderr.fileno(), 4096)
                            assert chunk, prefix
                            prefix += chunk
                    assert records() == before
                    stdout, stderr = process.communicate(approval.encode(), timeout=15)
                    actual_exit = process.returncode
            else:
                result = subprocess.run(command, cwd=root, env=env, input=approval.encode(),
                                        capture_output=True, timeout=20)
                actual_exit, stdout, stderr = result.returncode, result.stdout, result.stderr
            stderr = (prefix + stderr).decode()
            stdout = stdout.decode()
            assert actual_exit == exit_code, (label, stdout, stderr)
            after = records()
            assert after[:len(before)] == before
            assert len(after) - len(before) == added, (label, after)
            (path,) = set((root / "logs").glob("*.jsonl")) - logs
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            origin = "triggered" if "--trigger" in arguments else "requested"
            assert all(row["condition"] == condition and row["origin"] == origin and "signal" in row for row in rows)
            assert rows[-1]["reason"] == reason, (label, rows[-1])
            assert rows[-1]["event"] == ("final" if exit_code == 0 else "error")
            if exit_code == 0:
                assert stdout.strip() == rows[-1]["answer"].strip()
            assert "fixture-only-key" not in stdout + stderr + path.read_text()
            assert not server.replies, label
            if not model_replies:
                assert not server.requests, label
            cases.append({"case": label, "condition": condition, "origin": origin,
                          "reason": reason, "model_requests": len(server.requests), "appointments_added": added})
            print("PASS", label, flush=True)
            return rows, copy.deepcopy(server.requests), stderr

        try:
            run("original official data has no feasible trip", reason="no_feasible_solution")
            for condition in ("direct", "preview"):
                _, _, stderr = run("quiet hours in " + condition, condition=condition,
                                   now="2026-10-29T23:10", reason="quiet_hours")
                assert not stderr and server.reads == ["/data/context.json"]
            context_path.write_text(json.dumps({**original_context, "signals": []}))
            for condition in ("direct", "preview"):
                _, _, stderr = run("edited local context has no signal in " + condition,
                                   condition=condition, reason="no_signal")
                assert not stderr and server.reads == ["/data/context.json"]
            feasible_context = copy.deepcopy(original_context)
            feasible_context["signals"][0]["note"] = "Zwischen Standup in Ulm (bis 08:00) und Werkstattbesuch in München (ab 11:00) fehlt die Reisezeit."
            context_path.write_text(json.dumps(feasible_context))
            day = copy.deepcopy(original_day)
            day["events"][0].update(start="07:30", end="08:00")
            day_path.write_text(json.dumps(day))
            appointment = {"date": "2026-10-29", "start": "08:12", "end": "09:33",
                           "title": "Travel ulm to muenchen (ICE 596)", "location": "ulm → muenchen"}
            writes = [reply(call("create_appointment", "create", appointment)), reply(answer="Travel created.")]
            direct, direct_requests, stderr = run("feasible direct trigger", added=1, model_replies=writes)
            assert "Executed" in stderr and "Approve" not in stderr
            preview, preview_requests, stderr = run("interactive feasible preview waits before write", condition="preview",
                                                     added=1, model_replies=writes, approval="yes\n", interactive=True)
            assert stderr.index("Plan:") < stderr.index("Approve") < stderr.index("Executed")
            assert preview_requests == direct_requests
            assert any(row["event"] == "approval_granted" for row in preview)
            assert all(row["signal"] == feasible_context["signals"][0] for row in direct + preview)
            denied = [writes[0], reply(answer="Not created.")]
            for label, approval in (("no", "no\n"), ("EOF", "")):
                rows, _, _ = run("feasible preview " + label, condition="preview", model_replies=denied, approval=approval)
                assert any(row["event"] == "approval_denied" for row in rows)
            rows, _, stderr = run("feasible preview AUTO_APPROVE", condition="preview", added=1,
                                  model_replies=writes, auto=True)
            assert "Approve" not in stderr and any(row["event"] == "approval_granted" for row in rows)
            run("NOW after the last departure", now="2026-10-29T09:13", reason="no_feasible_solution")
            day["events"][0]["all_day"] = True
            day_path.write_text(json.dumps(day))
            run("all-day commitment prevents a booking", reason="no_feasible_solution")
            context_path.unlink()
            run("missing context fails without acting", exit_code=1, reason="run_error")
            context_path.write_text(json.dumps(original_context))
            run("missing condition fails before context read", condition=None, exit_code=1, reason="run_error")
            assert not server.reads
            run("invalid NOW fails without acting", now="invalid", exit_code=1, reason="run_error")
            run("mixed trigger and task is rejected", arguments=["--trigger", "unexpected"], exit_code=1, reason="run_error")
            assert not server.reads
            context_path.write_text(json.dumps({**original_context, "signals": []}))
            generic = {"date": "2026-10-29", "start": "17:00", "end": "18:00", "title": "Buffer"}
            writes = [reply(call("create_appointment", "create", generic)), reply(answer="Buffer created.")]
            run("requested UE05 action still works in quiet hours without a signal", now="2026-10-29T23:10",
                arguments=["Block one hour on 29 Oct 2026 at 17:00."], added=1, model_replies=writes)
        finally:
            server.shutdown()
    receipt = {"source_context_sha256": hashlib.sha256((source / "context.json").read_bytes()).hexdigest(),
               "cases": cases, "provider_requests": 0}
    if options.receipt:
        options.receipt.parent.mkdir(parents=True, exist_ok=True)
        options.receipt.write_text(json.dumps(receipt, indent=2))
    print(f"ALL {len(cases)} triggered CLI checks passed using a local copy of the official data. No provider calls.")


if __name__ == "__main__":
    main()
