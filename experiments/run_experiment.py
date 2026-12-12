"""Edit Requests one line at a time and compare the recommended tests with the full suite.

For every edit (mutant):
  1. the recommendation is computed from records/requests.json, made on the UNEDITED
     source - the way the tool is used: pick the line before changing it;
  2. the edit is written to the file;
  3. the recommended tests run, then the full suite runs (same mode: serial pytest);
  4. the file is restored from git, and the next edit starts from a clean tree.

    .venv/bin/python -m experiments.run_experiment --sample 30 --untested 5 --seed 1213
"""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

from experiments.mutate import Mutant, apply, mutants_for_line
from pymap.analyzer import analyze
from pymap.evidence import load_records, match, tests_for_lines

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE / "examples" / "requests"
PY = HERE / "examples" / ".venv-requests" / "bin" / "python"
RESULTS = HERE / "experiments" / "results"


def pytest(args: list[str], junit: Path) -> dict:
    # PYTHONPATH: macOS can flag the env's .pth files hidden, which Python then skips
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    cmd = [str(PY), "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:randomly",
           f"--junitxml={junit}", *args]
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    dt = time.perf_counter() - t0
    failed = []
    if junit.exists():
        import xml.etree.ElementTree as ET
        for case in ET.parse(junit).getroot().iter("testcase"):
            if case.find("failure") is not None or case.find("error") is not None:
                failed.append(f"{case.get('classname')}::{case.get('name')}")
        total = sum(1 for _ in ET.parse(junit).getroot().iter("testcase"))
        junit.unlink()
    else:
        total = 0
    tail = (proc.stdout.strip().splitlines() or [""])[-1]
    return {"exit": proc.returncode, "seconds": round(dt, 2), "tests": total, "failed": failed, "summary": tail}


def git_clean() -> None:
    subprocess.run(["git", "checkout", "-q", "--", "src"], cwd=ROOT, check=True)
    dirty = subprocess.run(["git", "status", "--porcelain", "src"], cwd=ROOT, capture_output=True, text=True).stdout
    assert not dirty.strip(), dirty


def choose(sample: int, untested: int, seed: int, matched: dict, project) -> list[tuple[Mutant, str]]:
    """Pick mutants on lines tests ran, plus some on lines no test ran."""
    rng = random.Random(seed)
    ran, never = [], []
    for path, info in sorted(project.files.items()):
        if not path.startswith("src/requests/"):
            continue
        entry = matched["files"][path]
        if entry["status"] != "ok":
            continue
        executed = {int(k) for k in entry["lines"]}
        for line in entry["statements"]:
            ms = mutants_for_line(path, info.source, line)
            if not ms:
                continue
            if line in executed:
                ran.extend((m, "ran") for m in ms)
            elif line not in entry["importTime"]:
                never.extend((m, "never") for m in ms)
    rng.shuffle(ran)
    rng.shuffle(never)
    # at most one mutant per line, so a few busy lines do not dominate
    def one_per_line(items, k):
        seen, out = set(), []
        for m, kind in items:
            if (m.path, m.line) in seen:
                continue
            seen.add((m.path, m.line))
            out.append((m, kind))
            if len(out) == k:
                break
        return out
    return one_per_line(ran, sample) + one_per_line(never, untested)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=30)
    ap.add_argument("--untested", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1213)
    ap.add_argument("--records", default=str(HERE / "records" / "requests.json"))
    args = ap.parse_args()

    RESULTS.mkdir(parents=True, exist_ok=True)
    git_clean()
    project = analyze(ROOT)
    matched = match(project, load_records(args.records))
    stale = [p for p, e in matched["files"].items() if p.startswith("src/") and e["status"] != "ok"]
    if stale:
        print("기록이 현재 소스와 맞지 않습니다:", stale, file=sys.stderr)
        return 2

    junit = RESULTS / ".junit.xml"
    baseline = pytest(["tests"], junit)
    print(f"수정 전 전체 테스트: {baseline['summary']} ({baseline['seconds']}s)", flush=True)
    if baseline["exit"] != 0:
        print("수정 전에 이미 실패하는 테스트가 있어 실험을 멈춥니다.", file=sys.stderr)
        return 2

    picked = choose(args.sample, args.untested, args.seed, matched, project)
    out_path = RESULTS / f"requests-seed{args.seed}.json"
    rows = []
    for n, (m, kind) in enumerate(picked, 1):
        rec = tests_for_lines(matched, m.path, {m.line})
        rec_ids = sorted(rec["tests"])
        src_file = ROOT / m.path
        original = src_file.read_text()
        try:
            src_file.write_text(apply(original, m))
            rec_run = pytest(rec_ids, junit) if rec_ids else None
            full_run = pytest(["tests"], junit)
        finally:
            src_file.write_text(original)
            git_clean()
        row = {
            "mutant": m.id, "path": m.path, "line": m.line, "before": m.before.strip(), "after": m.after.strip(),
            "lineKind": kind, "recStatus": rec["status"], "recommended": len(rec_ids),
            "recRun": rec_run, "fullRun": full_run,
            "fullDetects": full_run["exit"] != 0,
            "recDetects": bool(rec_run and rec_run["exit"] != 0),
        }
        rows.append(row)
        print(f"[{n}/{len(picked)}] {m.id}  추천 {len(rec_ids)}개 → {'잡음' if row['recDetects'] else '못 잡음'} | "
              f"전체 → {'잡음' if row['fullDetects'] else '못 잡음'}", flush=True)
        out_path.write_text(json.dumps({"seed": args.seed, "baseline": baseline, "records": args.records,
                                        "requestsCommit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                                                         capture_output=True, text=True).stdout.strip(),
                                        "rows": rows}, ensure_ascii=False, indent=1))
    print(f"결과 → {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
