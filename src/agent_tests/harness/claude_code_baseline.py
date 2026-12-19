"""
Baseline for the agent tests: the same client and model with a general-purpose
shell instead of UBEM-MCP.

Claude Code runs headless with one MCP server, harness/shell_server.py, in a
container that has EnergyPlus and Python but not the ubem-mcp package or its
source. The assistant gets the same request as in claude_code.py and has to
script the whole workflow itself. Nothing is scored against UBEM-MCP's
outputs, since there are none: the run keeps the transcript, the final answer,
the time, the turns and every file the assistant wrote, so that repeated runs
can be compared with each other and with the UBEM-MCP runs.

Set up the container once (from the repository root):
    docker run -d --name ubem-baseline -v "$PWD/baseline:/agent" -w /agent/runs <dev image> sleep infinity
    docker exec ubem-baseline bash -lc 'uv venv /tmp/venv && uv pip install --python /tmp/venv/bin/python \
        "mcp>=1.10,<2" numpy pandas shapely pyproj eppy requests matplotlib'
    cp src/agent_tests/harness/shell_server.py baseline/

    python agent_tests/harness/claude_code_baseline.py U1_district --model claude-opus-5-5 --repeat 3 \
        --host-dir ../baseline [--container ubem-baseline] [--max-turns 150] [--timeout 3600]
"""

import argparse
import json
import shutil
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

from claude_code import parse_stream

HERE = Path(__file__).resolve().parent
TASKS = json.loads((HERE.parent / "tasks.json").read_text(encoding="utf-8"))["tasks"]
NOTE = ("Files the user mentions are in the working folder of the shell tools; refer to them by file name. "
        "Answer the user's questions directly and give the numbers they ask for.")


def run_task(task_id, model, container, host_dir, max_turns, label, timeout):
    task = next(t for t in TASKS if t["id"] == task_id)
    run_name = f"baseline_{label}_{task_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    local = Path(host_dir).resolve() / "runs" / run_name
    local.mkdir(parents=True)
    for name in task["files"]:
        shutil.copy(HERE.parent / "fixtures" / name, local / name)
    mcp = {"mcpServers": {"shell": {"command": "docker", "args": [
        "exec", "-i", "-w", f"/agent/runs/{run_name}", container, "/tmp/venv/bin/python", "/agent/shell_server.py"]}}}
    with tempfile.TemporaryDirectory(prefix="ubem_baseline_") as cwd:
        cfg = Path(cwd) / "mcp.json"
        cfg.write_text(json.dumps(mcp))
        cmd = [shutil.which("claude") or "claude", "-p", task["prompt"], "--mcp-config", str(cfg),
               "--strict-mcp-config", "--tools", "", "--allowedTools", "mcp__shell", "--setting-sources", "",
               "--no-session-persistence", "--append-system-prompt", NOTE, "--output-format", "stream-json",
               "--verbose", "--max-turns", str(max_turns)]
        if model:
            cmd += ["--model", model]
        start = time.monotonic()
        try:
            proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=timeout)
            stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
        except subprocess.TimeoutExpired as e:
            def text(b):
                return b.decode("utf-8", "replace") if isinstance(b, bytes) else (b or "")
            stdout, stderr, code = text(e.stdout), text(e.stderr), None
        duration = round(time.monotonic() - start, 1)
    t = parse_stream(stdout.splitlines())
    t.update({"task": task_id, "duration_s": duration, "prompt": task["prompt"], "arm": "shell only (no UBEM-MCP)"})
    if code is None:
        t["error"] = f"timeout after {timeout} s"
    elif code and not t["error"]:
        t["error"] = f"exit {code}: {stderr[-500:]}"
    out = local / "_harness"
    out.mkdir()
    (out / "transcript.json").write_text(json.dumps(t, indent=1), encoding="utf-8")
    (out / "stream.jsonl").write_text(stdout, encoding="utf-8")
    return {"task": task_id, "model": t["model"], "run": run_name, "answered": bool(t["final_answer"]) and not t["error"],
            "error": t["error"], "tool_calls": len(t["tool_calls"]), "turns": t["turns"], "duration_s": duration,
            "cost_usd": t.get("cost_usd")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tasks", nargs="+")
    ap.add_argument("--model", default=None)
    ap.add_argument("--label", default=None)
    ap.add_argument("--container", default="ubem-baseline")
    ap.add_argument("--host-dir", required=True, help="host folder mounted in the container as /agent")
    ap.add_argument("--max-turns", type=int, default=150)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=3600)
    a = ap.parse_args()
    for _ in range(a.repeat):
        for task_id in a.tasks:
            print(json.dumps(run_task(task_id, a.model, a.container, a.host_dir, a.max_turns,
                                      a.label or a.model or "default", a.timeout)), flush=True)


if __name__ == "__main__":
    main()
