"""Record which test executed which line, for one project at one source version.

This is the only part that runs code, and it runs the project's own tests on purpose.
Run it yourself, in the project's own environment (needs pytest and pytest-cov there):

    python /path/to/pymap/collect.py PROJECT_ROOT -o records.json [-- extra pytest args]

The viewer never runs anything: it only reads the records.json written here and uses a
file's records only when the file's SHA-256 still matches the one recorded.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pymap.analyzer import find_py_files, sha256_text

FORMAT = "pymap-records/1"


def hashes(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): sha256_text(p.read_bytes()) for p in find_py_files(root)}


def convert(root: Path, data_file: Path, before: dict[str, str], command: list[str], exit_code: int) -> dict:
    import coverage

    cov = coverage.Coverage(data_file=str(data_file))
    cov.load()
    data = cov.get_data()
    tests: list[str] = []
    index: dict[str, int] = {}
    files: dict[str, dict] = {}
    for abs_name in sorted(data.measured_files()):
        try:
            rel = Path(abs_name).resolve().relative_to(root).as_posix()
        except ValueError:
            continue
        if rel not in before:
            continue
        lines: dict[str, list[int]] = {}
        import_time: list[int] = []
        for ln, contexts in sorted((data.contexts_by_lineno(abs_name) or {}).items()):
            ids = set()
            for c in contexts:
                nodeid = c.split("|")[0]  # "tests/x.py::test_a|run" -> nodeid; setup/teardown fold in
                if not nodeid:
                    continue
                if nodeid not in index:
                    index[nodeid] = len(tests)
                    tests.append(nodeid)
                ids.add(index[nodeid])
            if ids:
                lines[str(ln)] = sorted(ids)
            elif contexts:
                import_time.append(ln)  # ran only while modules were imported, before any test
        try:
            _, statements, _, _, _ = cov.analysis2(abs_name)
        except Exception:  # noqa: BLE001 - a file coverage cannot analyse just has no statement list
            statements = []
        files[rel] = {"sha256": before[rel], "lines": lines, "importTime": import_time,
                      "statements": sorted(statements)}
    return {
        "format": FORMAT,
        "created": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "root": root.name,
        "command": " ".join(command),
        "pytestExitCode": exit_code,
        "tests": tests,
        "files": files,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root")
    ap.add_argument("-o", "--output", default="records.json")
    ap.add_argument("pytest_args", nargs="*")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()

    before = hashes(root)
    with tempfile.TemporaryDirectory() as tmp:
        data_file = Path(tmp) / ".coverage"
        cmd = [sys.executable, "-m", "pytest", f"--cov={root}", "--cov-context=test", "--cov-report=",
               "-p", "no:cacheprovider", "-q", *args.pytest_args]
        env = dict(os.environ, COVERAGE_FILE=str(data_file))
        print("실행:", " ".join(cmd), file=sys.stderr)
        code = subprocess.call(cmd, cwd=root, env=env)
        after = hashes(root)
        changed = sorted(k for k in before if after.get(k) != before[k])
        if changed:
            print("테스트 도중 소스가 바뀌어 기록을 저장하지 않았습니다:", ", ".join(changed), file=sys.stderr)
            return 2
        if not data_file.exists():
            print("실행 기록이 만들어지지 않았습니다 (pytest-cov가 설치돼 있나요?)", file=sys.stderr)
            return 2
        records = convert(root, data_file, before, ["pytest", *args.pytest_args], code)
    Path(args.output).write_text(json.dumps(records, ensure_ascii=False))
    print(f"테스트 {len(records['tests'])}개, 파일 {len(records['files'])}개 기록 → {args.output}"
          f" (pytest 종료 코드 {code})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
