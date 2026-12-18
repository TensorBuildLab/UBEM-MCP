"""
A general-purpose shell as an MCP server, for the baseline of the agent tests:
the same assistant, with Python and EnergyPlus but without UBEM-MCP.

Three tools: run a shell command in the working folder, write a file and read
a file. It runs in a container that has EnergyPlus and common Python packages
and does not have the ubem-mcp package or its source code, so whatever the
assistant needs (footprint handling, models, batch runs, aggregation) it has
to script itself.

    python shell_server.py          # MCP server over stdio; the working folder is the task workspace
"""

import subprocess
from pathlib import Path

from mcp.server.fastmcp import FastMCP

MAX_OUTPUT = 12_000   # characters of output returned to the assistant
MAX_TIMEOUT = 900     # seconds

mcp = FastMCP("shell", instructions=(
    "A Linux shell in the user's working folder. Python 3.12 is at /tmp/venv/bin/python with numpy, pandas, "
    "shapely, pyproj, eppy, requests and matplotlib (more can be installed with "
    "`uv pip install --python /tmp/venv/bin/python <package>`). EnergyPlus 26.1 is installed in "
    "/app/software/EnergyPlusV26-1-0 (`energyplus` is on the PATH; its ExampleFiles, WeatherData and Energy+.idd "
    "are in that folder). The internet is reachable."))


def _clip(text: str) -> str:
    if len(text) <= MAX_OUTPUT:
        return text
    half = MAX_OUTPUT // 2
    return f"{text[:half]}\n... [{len(text) - MAX_OUTPUT} characters left out] ...\n{text[-half:]}"


@mcp.tool()
def run(command: str, timeout_s: int = 120) -> str:
    """Run a bash command in the working folder and return its exit code and output.

    Args:
        command: The command line (bash)
        timeout_s: Seconds before the command is stopped (default 120, at most 900)
    """
    timeout_s = max(1, min(int(timeout_s), MAX_TIMEOUT))
    try:
        p = subprocess.run(["bash", "-lc", command], capture_output=True, text=True, errors="replace",
                           timeout=timeout_s)
        return _clip(f"exit code {p.returncode}\n{p.stdout}{p.stderr}")
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return _clip(f"stopped after {timeout_s} s\n{out}")


@mcp.tool()
def write_file(path: str, content: str) -> str:
    """Write a text file (folders are created as needed)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"wrote {p} ({len(content)} characters)"


@mcp.tool()
def read_file(path: str, max_chars: int = MAX_OUTPUT) -> str:
    """Read a text file (the first max_chars characters)."""
    return Path(path).read_text(encoding="utf-8", errors="replace")[:max(1, min(int(max_chars), 50_000))]


if __name__ == "__main__":
    mcp.run()
