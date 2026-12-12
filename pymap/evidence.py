"""Match recorded test runs to the files being viewed.

A file's records are used only when its path and SHA-256 equal the ones recorded:
records from another version of the source would point at the wrong lines.
"""

from __future__ import annotations

import json
from pathlib import Path

from .analyzer import Project
from .collect import FORMAT


def load_records(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text())
    if data.get("format") != FORMAT:
        raise ValueError(f"{path}: pymap 실행 기록 형식이 아닙니다 (format={data.get('format')!r})")
    return data


def match(project: Project, records: dict | None) -> dict | None:
    if records is None:
        return None
    files: dict[str, dict] = {}
    counts = {"ok": 0, "version-mismatch": 0, "no-record": 0}
    for path, info in project.files.items():
        rec = records["files"].get(path)
        if rec is None:
            status = "no-record"
            entry = {"status": status}
        elif rec["sha256"] != info.sha256:
            status = "version-mismatch"
            entry = {"status": status, "recordedSha": rec["sha256"][:12], "currentSha": info.sha256[:12]}
        else:
            status = "ok"
            entry = {"status": status, "lines": rec["lines"], "importTime": rec["importTime"],
                     "statements": rec["statements"]}
        counts[status] += 1
        files[path] = entry
    return {
        "created": records["created"],
        "command": records["command"],
        "pytestExitCode": records.get("pytestExitCode"),
        "tests": records["tests"],
        "files": files,
        "counts": counts,
        "ignored": sorted(set(records["files"]) - set(project.files)),
    }


def tests_for_lines(matched: dict, path: str, lines: set[int]) -> dict:
    """Same rule the page uses, kept in Python so it can be tested and used in experiments.

    Returns {"status": ..., "tests": {nodeid: [evidence lines]}}.
    """
    entry = matched["files"].get(path, {"status": "no-record"})
    if entry["status"] != "ok":
        return {"status": entry["status"], "tests": {}}
    found: dict[str, list[int]] = {}
    for ln in sorted(lines):
        for idx in entry["lines"].get(str(ln), []):
            found.setdefault(matched["tests"][idx], []).append(ln)
    if found:
        return {"status": "recorded", "tests": found}
    statements = set(entry["statements"])
    if not lines & statements:
        return {"status": "not-code", "tests": {}}
    if lines & set(entry["importTime"]):
        # ran only at import time (def/class lines, module constants): fall back to the whole file
        for ln_s, idxs in entry["lines"].items():
            for idx in idxs:
                found.setdefault(matched["tests"][idx], []).append(int(ln_s))
        return {"status": "file-fallback", "tests": {k: sorted(v)[:5] for k, v in found.items()}}
    return {"status": "never-run", "tests": {}}
