"""
Project records: what was run, on which inputs, with which software — new in
UBEM-MCP. See NOTICE.md.

Every step that creates a stock or a model set stores a small "recipe" (the
operation, its arguments and the SHA-256 of each input file). A project record
gathers, for one stock, the recipes of its whole lineage (from the original
footprints through enrichment and archetype assignment), its weather, every
model set with a hash of each generated model, the aggregated results and the
software versions. A record can be rerun: the same steps are repeated on the
same files and the regenerated models are compared with the recorded hashes.
Two records of the same study, for example the original and that of its
rerun after simulation, can be compared: software, inputs, weather, models
and results.
"""

import hashlib
import json
import math
import platform
import subprocess
import sys
from datetime import datetime
from functools import lru_cache
from importlib import metadata
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

RECORD_VERSION = 1
_PACKAGES = ("mcp", "eppy", "shapely", "numpy", "pandas", "pyproj")
_LIBRARY_FILES = ("reference_buildings.json", "residential_prototype.json")


def sha256_file(path: str) -> Optional[str]:
    """SHA-256 of a file, or None if it does not exist."""
    p = Path(path)
    if not p.is_file():
        return None
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def input_entry(role: str, path: Optional[str]) -> Dict[str, Any]:
    return {"role": role, "path": path, "sha256": sha256_file(path) if path else None}


def recipe(op: str, args: Dict[str, Any], inputs: Iterable[Dict[str, Any]] = (),
           parent: Optional[str] = None) -> Dict[str, Any]:
    out = {"op": op, "args": args, "inputs": list(inputs)}
    if parent:
        out["parent"] = parent
    return out


def combined_hash(hashes: Dict[str, Optional[str]]) -> str:
    """One hash over a {name: sha256} map, independent of order."""
    h = hashlib.sha256()
    for key in sorted(hashes):
        h.update(f"{key}:{hashes[key]}\n".encode())
    return h.hexdigest()


def _idd_header(idd_path: str) -> Dict[str, Optional[str]]:
    version = build = None
    try:
        with open(idd_path, encoding="latin-1") as f:
            for _ in range(5):
                line = f.readline()
                if line.startswith("!IDD_Version"):
                    version = line.split()[1]
                elif line.startswith("!IDD_BUILD"):
                    build = line.split()[1]
    except OSError:
        pass
    return {"version": version, "build": build}


@lru_cache(maxsize=4)
def _energyplus_cli_version(executable: str) -> Optional[str]:
    if not executable:
        return None
    try:
        out = subprocess.run([executable, "--version"], capture_output=True, text=True, timeout=30)
        return (out.stdout or out.stderr).strip().splitlines()[0] if (out.stdout or out.stderr) else None
    except (OSError, subprocess.SubprocessError):
        return None


def _newline_hashes(path: Path) -> Dict[str, Optional[str]]:
    """SHA-256 of a text file with LF and with CRLF line endings. A checkout on
    Windows may convert line endings, which changes the file's own hash but
    not its content."""
    try:
        lf = path.read_bytes().replace(b"\r\n", b"\n")
    except OSError:
        return {"lf": None, "crlf": None}
    return {"lf": hashlib.sha256(lf).hexdigest(),
            "crlf": hashlib.sha256(lf.replace(b"\n", b"\r\n")).hexdigest()}


@lru_cache(maxsize=1)
def archetype_library() -> Dict[str, Any]:
    """Which archetype library this server bundles: titles and file hashes.

    `sha256` is over the files as they are on disk; `content_sha256` is over
    their content with LF line endings, so it is the same on every platform."""
    data = Path(__file__).parent / "data"
    files = {name: sha256_file(str(data / name)) for name in _LIBRARY_FILES}
    variants = {name: _newline_hashes(data / name) for name in _LIBRARY_FILES}
    titles = {}
    for name in _LIBRARY_FILES:
        try:
            titles[name] = (json.loads((data / name).read_text(encoding="utf-8")).get("source") or {}).get("title")
        except (OSError, ValueError):
            titles[name] = None
    files_lf = {name: v["lf"] for name, v in variants.items()}
    return {"files": files, "files_lf": files_lf, "files_crlf": {name: v["crlf"] for name, v in variants.items()},
            "titles": titles, "sha256": combined_hash(files), "content_sha256": combined_hash(files_lf)}


def same_library(recorded: Dict[str, Any], current: Dict[str, Any]) -> bool:
    """Do two archetype-library entries describe the same content? Records made
    before 1.1.0 hold only the hashes of the files as they were on disk, so each
    of those is accepted if it matches the current file with either kind of
    line ending."""
    if recorded.get("content_sha256") and current.get("content_sha256"):
        return recorded["content_sha256"] == current["content_sha256"]
    if recorded.get("sha256") == current.get("sha256"):
        return True
    old, new = recorded.get("files") or {}, current.get("files") or {}
    if not old or set(old) != set(new):
        return False
    return all(sha in {new.get(name), (current.get("files_lf") or {}).get(name),
                       (current.get("files_crlf") or {}).get(name)} for name, sha in old.items())


def software_versions(idd_path: str, executable: str = "") -> Dict[str, Any]:
    from .. import __version__

    packages = {}
    for name in _PACKAGES:
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            packages[name] = None
    idd = _idd_header(idd_path)
    return {
        "ubem_mcp": __version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "packages": packages,
        "energyplus": {"idd_version": idd["version"], "idd_build": idd["build"],
                       "cli": _energyplus_cli_version(executable)},
        "archetype_library": archetype_library(),
    }


def compare_software(recorded: Dict[str, Any], current: Dict[str, Any]) -> List[str]:
    """Human-readable differences that could change results."""
    diffs = []
    pairs = [
        ("UBEM-MCP", recorded.get("ubem_mcp"), current.get("ubem_mcp")),
        ("EnergyPlus", (recorded.get("energyplus") or {}).get("idd_version"),
         (current.get("energyplus") or {}).get("idd_version")),
        ("EnergyPlus build", (recorded.get("energyplus") or {}).get("idd_build"),
         (current.get("energyplus") or {}).get("idd_build")),
    ]
    for label, old, new in pairs:
        if old != new:
            diffs.append(f"{label} differs: recorded {old}, now {new}")
    old_lib, new_lib = recorded.get("archetype_library") or {}, current.get("archetype_library") or {}
    if not same_library(old_lib, new_lib):
        diffs.append(f"archetype library differs: recorded {old_lib.get('content_sha256') or old_lib.get('sha256')}, "
                     f"now {new_lib.get('content_sha256') or new_lib.get('sha256')}")
    return diffs


_RESULT_TABLES = {"buildings_sha256": "buildings.csv", "district_hourly_sha256": "district_hourly.csv"}


def results_entry(results_dir: Path) -> Dict[str, Any]:
    summary_path = results_dir / "summary.json"
    # summary.json holds its creation time, so its hash changes with every
    # aggregation; the per-building and hourly tables hold results only.
    entry: Dict[str, Any] = {"results_id": results_dir.name, "path": str(results_dir),
                             "summary_sha256": sha256_file(str(summary_path)),
                             **{key: sha256_file(str(results_dir / name)) for key, name in _RESULT_TABLES.items()}}
    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        entry["created_at"] = summary.get("created_at")
        entry["district"] = summary.get("district")
        entry["coverage"] = summary.get("coverage")
    except (OSError, ValueError):
        pass
    return entry


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# --------------------------------------------------------------------------- #
# Comparing two records of the same study
# --------------------------------------------------------------------------- #

def _numbers(obj: Any, prefix: str = "") -> Dict[str, float]:
    """The numbers of a nested dict, keyed by their path ("by_fuel_kwh.electricity")."""
    out: Dict[str, float] = {}
    if isinstance(obj, dict):
        for key, value in obj.items():
            out.update(_numbers(value, f"{prefix}{key}."))
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out[prefix[:-1]] = float(obj)
    return out


def _table_hashes(entry: Dict[str, Any]) -> Dict[str, Optional[str]]:
    """Hashes of a results entry's tables; for a record made before they were
    stored, computed from the recorded results folder if it is still there."""
    out = {}
    for key, name in _RESULT_TABLES.items():
        out[key] = entry.get(key) or (sha256_file(str(Path(entry["path"]) / name)) if entry.get("path") else None)
    return out


def compare_results(recorded: Dict[str, Any], current: Dict[str, Any]) -> Dict[str, Any]:
    """Compare two results entries of the same model set: every district
    number (totals, fuels, end uses, peaks) and, when both per-building tables
    are known, whether they are the same files."""
    a, b = _numbers(recorded.get("district") or {}), _numbers(current.get("district") or {})
    largest, where = 0.0, None
    for key in set(a) | set(b):
        if key not in a or key not in b:
            diff = math.inf
        elif a[key] == b[key]:
            diff = 0.0
        else:
            diff = abs(b[key] - a[key]) / abs(a[key]) if a[key] else math.inf
        if diff > largest:
            largest, where = diff, key
    out: Dict[str, Any] = {
        "results_id": {"recorded": recorded.get("results_id"), "current": current.get("results_id")},
        "district_total_kwh": {"recorded": (recorded.get("district") or {}).get("total_kwh"),
                               "current": (current.get("district") or {}).get("total_kwh")},
        "district_numbers_compared": len(set(a) & set(b)),
        "district_identical": bool(a) and largest == 0.0,
        "largest_relative_difference": None if math.isinf(largest) else largest,
        "largest_difference_in": where,
    }
    old_h, new_h = _table_hashes(recorded), _table_hashes(current)
    for key, label in (("buildings_sha256", "per_building_results_identical"),
                       ("district_hourly_sha256", "hourly_profiles_identical")):
        out[label] = old_h[key] == new_h[key] if old_h[key] and new_h[key] else None
    return out


def compare_records(recorded: Dict[str, Any], current: Dict[str, Any]) -> Dict[str, Any]:
    """What differs between a project record and a later record of the same
    study (for example of its rerun): software, input files, weather, models
    and, where both have results, the results."""
    def inputs(rec):
        found = {}
        for step in rec.get("steps") or []:
            for inp in (step.get("recipe") or {}).get("inputs") or []:
                found[(inp.get("role"), Path(inp.get("path") or "").name)] = inp.get("sha256")
        return found

    def weather(rec):
        return [(s.get("weather") or {}).get("epw_sha256") for s in rec.get("steps") or [] if s.get("weather")]

    old_in, new_in = inputs(recorded), inputs(current)
    changed = sorted(f"{role} {name}" for (role, name), sha in old_in.items()
                     if (role, name) in new_in and new_in[(role, name)] != sha)
    old_pk = (recorded.get("software") or {}).get("packages") or {}
    new_pk = (current.get("software") or {}).get("packages") or {}
    packages = [f"{name}: recorded {old_pk.get(name)}, now {new_pk.get(name)}"
                for name in sorted(set(old_pk) | set(new_pk)) if old_pk.get(name) != new_pk.get(name)]
    old_w, new_w = weather(recorded), weather(current)
    new_sets = {m["model_set_id"]: m for m in current.get("model_sets") or []}
    model_sets = []
    for ms in recorded.get("model_sets") or []:
        other = new_sets.get(ms["model_set_id"])
        if other is None:
            model_sets.append({"model_set_id": ms["model_set_id"], "missing": True})
            continue
        entry: Dict[str, Any] = {
            "model_set_id": ms["model_set_id"], "num_models": other.get("num_models"),
            "models_identical": bool(ms.get("models_sha256")) and ms.get("models_sha256") == other.get("models_sha256"),
            # The software that generated each set, which can be older than the record itself.
            "software_differences": compare_software(ms.get("software") or recorded.get("software") or {},
                                                     other.get("software") or current.get("software") or {}),
        }
        if ms.get("results") and other.get("results"):
            entry["results"] = compare_results(ms["results"][-1], other["results"][-1])
        model_sets.append(entry)
    with_results = [m["results"] for m in model_sets if m.get("results")]
    return {
        "software_differences": compare_software(recorded.get("software") or {}, current.get("software") or {}),
        "package_differences": packages,
        "inputs_changed": changed,
        "weather_identical": (old_w == new_w) if old_w and new_w else None,
        "model_sets": model_sets,
        "models_reproduced": bool(model_sets) and all(m.get("models_identical") for m in model_sets),
        "results_reproduced": (all(r["district_identical"] and r["per_building_results_identical"] is not False
                                   for r in with_results) if with_results else None),
    }
