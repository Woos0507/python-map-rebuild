"""Same edits, chosen by pytest-testmon instead of our recommendation.

testmon keeps its own database of which test depends on which code. It is built once
on the unedited source; before every edit the database is restored, so each edit is
judged from the same starting point as our tool's records.

    .venv/bin/python -m experiments.run_testmon --seed 1213
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET

from experiments.mutate import apply
from experiments.run_experiment import HERE, PY, RESULTS, ROOT, choose, git_clean
from pymap.analyzer import analyze
from pymap.evidence import load_records, match


def run(datafile, junit) -> dict:
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), TESTMON_DATAFILE=str(datafile))
    cmd = [str(PY), "-m", "pytest", "-q", "-p", "no:cacheprovider", "--testmon", f"--junitxml={junit}", "tests"]
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    dt = time.perf_counter() - t0
    failed, total = [], 0
    if junit.exists():
        for case in ET.parse(junit).getroot().iter("testcase"):
            total += 1
            if case.find("failure") is not None or case.find("error") is not None:
                failed.append(f"{case.get('classname')}::{case.get('name')}")
        junit.unlink()
    tail = (proc.stdout.strip().splitlines() or [""])[-1]
    # exit 5 = no tests collected/selected: nothing ran, nothing failed
    return {"exit": proc.returncode, "seconds": round(dt, 2), "tests": total, "failed": failed, "summary": tail}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=30)
    ap.add_argument("--untested", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1213)
    args = ap.parse_args()

    git_clean()
    project = analyze(ROOT)
    matched = match(project, load_records(HERE / "records" / "requests.json"))
    picked = choose(args.sample, args.untested, args.seed, matched, project)

    work = RESULTS / "testmon"
    work.mkdir(parents=True, exist_ok=True)
    db, db_base, junit = work / ".testmondata", work / "baseline.testmondata", work / ".junit.xml"
    for p in work.glob(".testmondata*"):
        p.unlink()
    base = run(db, junit)
    print(f"testmon 기준 데이터 생성: {base['summary']} ({base['seconds']}s)", flush=True)
    if base["exit"] != 0:
        return 2
    shutil.copy(db, db_base)

    rows = []
    out = RESULTS / f"testmon-seed{args.seed}.json"
    for n, (m, kind) in enumerate(picked, 1):
        shutil.copy(db_base, db)
        for extra in work.glob(".testmondata-*"):  # sqlite side files
            extra.unlink()
        f = ROOT / m.path
        original = f.read_text()
        try:
            f.write_text(apply(original, m))
            r = run(db, junit)
        finally:
            f.write_text(original)
            git_clean()
        detects = r["exit"] not in (0, 5)
        rows.append({"mutant": m.id, "lineKind": kind, "selected": r["tests"], "detects": detects, "run": r})
        print(f"[{n}/{len(picked)}] {m.id}  testmon {r['tests']}개 → {'잡음' if detects else '못 잡음'}", flush=True)
        out.write_text(json.dumps({"seed": args.seed, "baseline": base, "rows": rows}, ensure_ascii=False, indent=1))
    print(f"결과 → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
