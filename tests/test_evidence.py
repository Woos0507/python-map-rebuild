from pathlib import Path

from pymap.analyzer import analyze
from pymap.evidence import match
from pymap.evidence import tests_for_lines as recommend


def project(tmp_path: Path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "calc.py").write_text(
        "RATE = 2\n"            # 1 import time only
        "\n"                    # 2 blank
        "def double(x):\n"      # 3 import time only
        "    return x * RATE\n"  # 4 run by test_a
        "\n"
        "def unused():\n"       # 6 import time only
        "    return 0\n"        # 7 never run
    )
    return analyze(tmp_path)


def records_for(proj, sha=None):
    calc = proj.files["pkg/calc.py"]
    return {
        "format": "pymap-records/1", "created": "t", "command": "pytest", "pytestExitCode": 0,
        "tests": ["tests/test_calc.py::test_a", "tests/test_calc.py::test_b"],
        "files": {"pkg/calc.py": {"sha256": sha or calc.sha256, "lines": {"4": [0]},
                                  "importTime": [1, 3, 6], "statements": [1, 3, 4, 6, 7]}},
    }


def test_recorded_line_gives_test_and_evidence(tmp_path):
    proj = project(tmp_path)
    m = match(proj, records_for(proj))
    r = recommend(m, "pkg/calc.py", {4})
    assert r == {"status": "recorded", "tests": {"tests/test_calc.py::test_a": [4]}}


def test_other_source_version_is_rejected(tmp_path):
    proj = project(tmp_path)
    m = match(proj, records_for(proj, sha="0" * 64))
    assert m["files"]["pkg/calc.py"]["status"] == "version-mismatch"
    assert m["counts"]["version-mismatch"] == 1
    assert recommend(m, "pkg/calc.py", {4}) == {"status": "version-mismatch", "tests": {}}


def test_never_run_not_code_and_import_time_fallback(tmp_path):
    proj = project(tmp_path)
    m = match(proj, records_for(proj))
    assert recommend(m, "pkg/calc.py", {7})["status"] == "never-run"
    assert recommend(m, "pkg/calc.py", {2})["status"] == "not-code"
    fb = recommend(m, "pkg/calc.py", {3})
    assert fb["status"] == "file-fallback" and list(fb["tests"]) == ["tests/test_calc.py::test_a"]


def test_file_without_records(tmp_path):
    proj = project(tmp_path)
    m = match(proj, records_for(proj))
    assert m["files"]["pkg/__init__.py"]["status"] == "no-record"
